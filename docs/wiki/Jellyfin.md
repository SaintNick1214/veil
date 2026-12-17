[VEIL](README.md)  /  **Library**  /  6.1.0

## Add an Open in Watch link to Jellyfin

**Tested on Jellyfin 10.11.5 and 12.4.0 with Jellyfin Web.** The optional plugin adds a link to the details of a mapped video. Jellyfin’s normal Play button still serves the original. Anyone who already has access to it keeps that access.

### Prepare a test library

Use a disposable Jellyfin server, the [Command line](CLI.md) and a working [HTTPS player and signed store](HTTPS.md). The recipient must be able to reach both origins. In **Admin → Integrations → Jellyfin**, test the server origin. This reads public server identity. It cannot install the plugin or validate a library mapping.

1. Download [VEIL Watch for Jellyfin 0.1.1](https://github.com/SaintNick1214/veil/releases/download/v6.1.0/VEIL-Jellyfin-0.1.1.zip). Check its digest against [SHA256SUMS.txt](https://github.com/SaintNick1214/veil/releases/download/v6.1.0/SHA256SUMS.txt).
2. Stop the disposable server. Extract the entire `OdrmWatch_0.1.1.0/` folder into its plugins directory. The folder contains the DLL and GPL text. Keep the source archive separately. Keep all owner keys and encrypted objects off the plugin mount.
3. Restart the server and confirm the plugin is active. To build it yourself instead, use [the separate build instructions](../../integrations/jellyfin/README.md) or this command in the VEIL source root.

```sh
docker build --output type=local,dest=build/jellyfin integrations/jellyfin
```

The separately packaged [plugin](../../integrations/jellyfin/README.md) uses [GPL-3.0-only](../../integrations/jellyfin/LICENSE). Preserve its source and license when distributing it. Move old installations outside the plugin directory before upgrading. The 0.1.1.0 DLL built against the pinned 10.11.5 assemblies ran on both servers. For the standalone archive, extract the complete `OdrmWatch_0.1.1.0/` folder to the server’s plugins directory. Keep the source folder and ZIP separately. The desktop does not install the extension. In **Dashboard → Plugins**, verify that **VEIL Watch** is active. An Admin server-identity check only confirms that Jellyfin responds. Verify the plugin separately by opening a mapped title.

### Map one item

Use the sample object from [Encode and restore](Encode-and-restore.md) and the signer from [Self-host Watch](HTTPS.md). In the shell where `demo` is set, create a fresh test library and maps directory. Replace the two example origins before use. The path in `--as-path` must exactly match the absolute POSIX path **inside Jellyfin**.

```sh
mkdir "$demo/library" "$demo/maps"
cp static/orbit.mp4 "$demo/library/Orbit.mp4"
odrm library "$demo/library/Orbit.mp4" --store "$demo/objects" \
  --key "$demo/private/movie.odrk" --signing-key "$demo/private/https-signing" \
  --watch https://watch.example.org --storage https://media.example.org \
  --maps "$demo/maps" --as-path /media/Orbit.mp4 --ttl 3600
export ODRM_DEMO="$demo"
```

The owner compares the input’s full digest with the authenticated manifest. A complete ciphertext check still needs [restore](Encode-and-restore.md). Supply the following service fragment on the machine with the test directories. Use the same origins and mount paths as above.

```yaml
environment:
  ODRM_MAP_DIR: /odrm-maps
  ODRM_WATCH_ORIGIN: https://watch.example.org
  ODRM_STORAGE_ORIGIN: https://media.example.org
volumes:
  - "${ODRM_DEMO}/maps:/odrm-maps:ro"
  - "${ODRM_DEMO}/library:/media:ro"
```

Give the server read access to just the maps and test library using the matching UID or narrowly scoped ACLs. Start the test server after setting the environment. Add `/media` as a test library and let Jellyfin scan it. Keep maps private. Each map can authorize a timed read of ciphertext.

### Verify and maintain

1. Open **Orbit** in Jellyfin Web and choose **Open in Watch**. Check the player origin before selecting the separate `movie.odrk`. No movie key travels through Jellyfin. Check captions and a seek.
2. Confirm an unmapped item has no link. If a mapped item lacks one, check exact path, plugin version, map visibility, permissions, expiry and whether the client displays external links.
3. For an unmodified item, repeat just the `odrm library` command with `--refresh` to renew the map. No restart is needed. Before replacing an item, withdraw its mapping and confirm the server stops offering it. Re-encode changed bytes and create a fresh mapping.

### Replace a movie safely

**Withdraw the old map first.** In both tested versions a different file with the same size and modification time kept the previous Watch link visible. A SHA-256 check inside the server confirmed the bytes had changed. The full owner digest check then refused a refresh. The old link disappeared after the map was withdrawn.

1. Use the map filename reported by `odrm library`. Move it to a private folder outside the mounted maps directory. Reload the title in Jellyfin Web and confirm that **Open in Watch** is gone. A mounted filesystem can lag.
2. Replace the source, encode the new bytes with a fresh object and key and restore to a separate file. Compare the restore with the new source.
3. Issue a new map without `--refresh`. Reload the item, follow the link and select the new key. An automatic import job does not rewrite the map.

**What passed** · In clean libraries the plugin mapped one movie while omitting a second hard-linked title. Jellyfin Web sign-in, item selection, link click, separate key, audio decoding, a visible caption and a jump to four seconds passed. Malformed, expired and visibly changed entries were hidden. The owner renewed a valid map without restarting the server. Existing grants remain valid until expiry. [Release implementation](../library.md) · [Two-version test and reproduction steps](../library.md#earlier-linux-x86-64-tests-and-two-server-releases).

---

[← SABnzbd](SABnzbd.md)  ·  [All guides](README.md)  ·  [Plex and Silo →](Companions.md)
