<picture>
  <source media="(prefers-color-scheme: dark)" srcset="brand/veil-on-dark.svg">
  <img src="brand/veil-on-light.svg" alt="VEIL" width="296">
</picture>

# Video Encryption for Independent Libraries

[**6.1.0 downloads**](https://github.com/SaintNick1214/veil/releases/tag/v6.1.0)  ·  [Start here](docs/wiki/README.md)  ·  [Migrate from O-DRM](docs/wiki/Upgrade.md)  ·  [What works](docs/wiki/Compatibility.md)  ·  [Build](packaging/BUILD.md)

Encrypt a movie locally, keep its key and verify the result before sharing. Use a byte-preserving store for fast startup and exact recovery. If a video service transcodes uploads, compare the original with a video carrier and check the returned rendition. The local workflow needs no cloud account.

![Original, encrypted carrier and recovered Orbit sample](docs/wiki/images/panes.png)

| Start with | Use this route |
| --- | --- |
| A movie on this computer | [Run the desktop app from source](docs/wiki/CLI.md#desktop-from-source) and [verify a first movie](docs/wiki/First-movie.md). |
| A library or private store | [Install the CLI](docs/wiki/CLI.md), [encode and restore](docs/wiki/Encode-and-restore.md), then [connect a service](docs/wiki/Hook-setup.md). |
| A movie someone shared | [Open Watch](docs/wiki/Watch.md). A loopback address works on the machine serving it. For another device, use [trusted HTTPS](docs/wiki/HTTPS.md). |

VEIL is source-available under the [Personal Use License](LICENSE). Contact [Saint Nick LLC](COMMERCIAL.md) for commercial or institutional use. The desktop app launches Watch and signed storage. Install the CLI, worker, hooks and Jellyfin extension separately. Existing `odrm` commands also work as `veil-media`.

## Software, sources and permissions

Use media you are authorized to copy, convert, store and share. Keep the source and keys until you have verified a restore. Getting a viewing key does not grant rights to redistribute the movie.

The [desktop build](packaging/BUILD.md) carries the actual FFmpeg command sources and runtime inputs, with independent [component licenses](packaging/NOTICES.md). The [Jellyfin plugin](integrations/jellyfin/README.md) is packaged separately under [GPL-3.0-only](integrations/jellyfin/LICENSE). Those licenses remain independent of any application terms.

## Local Admin

Open **Admin** from the comparison app to check destinations, choose the default for Setup, configure scoped library integrations and inspect local jobs. [Read the Admin guide](docs/admin.md) for encrypted backups, the CLI and connection checks. Choose **Destinations → Local storage → Open Watch** to open the built-in player. The desktop app checks both services at startup. If either port is busy it uses a free loopback port and shows the addresses in Admin. Quit the app in its terminal to stop all three listeners.

## Standalone encoder and Watch

[Deployment and compatibility matrix](docs/compatibility.md) · [Safari playback evidence](docs/compatibility.md#evidence-from-the-final-compose-deployment) · [Submission-only service clients](docs/hook-clients.md)

[Run a local, byte-preserving demo](docs/byte-watch.md) with signed range requests, encrypted WebVTT and optional separate key delivery. The portable app provides both playback services. Install the [CLI](docs/byte-watch.md#first-run) separately to encode signed-store objects or run a library worker.

[Compare destinations and measured results](docs/providers.md) for local HTTP, S3-compatible storage, [Cloudflare R2 via CLI](docs/object-qualification.md#cloudflare-r2-standard), Grid, PeerTube and Mux. The 720p PeerTube transcode failed verification.

[Deploy the CLI, signed store and Watch separately](docs/deployment.md) with Compose, local Homebrew formulas or staged Debian and Fedora packages.

[Open a mapped Jellyfin item in Watch](docs/library.md) or generate a separate-key HTML link for a companion workflow.

[Queue completed library imports for local encryption](docs/queue.md) with Sonarr, Radarr or standalone NZBGet and SABnzbd hooks. The originals stay read-only.

## Mac desktop

For a verified Apple Silicon archive, extract the entire folder, then double-click **Start VEIL.command**. The portable build includes Python, FFmpeg and the Grid encoder. Quit any older O-DRM instance first to free port 8765. Use the same browser profile and local address to access saved keys. A session-only Stream connection must be entered again after restarting. It has no Apple Developer ID signature or notarization.

### Safari playback

For a Matroska file over 128 MiB, browsers with native HLS support such as Safari can play the source in short sections. The local service requests small ranges from the browser and prepares six-second segments. It keeps up to eight segments in memory and serves them on loopback. The comparison uses an H.264 preview up to 1080p and stereo AAC from the first audio track. Text captions load on demand. The two panes share caption requests for an unchanged MKV preview. Matching timestamps and text are deduplicated across adjacent sections. The player waits for a decoded frame, dimensions and duration because Safari may signal its first frame before reporting its size. This preview is for playback only. The original source, its dimensions and its byte count remain the basis for encryption.

Smaller MKVs, classic containers and files rejected by the browser get a temporary, seekable MP4 on the same computer. Compatible H.264 video can be copied without re-encoding. Other video is decoded locally and encoded as H.264 for playback. Temporary copies expire on release or inactivity. This fallback needs disk space for both input and output. The native editor accepts standalone MP4, MOV, Matroska, WebM, AVI, ASF/WMV, MPEG program or transport stream, Ogg, FLV and MXF containers. Decoding depends on FFmpeg. Internet playlists and protected media are outside this reader.

### Running from source

Use a current Safari or Chromium browser. The Mac launcher runs a loopback service at **http://127.0.0.1:8765/**. If this checkout already has `.venv` and `node_modules`, double-click **Start VEIL.command** in Finder. Leave the terminal open. Press Control+C in that terminal to stop the service. Double-clicking again while this copy runs opens the existing service.

First prepare the [owner browser command](packaging/BUILD.md#desktop-from-a-source-checkout). A matching portable copy already contains the complete `codec/` folder under `_internal/` or Windows `app/`. A source build needs that folder in its root. The separate CLI and Watch do not.

For a fresh checkout, install Python 3.12, Node/npm, a C++17 compiler (Apple Command Line Tools on Mac), FFmpeg with libx264 and the setts bitstream filter, and ffprobe. In the project directory run the following once.

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
npm ci --ignore-scripts --no-audit --no-fund
.venv/bin/python grid/build.py
./'Start VEIL.command'
```

The portable apps include a precompiled Grid helper. A source checkout without the helper offers Classic. On macOS, Classic and the local FFmpeg simulation can use up to ten CPU threads, leaving two cores free where possible. Key derivation and AES-GCM run in the browser. The native helper edits media on loopback and works with temporary files, including clear media, which it cleans up after the operation. Installers do not copy credentials. An unchanged browser profile and owner origin can keep previously saved encrypted records. Use the original browser and origin to back up a key, then import its password-protected backup into the new browser.

### Choose the output

* **Whole video** starts at **Original** with size reduction off, audio encrypted, and subtitles encrypted. These defaults preserve every file byte. Resolution options descend from the displayed dimensions with no 4K ceiling. Only smaller choices are offered. The browser or local FFmpeg must be able to decode the source. A smaller size uses Lanczos scaling and H.264 at CRF 18 with 8-bit 4:2:0 pixels. Use Original to preserve HDR or unusual pixel formats.
* **Reduce size** is optional. **Quality target** scores the selected resolution. A score of 100 bypasses extra scoring and compression after the chosen edits. **All frames** repacks without dropping video frames. It may discard metadata and confirmed silence. A repack can increase the size. Only the unchanged Original defaults guarantee an exact copy of the input file.
* **Audio** applies to all source audio tracks. **Encrypt** puts the sound inside the encrypted payload. **Remove** leaves it out. **Keep clear** puts the sound outside the encryption, including in the exported file. It also muxes ordinary AAC tracks onto the carrier. Anyone with access to those bytes can extract the audio. Compatible AAC packets are copied and other clear sound is converted to AAC. Stream may drop tracks or serve separate audio playlists. The comparator uses the local companion for sound when playing back the recovered video. Clear sound is outside the carrier authentication check.
* **Subtitles** can be removed or encrypted. One external SRT or WebVTT file can be added to embedded subtitles. Edited output uses MP4 timed text. Some styling may be lost. Bitmap subtitles can remain inside an untouched original but cannot be converted to text by this app. Use **CC** to cycle through the text tracks and turn them off. No subtitle sidecar is uploaded. Burned-in lettering remains part of the video.
* **Compact clip** re-encodes the selected interval with a 144p fallback. It uses the first audio track in mono and omits subtitles.

### Choose a carrier

**Grid (beta)** is selected when installed. It writes a standard 1080p H.264 file directly from the protected blocks. **Classic** uses the earlier x264 encoder. Both use 30 frames per second, the same authenticated records, error correction and playback format. Switching carriers changes the estimate without repeating the visual quality analysis. If you change encoders after a local result, the next upload runs a new local check before showing the confirmation.

On a short matched synthetic test, Grid reduced an Original upload from 1,280,336 to 589,818 bytes. Compact with both layers went from 1,580,042 to 810,849 bytes. A whole synthetic 700 MB prepared movie produced a 1.064 GB Grid upload. The returned local 1080p simulation was 3.022 GB. The player verified the whole movie before showing a frame. These local measurements cannot predict Cloudflare’s rendition, reliability, delivery size or cost. For your first private test, start with a short clip and check both the verified layer and the returned media size. See the [encoder and test notes](grid/README.md).

### Local files and Stream

**Preview** shows the selected movie and estimates carrier size. **Run local test** measures a full encode, transcode and recovery. The encrypted movie uses one carrier second per 96,892 bytes, rounded up. With unencrypted audio, the carrier also needs enough seconds to cover the soundtrack. The estimated size includes that audio. The original asset can have any supported dimensions, even when the transport video is 1080p.

Unlock a saved movie key and choose **Encrypt to file** after Preview to skip the carrier. The local archive uses the browser’s addressable file and Blob sizes, available memory and disk space. It is independent of Stream duration. The app uses AES-256-GCM in 4 MiB chunks. It derives a separate HKDF key per archive with a random 16-byte salt. Index zero authenticates the encrypted manifest. Subsequent counter values protect the chunks in order. The manifest binds the sizes and any clear audio digest. The player checks all records before playback. The new format starts with ODR5. Saved carrier results without separate audio still use ODR4. Both open in Settings → Movie keys with the matching key.

Local edits and tests stay offline. Uploads, status checks, signed link creation and playback of shared streams contact Cloudflare. Content edits, separate audio and CC extraction require the local app. A hosted server refuses those operations.

### What stays on disk

The desktop app keeps a private signing key and an encrypted objects folder in [your account’s playback directory](docs/admin.md#built-in-local-playback). Neither is a temporary comparison file. The app never imports your movies automatically. Run the launcher with `--no-local-services` to use independently deployed services without creating a desktop playback folder.

Previewing an incompatible file can create an unencrypted temporary video and captions. Local tests also use temporary storage for the carrier, retrieved video and recovered encrypted data. Closing a preview or discarding a test removes its handle immediately. Existing readers can finish before cleanup. The app checks for inactive tests after one hour and inactive playback copies after two hours, once per minute. Temporary filesystem locks are retried while the app is running. This does not guarantee secure erasure. A crash, forced shutdown or persistent lock can leave files behind. Use encrypted local storage for sensitive material.

## Windows and Linux archive layout

| System | File | Launch after extracting the whole archive |
|---|---|---|
| Windows x64 | VEIL-Windows-x64.zip | Double-click **Start VEIL.cmd** |
| Linux x86-64 | VEIL-Linux-x64.tar.gz | Open the extracted folder in a terminal and run `./VEIL` |

The launcher opens **http://127.0.0.1:8765/**. Use a recent Chromium browser. Keep the console open during playback and press Ctrl+C to stop the service. The archives include Python, FFmpeg, local fonts and the browser modules. No installation or account is needed for offline use. The binaries are unsigned. The Windows runtime can be tested with Wine on Linux. Use a current Debian-compatible system for the Linux build.

## Try it

1. Use **Settings → Movie keys** to create a saved key before testing if you want to reopen a movie later. Temporary keys work for a single comparison.
2. Choose a video. Keep Original or select smaller dimensions, optionally enable **Quality target** for the 5–100 slider, then select **Preview**. The app measures the planned movie on this device. It shows an estimated encrypted upload, the increase or decrease in MB and percent, a multiplier relative to the original file and the exact carrier duration. Inspect the lowest-scoring frame or play the two videos together. Moving the slider alone never uploads anything.
3. **Run local test** measures the actual carrier size and simulates a 1080p transcode. A verified result means all the encrypted records authenticated and the decrypted file matched the planned movie’s SHA-256 digest. Large carriers may take several minutes. **Show encrypted video** immediately adds and plays the actual returned carrier as a third panel. Escape hides it. The timeline scales to the movie’s duration.
4. **Save encrypted movie** appears for verified tests made with the active saved key. Keep the resulting `.odrm` file and a separate key backup. Use **Settings → Movie keys → Open encrypted movie** to play it offline.
5. For a real test, open **Settings → Cloudflare Stream**. Enter the account ID and a Stream-only token with read and edit access. Select **Verify & connect**. The app checks access to the selected account with a read-only request to `GET /accounts/{account_id}/stream/storage-usage`. This does not list videos or create a reservation. Read-only tokens can pass this check. Only an upload confirms edit access. A rejected replacement leaves your existing session intact.
6. **Upload to Stream** runs or reuses the local check, then asks you to confirm the measured upload and account. On confirmation the server creates a signed-only private asset, checks privacy before sending the carrier and again before HLS playback. Storage and delivery charges can apply. Carriers under 200 MB use the basic endpoint. Larger carriers use private resumable uploads in 16 MiB chunks. **Resume upload** asks Stream for the stored offset and continues the same reservation while this app session is open and the upload URL remains valid. **Reload Stream** rechecks the same asset. No account enumeration or asset deletion is provided.

### Save or correct a Stream token

By default all tabs share the connection in server memory until you disconnect or stop the app. On a local installation, select **Save encrypted on this device** before verifying and choose a separate passphrase of at least 12 characters. The browser encrypts the account ID and token with AES-256-GCM, using a new salt and PBKDF2-SHA256 with 600,000 iterations. Only the encrypted record is saved in browser storage. The passphrase stays in the browser. Use a strong, unique passphrase because a copied backup can be attacked offline.

After a restart, open the same local address and browser profile, enter the passphrase and choose **Unlock & verify**. **Back up** saves an encrypted `.odrmstream` file. **Import backup** lets you restore it after unlocking and verifying it. Keep this file private. Never share it with a viewer. **Disconnect** clears only the session override and restores any environment binding. **Forget saved token** removes only this browser's copy. Neither action revokes the token at Cloudflare or changes movie keys.

If Cloudflare explicitly rejects the reservation, choose **Fix connection**, verify the correction, then **Review upload** or **Retry upload**. Confirm the account and measured size again. An unchanged verified preparation stays available in the same tab. If a video ID already exists, use the original account and resume or check that asset. After a lost reservation response, check the test name in the Stream dashboard before starting a new test. No upload starts automatically after verification.

## Share a verified Stream video

After **Upload to Stream** finishes and the movie verifies, choose **Share stream** in Test results. Create the share while the result is still open. This applies to new Stream tests made with this build, including temporary keys. Unlock the same saved key to issue a watch link or a separate viewing key.

* **Watch link** → **Create watch link** → **Copy watch link**. The recipient opens the complete link in a current browser. The existing public standalone player for Stream needs no account or installation. Playback starts muted if the browser permits. Anyone holding the link can view, forward or save the movie.
* **Separate key** → choose a new viewing passphrase → **Create link & save key**. Send the signed Stream URL and the viewing `.odrmkey` file separately. Give the recipient the passphrase by another channel. In the desktop app, choose **Settings → Movie keys → Import key**, unlock the viewing key and paste the matching URL in **Open stream**. The same control also accepts complete watch links. Only use the viewing key for sharing. Keep your movie key backup private.
* **Encrypted video** → **Create signed Cloudflare URL** → **Copy Cloudflare URL**. This opens the moving encrypted blocks in Cloudflare’s player. Expand **Signed HLS URL for media players** for the corresponding .m3u8 URL. Neither link includes a movie key. Anyone with one can play or save the carrier and hear sound you kept clear. No second upload or change to the asset’s privacy is needed.

The app asks Stream for a signed HLS URL valid for one hour. A plain dashboard link, an arbitrary Stream video or a previously closed result lacks the information required to recover a movie. Expiration limits new fetches and cannot revoke saved copies. Delivery charges can apply.

The watch link carries the signed URL, geometry, authenticated block metadata, digest and one rendition key in its URL fragment. The browser excludes the fragment from the HTTP request for the page. The page clears the fragment from the address bar. Its scripts can still read the key, so trust the viewer origin and treat the entire link as sensitive. Clipboard history, chat services, extensions and link previews can retain links. The viewing file instead seals the rendition key and metadata under PBKDF2-SHA-256 with 600,000 iterations and AES-256-GCM, bound to the exact signed URL by SHA-256. Neither method exports the owner root or a Cloudflare API token.

The browser reads the encrypted HLS rendition directly from Stream, decoding one independently playable fragmented MP4 segment at a time. It needs a permitted origin, CORS-readable H.264 fragmented MP4 segments and WebCodecs. It recovers the complete verified layer before playback, using CRC-checked rows, erasure recovery and limited bit repair. It can reject a damaged rendition the desktop decoder repairs. Each AES-GCM record and the final SHA-256 must verify. The public viewer needs native browser support for the original movie format. Use **Open stream** in the desktop app for local conversion. Choose encrypted audio for sound in shared playback. A separate clear audio track may be audible on Stream but is omitted by the shared player.

Build the static player with `python3 viewer/build.py build/watch` after installing the pinned npm dependencies. Serve the output at the root of an HTTPS origin. The recipient needs only that site and access to the signed Stream resource. The hosted player has no upload or account-management endpoint.

## Keep your movie keys

Select **Generate a new key**, enter a passphrase twice and click **Generate & save key**. Each key is 32 bytes from Web Crypto’s random generator. The password encrypts the key with PBKDF2-HMAC-SHA-256 (600,000 iterations, random 16-byte salt) and AES-256-GCM (random 12-byte nonce). IndexedDB holds the sealed record in this browser profile and origin. No passphrase is saved. Unlocked roots are nonextractable HKDF keys. Each new test gets a fresh random movie salt and derives separate layer keys using HKDF-SHA-256. Temporary mode generates a fresh in-memory HKDF root for each test.

Use **Back up key** to download a password-protected `.odrmkey` file. On a different device or browser, choose **Import backup**, enter the original passphrase and unlock it. Keep the passphrase separately. There is no recovery mechanism for a lost passphrase or lost key. Unlocking a key affects new tests. Locking stops its use for new tests. Close the tab to discard already loaded movies and active test keys.

An ODR4 archive contains the recovered encrypted records for the verified layer and a separately authenticated, encrypted header. It can be played offline with the corresponding key. The archive is distinct from the outer 1080p video. The key alone cannot fetch prior Stream uploads. Live asset references are scoped to the active session, and existing uploads made with temporary keys cannot be retroactively restored. Save the archive before changing sources, closing the tab or replacing the test. Inactive server jobs expire after roughly an hour.

## What the quality choices mean

| Choice | Scope | Image and sound | Carrier |
|---|---|---|---|
| Compact clip | Selected interval | Re-encoded at 360p, 720p or 1080p, 24 fps, mono AAC if present | Two layers including a 144p fallback |
| 5–89 | Entire movie | A lower-rate full-frame H.264 encode, verified at the original resolution | One layer, high rendition required |
| 90–99 | Entire movie | Original resolution with isolated picture holds, sound copied unless confirmed silent | One layer, high rendition required |
| All frames | Entire movie | Every original picture, sound copied unless confirmed silent | One layer |
| 100 · Exact file | Entire file | All bytes, including audio and metadata | One layer |

The **VMAF score** compares displayed pictures against the chosen source. Each target applies to the mean in each successive non-overlapping window of approximately one second, including the shorter final window. A score of 98 does not mean that 98% of pixels survived, or that every frame reached 98. The weakest individual picture may score far lower. A frame held for one extra display interval can introduce visible stutter. Choose **All frames** to avoid intentional holds. The app calls out small savings compared with keeping every picture. Estimates can be off by more than this difference. The 100 setting preserves the original bytes and makes no claim about the model’s identity score.

For scoring, use a constant-frame-rate 8-bit SDR H.264 MP4 with a single video track and ordinary timestamps. The scorer checks the audio tracks and text samples after repacking. The local scorer requires WebCodecs and WebAssembly SIMD. The bundled VMAF module needs even comparison planes, 64–4096 pixels per side, and up to 4.5 megapixels. For other dimensions, the scorer normalizes both luma planes and displays the comparison resolution. The resulting score applies to that viewing size. The selected output resolution stays unchanged. Analysis uses browser memory for compressed packets and FFmpeg working space. Original skips this step. Some edits, timing patterns and packet structures are unsupported. Unsupported inputs can use **Exact file** if small enough, or a compact clip. Repacking can remove metadata. A track is removed only when the decoded samples tested are all zero and the duration checks pass. Otherwise the worker checks that the copied audio packets match. Exact file bypasses repacking and scoring.

### How planning works

For targets below 90, FFmpeg WebAssembly tries x264 veryfast at CRF rounded from 49 − 0.35 × target. The worker decodes both versions, compares every display timestamp and scores the resulting pictures. It keeps the candidate only if it is smaller than a repack and passes the requested window floor. Otherwise it tries the packet method below. The slider sets a floor, so different positions may choose the same movie and size. No global optimum or monotonic size curve is assumed.

For targets 90–99, MP4Box.js reads the sample table. The app considers ordinary AVC non-reference slices only, skips the first and last pictures and forbids consecutive holds. A WebCodecs worker decodes in presentation order. The native-resolution luma planes feed libvmaf 3.0.0 integer motion, VIF and ADM features and the VMAF 0.6.1 model. The worker compares each candidate with its preceding picture and evaluates identity for retained frames. Motion is computed from the reference. A greedy search ranks estimated loss per saved packet byte, with a 0.03-point buffer for each accepted hold. This approach explores one family of edits and does not claim a global optimum. The raw model can score even an identical sequence below 98. Such a target is marked unavailable if its weakest window misses the floor. **All frames** remains available.

The FFmpeg WebAssembly build repacks the selected AVC packets. Before enabling the preview the app checks the retained video packets, timestamps and codec configuration against the source. These tests and the score model assume the player holds the previous picture between timestamps. VMAF does not cover audio, player stalls or every aspect of motion perception. The worker returns display scores for the planned movie. Successful recovery validates that exact planned byte stream. No scoring of the scrambled outer video is involved.

### Size preview and recovery

When disconnected, **Connect Stream** opens Settings. When connected, **Upload to Stream** can prepare the selection directly. It still waits for confirmation after local verification. For example, 104,390,000 bytes at Original require 1,078 carrier seconds (17 min 58 s), with an estimated Grid upload of about 158.72 MB or about 347 MB for Classic. Only the local run provides the measured upload size. Allow temporary space for both the carrier and a transcoded copy, encrypted shards and verified output. Keep the tab and local service open throughout the job.

The browser encrypts and hashes whole files in batches. The local service spools incoming encrypted blocks to temporary files and writes verified candidates incrementally. ODC2 and ODC3 remain readable. For longer movies ODC4 (single) and ODC5 (dual) authenticate a 16-bit block count and index in the final four metadata bytes. This extends the previous 8-bit count without reusing nonces. The carrier duration, available Stream minutes, provider file size policy, browser storage, codec support and temporary disk space still matter. The local simulation cannot guarantee successful recovery after a provider transcode.

Cloudflare Stream direct uploads allow up to 36,000 seconds of carrier time per asset. Each carrier second contains 24 data shards of at most 4,038 bytes. Subtract a four-byte length and a 16-byte tag to obtain **96,892 movie bytes per second**, or 3,488,112,000 bytes per single-layer asset at that duration. With encrypted or removed sound, the exact carrier length in seconds is the ceiling of prepared bytes divided by 96,892. Original running time may differ significantly. The Grid estimate uses the padded record width, number of occupied macroblock rows, keyframe count and MP4 overhead. The Classic estimate in decimal MB uses prepared bytes multiplied by 5,439,014 / 1,634,741, an observed ratio for a binary carrier at x264 slow CRF 20. At small sizes header overhead can dominate. Compact mode shows a rough range per carrier second of 0.10–0.28 MB for Grid and 0.30–0.45 MB for Classic. Very short or low-detail clips can fall outside these ranges. The local test replaces either estimate with the measured carrier size. **Returned media** reports separate delivery bytes.

The browser encrypts with a fresh AES-256-GCM key per layer. For sharing it re-derives only the selected layer key as exportable. Each record uses a unique counter nonce and additional authenticated data covering the format, a random movie ID, layer, block count, width, file length and block index. The server adds six parity shards to 24 data shards and builds an H.264 1920 × 1080 30 fps carrier. Whole movies use 8 × 8 binary luma cells at 72 or 180. Compact clips combine 24 × 24 fallback cells with a finer 8 × 8 grid. The private Stream path checks signed-only playback before sending data and again before reading HLS. Recovery uses erasure coding and confidence-weighted correction on aligned windows. Invalid recovered bytes cannot enable decrypted playback. The encrypted panel can still show a failed rendition.

The app downloads the complete rendition before authenticating and playing. Carrier records are byte ranges that require reassembly for playback. A 1080p carrier may contain a smaller or larger movie. A low rendition can fail completely without a fallback. Real adaptive playback, large titles and continuous network performance require separate validation. The host sees timing, approximate size and occupancy. A key holder can copy the decrypted video.

## Run a separate copy

Use a machine with Python 3.12, Node/npm, FFmpeg with libx264, and ffprobe. The pinned web dependencies include the WebAssembly FFmpeg encoder and two local fonts. Installations use the normal package registries. The runtime serves these files directly.

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
npm ci --ignore-scripts --no-audit --no-fund
python3 grid/build.py
python3 server.py
```

Open **http://127.0.0.1:3000/**. Without Stream credentials the app allows local tests. Use Settings for a temporary connection. For a persistent environment binding, configure the nonsecret `CF_ACCOUNT_ID` and a Stream-only `cf_key` through the server's secure environment. Restart the process after binding them. Never put your Cloudflare API token in client code, URLs, shell arguments or shared files. The environment status reflects the presence of the bindings. Settings verifies manually entered or restored credentials before replacing a connection.

The default server binds only to loopback. Set `OWNER_ORIGIN` only behind an equivalent authenticated private HTTPS proxy. That option binds the service on all interfaces. The app relies on the gateway for access control, and it has no independent public user-management system. Do not publish the service openly. One job processes at a time. Use a single server process.

## Verification

On macOS the isolated WebKit check accepts a path to an MKV with text subtitles. Run it against a local test server without credentials.

```sh
swiftc tests/playback_webkit.swift -o build/check-webkit
build/check-webkit 8765 /path/to/movie.mkv
# Use only the bundled synthetic sample for Grid and Classic
swiftc tests/large_webkit.swift -o build/check-large
build/check-large 8765 --grid
```

Use a Chromium executable on PATH or set the CHROMIUM variable to the Chrome executable. On macOS use `export CHROMIUM="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"`. The mock test disconnects all provider operations inside the test process and uses a simulated signed-only direct upload and HLS service. It exercises both carrier formats, rejection of a changed byte and wrong key, exact-file recovery, three-player synchronization, fallback and duplicate prevention. A fresh browser context opens the static watch page with mocked media. It tests automatic playback, separate viewing key import, expiry, wrong passphrases, mismatched links and rejection of the wrong decryption key.

```bash
python3 -m pip install playwright==1.62.0
python3 grid/build.py
python3 tests/grid.py
python3 tests/roundtrip.py
python3 tests/resumable.py
python3 tests/stream_connection.py
```

For browser tests, start a second copy with no binding.

```bash
env -u cf_key -u CF_ACCOUNT_ID -u OWNER_ORIGIN PORT=3142 python3 server.py
```

In another terminal run the following commands. The Stream connection test uses a simulated provider for credentials and retries. The vault test checks movie keys in a new browser context, backup import, wrong-passphrase rejection and offline playback. The quality and extended tests exercise the planner, local preflight, byte comparisons and scaled playback. The extended test generates a synthetic high-rate movie. To test a personal fixture with documented permission, pass its local path after `tests/quality.py`. Include `--preview` after a path to skip encryption. The optional `--forest` regression uses specific expected measurements for the original 491-frame benchmark, which is excluded from this package.

```bash
export PORT=3142
python3 tests/grid_browser.py
python3 tests/native_media.py
python3 tests/media_browser.py
python3 tests/input_types.py
python3 tests/vault.py
python3 tests/quality.py
python3 tests/extended.py
python3 tests/limits.py
python3 tests/encrypted.py
python3 tests/portrait.py
python3 tests/inspect_ui.py
# Optional full 104.39 MB synthetic runs, each of which can take many minutes
python3 tests/large_stream.py
python3 tests/large_browser.py
```

The ringed-planet example and audio are original to this demo. To rebuild with GCC, OpenMP and FFmpeg, use `sh sample/render.sh` followed by `PORT=3142 python3 sample/build.py` with the unconfigured server. The sample key is never saved.

## Rebuild the optional scoring binary

The included `static/meter.wasm` is ready to use. The source adapter and build script live in `quality-src`. Use Zig 0.13.0 on PATH and an extracted [Netflix VMAF v3.0.0 release](https://github.com/Netflix/vmaf/releases/tag/v3.0.0). The source tarball used for this build has SHA-256 `7178c4833639e6b989ecae73131d02f70735fdb3fc2c7d84bc36c9c3461d93b1`. Run `python3 quality-src/build.py /path/to/vmaf-3.0.0` from the app directory. It builds in `zig-fit` and writes `static/meter.wasm`. The worker uses a single-threaded subset of libvmaf. Netflix’s BSD-2-Clause-Patent license is in `static/vmaf-license.txt`. MP4Box.js and FFmpeg WebAssembly are installed via npm with their respective licenses.

[Cloudflare direct uploads](https://developers.cloudflare.com/stream/uploading-videos/direct-creator-uploads/) · [Cloudflare resumable uploads](https://developers.cloudflare.com/stream/uploading-videos/resumable-uploads/) · [Signed playback](https://developers.cloudflare.com/stream/viewing-videos/securing-your-stream/) · [Stream pricing](https://developers.cloudflare.com/stream/pricing/) · [FFmpeg command sources](packaging/codecs/README.md)
