# VEIL · Video Encryption for Independent Libraries

[**Browser extension 0.5.6**](Browser-extension.md)  ·  [**Download VEIL 6.2.0**](https://github.com/SaintNick1214/veil/releases/tag/v6.2.0)  ·  [Upgrade from O-DRM](Upgrade.md)  ·  [Install the desktop app](Desktop.md)  ·  [Open a shared movie](Watch.md)  ·  [Check support](Compatibility.md)

![Original, encrypted carrier and verified recovery of the same synthetic scene in VEIL](images/panes.png)

Encrypt a video on your computer, keep the key and see what a recipient can recover. The eight-second [Orbit sample](../../static/orbit.mp4) is enough to try the entire local workflow.

**What comes with the desktop app?** The portable app includes video comparison, Admin, Watch and signed local storage. The command-line encoder, library worker, hooks and Jellyfin plugin are **separate installs**.

**Where will playback happen?** The built-in Watch and store work on **this computer only**. A phone opening `127.0.0.1` reaches the phone itself. For another device, use [a reachable HTTPS player and store](HTTPS.md) or a [verified Stream watch link](Cloudflare-Stream.md).

**First launch** · [Run from source](CLI.md#desktop-from-source) or use a verified archive. [Get VEIL 6.2.0](https://github.com/SaintNick1214/veil/releases/tag/v6.2.0). In **Admin → Destinations → Local storage**, check for **Verified** and choose **Open Watch**. Start with a short sample to verify recovery locally before connecting a provider. Keep an independent backup of each movie key.

## Find your starting point

| I want to… | Follow these guides |
| --- | --- |
| Try the desktop app offline | [Desktop quick start](Desktop.md) → [First movie](First-movie.md) → [Quality and size](Quality-and-size.md) |
| Save an exact original and seek in the browser | [Command line](CLI.md) → [Encode and restore](Encode-and-restore.md) → [Local storage](Local-storage.md) |
| Watch a link somebody sent me | [Watch and share](Watch.md) · [Mobile and Safari](Mobile.md) · [Troubleshooting](Troubleshooting.md) |
| Watch a VEIL movie on YouTube, Plex Web or another site | [Install browser extension 0.5.6](Browser-extension.md) · [YouTube](YouTube.md) · [Plex Web](Browser-extension.md#plex-web) |
| Configure services and monitor processing | [Admin Center](Admin.md) · [Jobs and recovery](Jobs.md) · [Security and backups](Security.md) |
| Put encrypted data in object storage | [S3 and RustFS](S3.md) · [Cloudflare R2](R2.md) (CLI) · [Self-host Watch](HTTPS.md) |
| Use a provider that converts uploaded video | [Cloudflare Stream](Cloudflare-Stream.md) · [Mux](Mux.md) · [PeerTube](PeerTube.md) · [Grid provider CLI](Provider-CLI.md) |
| Open a library item in Watch | [Jellyfin](Jellyfin.md) |
| Encrypt a finished import | [Queue and worker](Queue.md) → [Hook setup](Hook-setup.md) → [Sonarr](Sonarr.md) or [Radarr](Radarr.md) |
| Process standalone completions | [NZBGet](NZBGet.md) or [SABnzbd](SABnzbd.md) |
| Deploy headlessly | [Docker Compose](Docker.md) · [Homebrew, apt and dnf](Packages.md) |
| Understand the data or contribute | [Files and formats](Formats.md) · [Compatibility](Compatibility.md) · [Build and verify](Contributing.md) |

## Choose the storage format

| If the destination… | Choose | What happens at playback |
| --- | --- | --- |
| Keeps files byte for byte | **ODRB**, an encrypted object | Watch requests and authenticates just the ranges it needs. Run a separate restore to verify the entire original. |
| Accepts video and transcodes it | **Grid** or **Classic**, an H.264 carrier | The decoder reconstructs the complete selected layer. A damaged rendition can prevent all playback. |
| Is your own disk and you want a desktop archive | **.odrm** from the comparison app | Reopen the archive with the matching saved movie key in the desktop app. |

> **Before sharing** · A complete link with its key is enough to watch and keep the movie. For separate delivery, send the viewing key through another trusted channel. Expiry can stop new requests. It cannot erase copies.

[Project overview](../../README.md)  ·  [Verification reports](../compatibility.md)  ·  [Version changes](../../CHANGELOG.md)

### Technical references

[Desktop walk-through](../../README-DESKTOP.md#try-it) · [Admin](../admin.md) · [Encoder and Watch](../byte-watch.md) · [Providers](../providers.md) · [Library handoff](../library.md) · [Worker and hooks](../queue.md) · [Compatibility evidence](../compatibility.md)
