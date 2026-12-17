[VEIL](README.md)  /  **Playback**  /  6.1.0

## Play on the computer running VEIL

**Loopback is local to a single computer.** To watch on a phone, another computer or a TV, use [separate, reachable HTTPS services](HTTPS.md). Never expose the desktop owner port.

### Desktop services

Open **Admin → Destinations → Local storage**. The owner normally listens on `127.0.0.1:8765`, Watch on port `8910` and the store on `8911`. If a playback port is busy, the app picks an available port and shows it in Admin. Choose **Open Watch**. An empty link field is the expected first screen.

![Local storage verified with a Watch player and signed store on the default loopback ports](images/local.png)

The picture shows the default pair. Use the two addresses printed by **your** app. If they change, issue fresh links. **Verified** checks player trust and a browser range preflight without reading any movie. A complete playback and restore test is separate.

| Platform | Default playback workspace |
| --- | --- |
| macOS | `$HOME/Library/Application Support/O-DRM/Playback` |
| Windows | `%LOCALAPPDATA%\O-DRM\Playback` |
| Linux | `$XDG_DATA_HOME/o-drm/playback` or `$HOME/.local/share/o-drm/playback` |

The app creates `objects/` and `signing.key`. The signer authorizes reads of ciphertext. Each movie has a different viewing key. The desktop keeps the objects and signer when it exits. It never scans the library.

### Use the desktop store

Install the [Command line](CLI.md), keep the desktop running, and open **Setup → Local storage**. Run this example from the source checkout with the CLI environment active. It uses the bundled synthetic movie and the **default Mac workspace and ports**. Substitute the paths and addresses shown in Admin if different. The command writes one persistent test object. Use fresh key and link filenames for another trial.

```sh
umask 077
playback="$HOME/Library/Application Support/O-DRM/Playback"
odrm encode static/orbit.mp4 --store "$playback/objects" --key-out "$playback/movie.odrk"
odrm share --key "$playback/movie.odrk" --signing-key "$playback/signing.key" \
  --watch http://127.0.0.1:8910 --storage http://127.0.0.1:8911 --out "$playback/watch.link"
```

Paste the complete contents of `watch.link` from the playback workspace into Watch and select `movie.odrk` from that same folder. Keep both files outside `objects/`. Seek and enable captions if present. Use the [restore procedure](Encode-and-restore.md) for full integrity. For desktop archives ending in `.odrm`, use **Settings → Movie keys** instead.

### Standalone demo

This alternative uses a single origin on port 18787 and a separate test signer. It overrides the CLI default of 8787. If you pick another free port, use it in the share command, server command and browser. Complete [Encode and restore](Encode-and-restore.md) and the [static Watch build](CLI.md) first. Continue in the terminal where `demo` is set, from the checkout.

```sh
odrm init-signer --out "$demo/private/signing"
odrm share --key "$demo/private/movie.odrk" --signing-key "$demo/private/signing" \
  --watch http://127.0.0.1:18787 --out "$demo/private/watch.link"
odrm serve --port 18787 --store "$demo/objects" --signing-key "$demo/private/signing" --viewer build/watch
```

Open `http://127.0.0.1:18787/` on this host. Use `private/watch.link` and `private/movie.odrk` from that demo folder. Stop the test with **Ctrl+C**. The default grant lasts one hour. Use a new link filename to renew.

### Diagnose startup

A missing or invalid signer next to existing objects requires the original signer or a separate empty workspace. Keep POSIX folders private to the owner with mode 0700. Keep signing keys private and avoid symlinks. Use `--local-dir` with a different private folder or `--no-local-services` for an independent deployment. **Reset defaults** returns to this launch’s local addresses. [Startup and recovery details](../admin.md#built-in-local-playback).

---

[← Watch and share](Watch.md)  ·  [All guides](README.md)  ·  [Self-host Watch →](HTTPS.md)
