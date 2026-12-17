# Open a library item in Watch

This optional integration offers an additional link on a selected item. Normal library playback and originals are unchanged. **Anyone who can play the original in Jellyfin still can.** An encrypted copy does not add access control to an unencrypted library. Only use media you are authorized to store and share.

## Jellyfin 10.11.5 and 12.4

The [standalone plugin](../integrations/jellyfin/README.md) uses [GPL-3.0-only](../integrations/jellyfin/LICENSE) and has its own source-inclusive package. No VEIL personal-use restrictions apply to it. Keep its matching source, build files and license together when redistributing it.

The [external URL provider interface](https://github.com/jellyfin/jellyfin/blob/v10.11.5/MediaBrowser.Controller/Providers/IExternalUrlProvider.cs) lets a server supply a link through its ordinary item metadata. [The plugin](../integrations/jellyfin/Watch.cs) returns an entry named **Open in Watch** only when a local video has a matching unexpired grant. Clients must display external links. Selecting Jellyfin's usual play button still plays the library source.

1. Set up [Watch and the signed HTTP origin](byte-watch.md#first-run). Use dedicated HTTPS origins reachable from the recipient's browser. HTTP loopback only works on the same machine. Configure both origins consistently before sharing.
2. Build the plugin against the pinned 10.11.5 assemblies. The same DLL also passed the 12.4.0 Web test. The Docker build uses the server's own assemblies with networking disabled during compilation. The alternative is `dotnet build -c Release integrations/jellyfin/OdrmWatch.csproj` with .NET 9 and the matching NuGet packages.
3. The library owner chooses which titles to map. Keep maps in a dedicated directory outside input, object, Watch and owner directories. For Docker use the exact absolute POSIX path Jellyfin sees inside its container. Use the same original bytes that were encrypted.

```sh
docker build --output type=local,dest=build/jellyfin integrations/jellyfin
odrm library "/library/Example (2025).mp4" \
  --key /private/owner/example.odrk --store /srv/ciphertext \
  --signing-key /private/signing/read.key --watch https://watch.example.org \
  --storage https://objects.example.org --maps /private/maps \
  --as-path "/media/Example (2025).mp4" --ttl 3600
```

4. In a test server, put `build/jellyfin/Jellyfin.Plugin.OdrmWatch.dll` and its license under the server's `plugins/OdrmWatch_0.1.1.0/`. Supply these environment variables and mount the maps read-only. Run the plugin with read access to those maps only. Use the same UID or narrowly scoped filesystem ACLs. No owner key files, signing secret, provider token or object mount is needed. Restart the test server after installing the DLL or changing origins. No restart is needed to add or renew maps.

```yaml
# Fragment for a Jellyfin container, adjust paths and HTTPS origins.
environment:
  ODRM_MAP_DIR: /odrm-maps
  ODRM_WATCH_ORIGIN: https://watch.example.org
  ODRM_STORAGE_ORIGIN: https://objects.example.org
volumes:
  - /private/maps:/odrm-maps:ro
  - /library:/media:ro
```

5. Open the mapped title, choose **Open in Watch** and supply the separate ODRK2 viewing key in Watch. A link is a timed bearer grant to ciphertext. Treat the maps, full URLs, Jellyfin responses, histories and browser extensions as sensitive. Share the key separately through a trusted channel. This integration intentionally has no included-key mode.
6. Reissue with `--refresh` for an existing mapped path. Remove its map file to hide future handoffs or remove the plugin to stop offering links. Existing grants remain valid until expiry, and recovered copies remain usable. The owner command compares the full input SHA-256 to the authenticated object manifest. This does not scan every ciphertext record. Use [restore](byte-watch.md#first-run) for exact full verification.

## Updating a library without a stale handoff

1. Locate the map filename reported by `odrm library`. Move it out of the mounted directory and refresh the item in Jellyfin Web. Verify the link disappears before the source changes.
2. For a renewed grant on an unchanged file, leave its valid map in place and rerun the original command with `--refresh`. For changed bytes, create a fresh object and key after the old map has been withdrawn. A worker completion alone does not remap a Jellyfin path.
3. Restore the new original into a private directory, compare it with the updated source and issue a new mapping without `--refresh`. Reload the item and open Watch with the new key. An earlier signed link can still authorize reads until expiry.

## What the server reads

Map names are the lowercase SHA-256 of the exact UTF-8 POSIX item path plus `.json`. A path hash is guessable. The v1 JSON includes only object ID, original size, modification time in milliseconds, expiry and a read signature. Treat it as private authorization data. The plugin reconstructs a v2 link using its configured origins and narrow field validation. It never accepts a destination URL or a decryption key from a map. Missing, malformed, expired, symlinked and visibly changed entries yield no link once the server sees the change. Docker Desktop can lag behind a host rename. One repeat still displayed the old link immediately after replacing a synthetic file. In the instrumented repeat three server-side probes saw the old size. The new size became visible after 537 ms including Docker command overhead, and the first API query after that hid the link. Before switching versions, move the relevant map to a private directory outside the mount and reload the item until the server stops offering the link. Previous grants can still be used until they expire. An invalid signature is rejected by the object origin. A same-size replacement with the original millisecond timestamp kept the old link in **both** server tests. The owner rejected a refresh against its changed digest. For a changed title, keep the old map withdrawn, encode the replacement with a new key, verify a full restore and publish a new map. Treat mappings as part of the upgrade process. Keep map writers trusted. A malicious party with library administration rights could put a different external link in a library. Check the Watch origin before entering any key.

## Plex and Silo

[Plex removed support for plugin playback](https://support.plex.tv/articles/201053748-overview/). [Silo Server](https://github.com/Silo-Server/silo-server) advertises a Jellyfin-compatible API and is pre-release. API compatibility does not establish support for a Jellyfin .NET plugin. For either, run the same owner command with `--companion /private/links/example.html` in place of `--maps` and `--as-path`. It writes an independent HTML link to the same separate-key Watch player. Open it in a browser or distribute it privately. No scripts, API token, title, source path or decryption key are embedded. The signed grant is sensitive. Choose a new file to renew. This companion does not modify either server.

## Verification

`python tests/jellyfin_local.py` uses a local Docker engine, the plugin built above, FFmpeg, npm dependencies, Python browser dependencies and Chromium. Set `CHROME_BIN` when using an existing executable. It initializes an isolated server from scratch in a network namespace with only loopback. The host sees no exposed Jellyfin port. Generated media and maps are mounted read-only, and owner keys remain outside the server.

Tested on Jellyfin 10.11.5 and Apple Silicon. Compilation had zero warnings. The library contained a generated six-second MP4 and a second hard-linked title. The real API exposed the grant for the mapped item only. The test relays the bundled Jellyfin Web client's HTTP requests to the isolated container, signs in, opens the item, clicks **Open in Watch**, selects the key in Chromium, checks encrypted captions and requires the media clock to advance. A separate clean browser opened the companion, too. Malformed, expired and replaced entries disappeared. A renewal worked and publishing a stale original failed. This earlier run did not cover identical size and mtime. The Linux run below adds that case. No existing server was modified.

### VEIL extension 0.1.1.0

VEIL 6.1.0 distributes the extension in a separate GPL-3.0-only ZIP. On Linux x86-64 it built with .NET SDK 9.0.321 and the pinned 10.11.5 API assemblies. An offline rebuild reproduced the DLL and the test ZIP byte for byte. The release ZIP updates the licensing description in the README and the matching checksum entries. The DLL remains identical. The same DLL ran against 10.11.5 and 12.4.0 with the servers and web clients extracted from their pinned images. Each disposable server used a private network namespace, temporary configuration and read-only media. The test used HTTP for the generated companion and exercised Jellyfin Web, signed map selection, wrong-key rejection, separate key delivery, audio, captions, seeking, renewal, expiry and withdrawal in Chromium. Both versions retained a link for a same-size same-time replacement until the map was withdrawn. Follow the replacement procedure above.

### Earlier Linux x86-64 tests and two server releases

On 16 December 2026, the same version 0.1.0.0 DLL compiled against Jellyfin 10.11.5 with .NET SDK 9.0.321 and zero warnings ran in both pinned servers. The test used a six-second H.264/AAC pattern, encrypted WebVTT and an unmapped hard link. Chromium 156 opened each server's bundled Web client.

| Check | 10.11.5 | 12.4.0 |
| --- | --- | --- |
| Read-only Admin server identity and active plugin | Passed | Passed |
| Open mapped item in Jellyfin Web, choose **Open in Watch**, supply a separate key | Passed | Passed |
| Audio decoded, caption shown and clock advanced after seeking to four seconds | Passed | Passed |
| Companion rejected the wrong key and accepted the matching file | Passed | Passed |
| Missing, malformed, expired or visibly changed mapping hidden | Passed | Passed |
| Different bytes with identical length and mtime | Old link visible | Old link visible |
| Full owner digest check refused stale refresh, map withdrawal hid link | Passed | Passed |

The test read the replacement's SHA-256 **inside** the server before observing the same-metadata result. The plugin uses size and modification time to avoid hashing a whole movie on each detail view. A separate full restore matched the original. Only HTTP requests to the isolated server were relayed. The test kept WebSockets disconnected. Real-time notifications, TV clients, remote mounts and upgrades of an existing server are outside these checks.

```sh
docker build --output type=local,dest=build/jellyfin integrations/jellyfin
python tests/jellyfin_local.py --server-version 10.11.5 --http-companion
python tests/jellyfin_local.py --server-version 12.4 --http-companion
```

The optional `--http-companion` serves exactly the generated HTML through one in-memory browser route for managed Chromium installations that restrict file URLs. Omit it to check a local HTML file directly. The Linux lab flattened the pinned official images to fit Docker's copy-based storage driver. It placed scratch configuration and cache on temporary memory filesystems. Server binaries, plugin, Web client, media and Watch code were unchanged.

### Plex and Silo companion qualification

On 16 December 2026, each test started a fresh service and mounted a six-second synthetic MP4 read-only. A separate owner process encrypted the same source, issued an expiring HTML handoff and verified an exact restore. The server never received the ODRK, signing key, grant or store mount. A clean Chromium session opened the generated page through a private in-memory HTTP route, clicked **Open in Watch**, rejected a wrong key, accepted the correct file, showed the caption, decoded audio and continued after a seek. The original remained byte-identical and the sole file in the test library.

| Service | What the real application did | Scope |
| --- | --- | --- |
| [Plex Media Server 1.43.6.11212](https://github.com/plexinc/pms-docker) | Returned the expected unclaimed identity and served the bundled Web HTML. The configured service UID could read the sample. | No account claim, signed-in library scan, Plex player or native plugin was exercised. The companion runs in the browser. |
| [Silo Server build 3532](https://github.com/Silo-Server/silo-server/tree/5de016e815a186e8b0f0f626de83b60d53e1805a) | Started with PostgreSQL and Redis. The native v2 API set up a disposable local account, created a Movies library, accepted a scan and returned the single expected movie in that library. | Indexing and standalone companion verified. No native .NET plugin or Silo player integration was tested. |

Use a local, unprivileged Docker environment with sufficient space, the [development setup](compatibility.md#reproduce-the-combined-checks), FFmpeg and Chromium with H.264/AAC support. These commands accept no server address, account credentials or existing media. Initial image downloads need network access. Each server and its API probe run together in a network namespace with only loopback. The probes receive no host ports. Local configuration and catalog data are disposable. Run the server tests one at a time.

```sh
python tests/companion_servers.py plex
python tests/companion_servers.py silo
```

The Linux test used the pinned upstream filesystems flattened for a copy-based Docker driver. The Silo test staged the same image's `/usr/local` and `/usr/share` trees in temporary memory before launching its supplied `/init`. No application binary was patched. The scripts use upstream images directly on standard Docker installations. A future server upgrade or a managed browser's local file policy can change results.

### Direct HTML file check

Use the [development environment](compatibility.md#reproduce-the-combined-checks) on a POSIX host. Install FFmpeg with libx264, Python Playwright and a Chrome or Chromium build with H.264/AAC support. Set `CHROME_BIN` to that executable and install the Watch assets with `npm ci --ignore-scripts --no-audit --no-fund`. Run `python tests/companion_file.py` as an unprivileged user. The check needs neither Docker nor an existing server. It creates two disposable loopback origins, so keep outbound traffic to those origins available.

On Apple Silicon, Chrome 152.0.7977.83 opened the generated `file:` URL, followed **Open in Watch** and cleared the link fragment before prompting for a key. Two clean contexts rejected a wrong key for the correct movie ID. One then accepted an `.odrk` file and the other accepted the equivalent text. Each played the 12-second 1280×720 H.264/AAC sample through the range worker, displayed the first WebVTT cue, sought to eight seconds and advanced into the second cue. The test checked decoded audio bytes. It also verified the complete movie and WebVTT against separate SHA-256 digests.

A blocked local file is a browser or deployment constraint. The server tests above serve the same HTML privately over HTTP. They exercise link handling without establishing that a particular browser accepts `file:` navigation.
