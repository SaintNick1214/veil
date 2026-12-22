[VEIL](README.md)  /  **Reference**

## What is available?

Start with the [latest VEIL release](https://github.com/SaintNick1214/veil/releases/latest) for the portable app, standalone Watch and encoder. Check the download against the `SHA256SUMS.txt` from that same release.

**Update Watch before sharing new Grid or Classic carriers.** Carriers created by VEIL 6.2 use ODC6/ODC7 and need Watch 6.2 or later, even when encoded with six repair frames. Watch 6.2 still plays older ODC2–ODC5 carriers. ODRB encrypted byte storage is unchanged. See [Upgrade](Upgrade.md) for replacing an older self-hosted Watch build.

**Jellyfin 0.1.1 is separate.** Get the optional [Open in Watch plugin](Jellyfin.md) from the [VEIL 6.1.0 release](https://github.com/SaintNick1214/veil/releases/tag/v6.1.0). It adds an external link for mapped items; it does not decrypt through Jellyfin’s normal Play button.

The package and integration results below apply only to the versions and configurations tested.

| Availability | Scope |
| --- | --- |
| **Desktop** | Comparison, local archives, Cloudflare Stream, Admin, built-in Watch and signed loopback storage. Extract the [portable archive](Desktop.md) for your platform. |
| **Browser extension 0.5.7** | [Separate unsigned download](Browser-extension.md#download-and-install) for desktop Chrome and Firefox 142+. Temporary installation in Firefox and unpacked installation in Chrome. |
| **Separate downloads and source tools** | CLI, static Watch builds, Docker, local preview packages, object and video adapters, POSIX worker, submission clients and Jellyfin extension. |
| **Since O-DRM 5.3.0** | [Cloudflare R2](R2.md) via the owner CLI and [additional Jellyfin Web checks](../library.md#verification). |
| **Migration tests** | [Upgrade, rollback and compatibility](Upgrade.md) using local synthetic media. See [how to repeat the checks](Contributing.md). |
| **Unverified** | A passing check applies to the configuration and version tested. Check each service and client independently. |

## In-place playback by player

| Player | What works | What to check |
| --- | --- | --- |
| [YouTube](YouTube.md) | Earlier releases played VEIL Grid media on an authorized watch page. | Test the processed upload at the intended quality. VEIL provides no YouTube upload or download adapter. |
| [Plex Web](Browser-extension.md#plex-web) | Local Plex Web in Chrome played a carrier using a saved viewing key. Hosted playback was confirmed on an earlier release. | Prefer Direct Play. Native clients, casting and every remote or transcoded stream are outside these results. |
| [Another web player](Browser-extension.md#try-another-player) | The same reader works on readable top-level HTML video. Synthetic tests cover MP4, custom controls and video served from another origin with permission. | Embedded frames, protected media, unreadable pixels and damage from transcoding can prevent playback. Try the delivered rendition. |

A successful viewing-key test does not establish that an online grant works on the same site. See the [versioned test matrix](https://github.com/SaintNick1214/veil/blob/browser-extension-v0.5.7/integrations/browser-extension/TEST-MATRIX.md#what-has-been-checked) for browser and grant coverage.

## VEIL 6.1.0 package checks

All three extracted archives passed the same seven browser suites with synthetic media. These exercised MKV preview, saved keys, both carrier encoders, quality selection, a 5K original, multiple audio tracks, subtitles and the encrypted view. Four local transcode cases per platform recovered the protected payload exactly. A successful local test cannot predict a hosted rendition.

| Download | Verified | Before you start |
| --- | --- | --- |
| [Apple Silicon](Desktop.md#apple-silicon-mac) | The public ZIP matched its checksum. A fresh command-line download opened Watch from Admin, played signed ranges, sought and restored the exact original after restart. | Ad hoc signature. No Apple Developer ID signing or notarization. Safari download and first-open policy were not tested. |
| [Windows x64](Desktop.md#windows-x64) | Both launcher names resolved the installed Microsoft Visual C++ runtime. A simulated missing runtime displayed the prerequisite. | The ZIP is unsigned. Install the current Microsoft x64 runtime if prompted. |
| [Linux x64](Desktop.md#linux-x86-64) | The extracted application ran on Debian 13 x86-64. Local playback, Admin, signed reads, restart and recovery passed. | Use current glibc, libstdc++ and libgcc. The binaries reference glibc 2.38 and GLIBCXX_3.4.29. |
| [Standalone Watch](Watch.md) and [encoder](CLI.md) | Separate and included keys, seeking, missing data, corruption, expiry and wrong-key rejection. An independent restore checked the complete file. | A playback session authenticates just the chunks it reads. Keep a separate key backup. |
| [Jellyfin 0.1.1](Jellyfin.md) | The independent rebuild reproduced the plugin archive. The DLL accepted a valid CLI-generated map and rejected expired and malformed entries. | The full server tests below are earlier runs. Withdraw the old map before replacing a movie. |

Compare a **6.1.0** download with the [6.1.0 checksums](https://github.com/SaintNick1214/veil/releases/download/v6.1.0/SHA256SUMS.txt). [Repeat the package tests](../../packaging/BUILD.md#test-an-extracted-build) with a disposable library.

## Earlier deployment and integration tests

These measurements come from the O-DRM implementation carried into VEIL. Verify the specific client, host and provider account before relying on them.

### Desktop, playback and deployment

| Component | Evidence | Boundary |
| --- | --- | --- |
| [Desktop quick start](Desktop.md) | Apple Silicon macOS and Windows x64 launch and local tests. Linux x64 exercised under emulation. | Native Linux hosting and Intel Mac builds are separate from that evidence. |
| [Admin Center](Admin.md) | Startup, busy ports, signed ranges, encrypted profile exchange, browser playback and worker snapshot. | The profile checks for Stream and Mux used mocked API responses. See the separate delivery tests below. |
| [Watch and share](Watch.md) | Chromium, separate key and included link, seek, wrong key, expiry, missing or corrupt data, CORS and ignored ranges. | Playback authenticates requested data. Run a full restore to check every original byte. |
| [Mobile and Safari](Mobile.md) | Safari on iOS 26.5 and 27.0 simulators. One physical iPhone Wi-Fi check confirmed included-key playback, a caption, seeking and audible sync. | Physical separate-key entry, cellular, memory pressure and post-switch playback remain unverified. |
| [Self-host Watch](HTTPS.md) and [Docker Compose](Docker.md) | Loopback Compose, nginx, local Caddy TLS, HTTP/2 and 16 browser contexts. | Remote capacity and availability depend on deployment. |
| [Homebrew, apt and dnf](Packages.md) | Apple Silicon Homebrew, Debian 13 and Fedora 43 ARM64 install, tests and removal. | Local unsigned packages. RHEL, legacy yum and Intel Homebrew unverified. |

### Destinations

| Path | Evidence | Boundary |
| --- | --- | --- |
| [Local storage](Local-storage.md) | Signed HTTP 206, expiry, correct origin, browser seek and independent exact restore. | The desktop service is reachable on the same computer only. |
| [S3 and RustFS](S3.md) | RustFS tested with 700 MB playback and 5 GiB multipart transfer. | AWS S3 and MinIO deployments need their own privacy, hash, CORS and range checks. |
| [Cloudflare R2](R2.md) Standard · CLI | One private conditional write, three signed readbacks, browser seek, exact movie and WebVTT restore, denied anonymous access and expired grants. | Single default account endpoint and loopback Watch origin. R2 multipart and physical-device R2 playback unverified. |
| [Cloudflare Stream](Cloudflare-Stream.md) | Signed HLS, thumbnails, expiry and exact recovery at 1080p and 720p for one sample. Interrupted two-part tus tested below the normal switch. | 480p, 360p and 240p each yielded 0 of 109 records. The automatic 200 MB switch used a mock. |
| [Mux](Mux.md) | Signed highest static 1080p MP4, expiring range access, full digest and Chromium playback. | Requires an opt-in Watch build. Live mobile delivery unverified. |
| [PeerTube](PeerTube.md) | Experimental owner recovery on 9.0.1. Retained 1080p H.264 passed. | 720p transcode failed. No direct Watch link from this adapter. |

### How much did delivery cost in bytes?

One **24-second 720p movie** measured **10,534,026 bytes**. The signed object added 1,848 bytes. The Grid carrier was **109 seconds at 1080p**. Both providers received the same carrier. The links below explain the setup and its limits.

| Path | Stored or uploaded bytes | Delivered media for full recovery | First picture |
| --- | ---: | ---: | ---: |
| Local byte object | 10,535,874 | 10,535,874 for one complete object read | 131 ms after 393,816 bytes |
| Stream 1080p | 16,053,404 | 43,266,468 | 11,845 ms |
| Stream 720p | 16,053,404 | 98,405,463 | Unmeasured live |
| Mux 1080p static | 16,053,404 | 43,435,441 | Owner CLI in this comparison |

The local and Stream times used a warm Chromium player on different network paths. A full object read is shown for size comparison. The local player fetched only 1,704,696 bytes through its first seek. Grid required the complete verified layer first. **Lower resolution can cost more and recover less.** Use [Quality and size](Quality-and-size.md) and measure the actual rendition.

[Same-input delivery test](../live-providers.md) · [Object transfer tests](../object-qualification.md) · [Mux browser tests](../mux-watch.md)

### Library and import services

| Component | What passed | Limits |
| --- | --- | --- |
| [Jellyfin](Jellyfin.md) 10.11.5 and 12.4.0 | Jellyfin Web sign-in, mapped link, separate key, audio decoding, captions, seek and full restore. | Withdraw the map before changing a file. Equal size and mtime retained the old link. Direct Play still serves the original. |
| [Sonarr](Sonarr.md) 4.0.20.3014 and [Radarr](Radarr.md) 7.0.3.10918 | Tagged imports and replacements in disposable service images. | Successful import events only. Validate your tags and file mounts. |
| [NZBGet](NZBGet.md) 26.3 and [SABnzbd](SABnzbd.md) 5.2.0 | Successful standalone completion and excluded-category checks with generated local fixtures. | Use the downstream importer instead if it manages the library. |
| [Queue and worker](Queue.md) | Six native dispatches, two unique outputs, four reuses, six exact restores. Separate hard-link, retry and scope tests. | One local POSIX worker. Network filesystems and distributed workers unverified. |

[Service fixtures](../hook-clients.md#verify-native-import-and-completion-events) · [Playback evidence](../compatibility.md) · [Repeat the checks](Contributing.md)

---

[All guides](README.md)  ·  [Security and backups →](Security.md)
