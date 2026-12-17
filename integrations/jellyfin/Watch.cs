// SPDX-License-Identifier: GPL-3.0-only
// VEIL Watch for Jellyfin. Distributed without warranty under the license in LICENSE.
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;
using MediaBrowser.Common.Plugins;
using MediaBrowser.Controller.Entities;
using MediaBrowser.Controller.Providers;

namespace Jellyfin.Plugin.OdrmWatch;

public sealed class Plugin : BasePlugin
{
    public Plugin()
    {
        // BasePlugin (unlike BasePlugin<T>) does not fill this metadata.
        var assembly = typeof(Plugin).Assembly;
        SetAttributes(assembly.Location, Path.GetDirectoryName(assembly.Location)!, assembly.GetName().Version!);
    }

    public override string Name => "VEIL Watch";
    public override Guid Id => new("5934825c-d83b-446a-b5bd-cf1902a7dbe1");
    public override string Description => "Offer separate-key Watch links for selected local items.";
}

// The server only receives short-lived, read-only grants. Construct the link
// from known fields so even an unexpected 'key' in a map cannot be forwarded.
public sealed class WatchProvider : IExternalUrlProvider
{
    public string Name => "Open in Watch";

    private static string? Origin(string name)
    {
        string? value = Environment.GetEnvironmentVariable(name)?.TrimEnd('/');
        if (string.IsNullOrEmpty(value) || !Regex.IsMatch(value, @"\Ahttps?://[a-z0-9.-]+(?::[0-9]{1,5})?\z")
            || !Uri.TryCreate(value, UriKind.Absolute, out var uri) || uri.Port <= 0
            || (uri.Scheme != "https" && uri.Host != "localhost" && uri.Host != "127.0.0.1"))
        {
            return null;
        }

        return value;
    }

    public IEnumerable<string> GetExternalUrls(BaseItem item)
    {
        var folder = Environment.GetEnvironmentVariable("ODRM_MAP_DIR");
        string? watch = Origin("ODRM_WATCH_ORIGIN");
        string? storage = Origin("ODRM_STORAGE_ORIGIN");
        if (watch == null || storage == null || string.IsNullOrEmpty(folder) || !Path.IsPathFullyQualified(folder)
            || item is not Video || string.IsNullOrEmpty(item.Path) || !item.Path.StartsWith('/'))
        {
            return [];
        }

        try
        {
            var hash = SHA256.HashData(Encoding.UTF8.GetBytes(item.Path));
            string map = Path.Combine(folder, Convert.ToHexStringLower(hash) + ".json");
            var entry = new FileInfo(map);
            if (!entry.Exists || entry.Length is < 1 or > 4096 || entry.LinkTarget != null)
            {
                return [];
            }

            using var file = File.OpenRead(map);
            using var json = JsonDocument.Parse(file, new JsonDocumentOptions { MaxDepth = 2 });
            JsonElement fields = json.RootElement;
            var original = new FileInfo(item.Path);
            long exp = fields.GetProperty("exp").GetInt64();
            string? id = fields.GetProperty("id").GetString();
            string? sig = fields.GetProperty("sig").GetString();
            if (fields.GetProperty("v").GetInt32() != 1 || !original.Exists || original.LinkTarget != null
                || original.Length != fields.GetProperty("size").GetInt64()
                || new DateTimeOffset(original.LastWriteTimeUtc).ToUnixTimeMilliseconds() != fields.GetProperty("mtimeMs").GetInt64()
                || exp <= DateTimeOffset.UtcNow.ToUnixTimeSeconds()
                || string.IsNullOrEmpty(id) || !Regex.IsMatch(id, @"\A[a-f0-9]{32}\z")
                || string.IsNullOrEmpty(sig) || !Regex.IsMatch(sig, @"\A[A-Za-z0-9_-]{43}\z"))
            {
                return [];
            }

            string url = FormattableString.Invariant($"{storage}/objects/{id}.odrb?exp={exp}&sig={sig}");
            string fragment = Convert.ToBase64String(JsonSerializer.SerializeToUtf8Bytes(new { v = 2, id, url }))
                .TrimEnd('=').Replace('+', '-').Replace('/', '_');
            return [watch + "/#odrm=" + fragment];
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException or ArgumentException
            or JsonException or KeyNotFoundException or InvalidOperationException or FormatException or NotSupportedException)
        {
            // Missing, unreadable or malformed entries fail closed without logging URLs or item paths.
            return [];
        }
    }
}
