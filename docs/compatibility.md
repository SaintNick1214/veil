# VEIL deployment and compatibility

**[Browser extension 0.5.6](wiki/Browser-extension.md)** restores authorized VEIL Grid movies in place on [YouTube](wiki/YouTube.md) and [Plex Web](wiki/Browser-extension.md#plex-web). Other top-level HTML players can work when their frames are readable and the rendition preserves enough data. The [test matrix](../integrations/browser-extension/TEST-MATRIX.md#what-has-been-checked) distinguishes playback with a saved key from an online grant.

The following reports describe the versions tested before the rebrand. See [current coverage](wiki/Compatibility.md) and [migration checks](wiki/Upgrade.md).

**Start with the byte store and Watch** for self-hosting. An original can be restored byte for byte and a browser can request only the records it needs. Use Grid when a service accepts only ordinary video uploads. Qualify each rendition independently. No provider account is needed for the local baseline.

The desktop sources include Admin, built-in Watch, signed local storage and the Windows reader cleanup fix identified in the [5.2.1 checks](portable-checks.md). The CLI, worker and integration packages are separate. Local playback needs no public deployment or paid service.

| Goal | Where to begin | Prior verification | Outstanding limits |
| --- | --- | --- | --- |
| Start desktop playback | [Local playback](admin.md#built-in-local-playback) | Isolated launch, busy ports, signed ranges, key reuse across restarts, browser playback and seek | Loopback only. Use an independent HTTPS deployment to share across devices |
| Manage the owner app | [Admin](admin.md) | Mac launcher and extracted Apple Silicon build in Chrome, encrypted profile exchange, local and RustFS playback, worker snapshots and six disposable service checks | Cloudflare and Mux Admin calls are mocked. Provider write access and exact delivery require separate tests |
| Encode and restore | [CLI and ODRB v2](byte-watch.md) | AES-GCM per record, authenticated manifest, full checked restore, dedicated playback copy and encrypted WebVTT | Playback needs a native codec. Whole-file verification is a separate operation |
| Static playback | [Watch](../viewer), [Safari tuning](safari-ranges.md), [iOS 26.5 and 27.0](mobile-checks.md) | Signed ranges on separate origins, included and separate key, wrong-key retry, seek, captions, audio track and late failure in iOS Simulator | [One physical iPhone Wi-Fi check](mobile-checks.md#physical-iphone-field-check) confirmed a manual jump and audible alignment. Cellular and post-switch resumption remain unverified |
| No managed storage | [Signed origin](byte-watch.md#two-independent-services) | Read-only HMAC grants, exact CORS origin, HTTP 206, expiry, corrupted or missing bytes | [Caddy TLS, HTTP/2 and 16 local contexts passed](https-watch.md). Check real capacity on the intended deployment |
| Containers | [Compose](deployment.md) | Unprivileged isolated encoder, static nginx Watch and signed store. Actual Safari capture below, clean Chromium key import, independent restore | Apple Silicon Docker Desktop. Remote hosts and orchestration untested |
| Package managers | [Local builds](deployment.md) | Homebrew Apple Silicon, Debian 13 apt and Fedora 43 dnf install, test and separate uninstall | Unsigned local packages. No hosted repositories, Intel Mac, legacy yum or RHEL test |
| Storage and video providers | [API and cost matrix](providers.md) | [RustFS 700 MB playback and 5 GiB multipart transfer](object-qualification.md). PeerTube 9.0.1 original H.264 passed, its 720p transcode failed all 109 records. [Private Stream and Mux tests](live-providers.md) verified 1080p recovery and access expiry | [R2 Standard](object-qualification.md#cloudflare-r2-standard) passed hosted CLI verification on a 10.54 MB object. R2 multipart is unverified. The desktop S3 editor excludes R2. Stream ≤480p failed. [Mux Watch](mux-watch.md) passed on Chromium. [Grid MP4 passed on two simulated Safari runtimes](mobile-checks.md#grid-mp4-reader). Live mobile Mux remains unverified. No YouTube provider retrieval adapter |
| Library handoff | [Jellyfin plugin](library.md) | Jellyfin 10.11.5 and 12.4.0 API and Web sign-in, mapped link click, key selection, captions, audio decode and seek | [Withdraw maps before replacements](library.md#updating-a-library-without-a-stale-handoff). Equal size and mtime can retain an old link. Other clients unverified. |
| Automatic local encryption | [Worker](queue.md), [service adapters](hook-clients.md) | [Six native events and exact restores on Apple Silicon and Linux x86-64](hook-clients.md#verify-native-import-and-completion-events) from four service images. Separate hard-link, retry, scope and failure checks | POSIX, one local worker. No live download, existing service changes or distributed queue |

## Evidence from the final Compose deployment

An iPhone 17 Pro simulator running iOS 26.5 opened an included-key link to the stock nginx Watch build and separate signed HTTP origin. The visible test clock reads 4.083 seconds with the first encrypted caption on screen. A separate clean Chromium recipient selected a key file. The original was a 24-second, 10,530,487-byte synthetic MP4. The ciphertext contained 82 records including encrypted captions and measured 10,532,447 bytes. A full original restore matched every byte. The [independent delivery benchmark](providers.md#same-file-local-comparison) excludes the caption track, explaining the small size difference.

<img src="safari-compose.png" alt="Mobile Safari in the disposable simulator playing the synthetic test pattern at 4.083 seconds with First caption and authenticated Original playback at 1280 by 720." width="340">

## What a link does

The storage host receives an object identifier, a time-limited read grant and encrypted bytes. Watch obtains the viewing key from a URL fragment or from the recipient. The complete included-key URL is sensitive. Share it only through a trusted channel or keep the key out of band. Serve Watch from a trusted, controlled origin without injected scripts, analytics or URL logging. Access expiry can prevent new reads. It cannot remove a copy already recovered by an authorized viewer.

## Reproduce the combined checks

The final clean-export run used only the tracked sources, omitting the old portable downloads. It used Python 3.12, npm, a C++17 compiler, FFmpeg with libx264, Docker Desktop and an existing Chromium executable. Set `CHROME_BIN` to that executable. The direct CLI only needs the dependencies described in [the first run](byte-watch.md#first-run). The additional dependencies below are for development and provider tests.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install '.[s3]' -r deploy/core.txt -r deploy/providers.txt -r destinations/requirements.txt playwright
npm ci --ignore-scripts --no-audit --no-fund
python grid/build.py
python viewer/build.py build/watch
odrm queue --help
python tests/byte_checks.py
python tests/object_checks.py
python tests/provider_checks.py
python tests/queue_local.py
python tests/queue_container.py
python tests/compose_local.py
python tests/byte_browser.py --chrome "$CHROME_BIN" \
    --cases included,recipient,late-loss,tampered,expired,missing,ignored-range,no-cors \
    --report build/clean-browser.json
```

The clean export passed all four byte-store groups, five provider groups, six queue groups, both Compose scenarios and all eight browser cases. Dedicated [service image](hook-clients.md#reproduce-native-checks), [Jellyfin Web](library.md#verification), [native package](deployment.md#verification) and [mobile tests](safari-ranges.md) ran separately. These results cover test data and the listed versions only. They do not constitute an independent security audit.
