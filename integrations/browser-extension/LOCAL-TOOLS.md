# Local video tools · VEIL 0.6.0

[Download the 0.6.0 developer preview](https://github.com/SaintNick1214/veil/releases/tag/browser-extension-v0.6.0) and [install the matching package](README.md#install-in-a-dedicated-test-profile), or build from source below. The [0.5.7 release](https://github.com/SaintNick1214/veil/releases/tag/browser-extension-v0.5.7) uses the same encrypted format. For testing, use a dedicated profile. Firefox uses the existing extension ID and local vault format.

```sh
npm ci --ignore-scripts
python viewer/build.py build/watch
python integrations/browser-extension/build.py build/standard --standard --reviewer-source
```

In Chrome for Testing, open **Manage extensions**, enable developer mode and **Load unpacked** from `build/standard/chrome`. In Firefox, use **about:debugging → This Firefox → Load Temporary Add-on** and choose the 0.6.0 XPI. Firefox removes a temporary add-on on browser exit. Load the same XPI in the same profile to test a restart. The default and `--standard` builds include these tools. Review the [privacy policy](PRIVACY.md) before handling private access.

## Create and open a video

1. Open the VEIL toolbar button. Create or unlock the local vault. Choose **Encrypt video**.
2. Select an authorized local MP4. Check for **H.264 video + AAC audio** or **No audio track** below the filename. Use a strong, unique video password different from your vault password. Confirm it and choose **Encrypt and save key**. Keep the tab open. You can cancel until the final vault write begins.
3. For an MP4 with sound, look for **Video and audio encrypted**. Download the **20 fps MP4** or **8 fps MP4** and the **access file** separately. Save both MP4s if you’re unsure which your player can handle. They use the same access file. Keep your original until you have checked playback. Closing the tab or locking the vault discards the temporary downloads. The vault keeps the key, never the video. Repeating encryption creates a different ID and key.
4. Give the intended viewer the small `.veilkey` file privately. Deliver the video password through another channel. Only the encrypted MP4 goes on a video host. The viewer unlocks their own vault, chooses **Open access file**, checks the video ID and enters the video password. Play the MP4 from the beginning on a permitted page where VEIL can read visible frames. If the restored picture is paused, select **Play video** and check the volume.
5. For an older VEIL reader, use the original `ODRK2` viewing key. For Watch or the CLI, **Other VEIL readers** also provides the authenticated `.odrb` object. Opening the password file requires extension 0.5.7 or later. It does not replace a grant or enable revocation.

**Reveal viewing key** is available only for a key created here. Select its entry in **My vault**, choose Reveal and confirm the **vault password** each time. The popup hides the value after 15 seconds, on dismissal, loss of focus, navigation or lock. VEIL never automatically copies it. Anyone with that key can read the matching video indefinitely without the video password. For revocable access, use the existing issuer and online grant flow.

### Save time when you only need an object

For Watch or a host that preserves an unchanged 1080p AV1 file, select **Save only the encrypted object and access file**. Download the .odrb and .veilkey separately. The extension shows the exact duration argument for the optional [Panel Grid script and eight-second Orbit walkthrough](../../docs/Panel-Grid.md). It warns if the movie cannot fit at its current bitrate. The script requires separate local tools. The extension makes no native connection to it. Leave the option clear if you want the two standard Grid MP4s.

For the fixed 1080p60 YouTube preview, follow the [Transcode Grid instructions](../../docs/Transcode-Grid.md) and use `hd60`.
The extension checks the data budget and suggests a profile for compatible
objects. It does not upload the carrier or contact a video service.

### Where the sound goes

VEIL encrypts the original file byte for byte, including its AAC track. An ordinary player shows a grid without sound because the public MP4 has no exposed soundtrack. Both the 20 fps and 8 fps copies restore the original picture and sound for an authorized viewer. A source without an audio track stays that way.

Both copies use the Admin single-layer default of **2 repair frames per 24 data frames**. Playback speed changes the time available to read a frame. It does not change how many frames can be repaired. Admin offers a separate, optional second layer with ten repair frames.

### When the first record verifies before playback

The first successful check authorizes that record. Keep the visible
carrier playing from the beginning. VEIL still needs the MP4 index and
enough authenticated samples from each track to start. On the progressive
path, ordinary single-layer Grid normally waits for three seconds of
restored media. Panel Grid normally waits for 0.9 seconds. Very short
movies use a smaller threshold. Full-file verification runs in parallel.
A large buffer on the host counts public carrier seconds, which can
represent much less private video. If a site has its own playback
controls, VEIL needs the site's video and the original movie to have
matching durations. For a longer Grid carrier, use a normal HTML
page with a visible `<video controls>` element on an authorized
origin that preserves the file. If the restored player asks for a
click, select **Play video**.

## Boundaries and interoperability

- The file picker, passwords and exports stay inside the extension. A dedicated worker handles encryption and encoding. Cancellation terminates the worker and releases the selection. Save in the encrypted vault must succeed before the download buttons appear. The browser controls the download location and can retain file history.
- Use one H.264 video track with optional AAC audio in a nonfragmented MP4, up to 2 GiB and 10 hours. Larger objects need the MP4 index at the front for progressive playback. Export with Fast Start if prompted. There is no transcoding or third-party media capture. Browser memory, disk space and vault auto-lock can limit long jobs.
- The primary download is a 1080p20 Grid MP4 with the entire original encrypted in its frames. The MP4 sample clock allows 50 ms per optical row. It transports 24 × 4,038 encrypted bytes per 26 pictures, including two repair rows. A high bitrate source needs a longer carrier. Duration-matched players may reject it. Standard controls are recommended. Re-encoding, frame drops, blocked canvas access or a host that cannot seek can prevent recovery. Use a range-capable host and keep the original file.
- If a slower device misses frames, try **For slower devices → Download 8 fps MP4** before closing the tab. This copy gives each row 125 ms. It reuses the encrypted pictures, ID, key and access file. A longer carrier can cause buffering. The recovered movie bytes are identical.
- A fresh 16-byte public ID and independent 32-byte key come from Web Crypto for each video. The ODRB v2 manifest and original-byte records follow [the existing format](../../docs/FORMAT.md). The Grid writer uses the native CABAC tables and the receiver’s field and CRC code. The public AVC track exposes neither the source filename nor any playable audio.
- The separate 100-byte password file uses the following fixed layout. The first 52 bytes are authenticated as associated data. The password is the exact UTF-8 input, with no normalization, from 12 non-padding characters through 512 UTF-16 code units. Web Crypto PBKDF2-HMAC-SHA-256 with 600,000 iterations derives an AES-256-GCM wrapping key. A recipient with this file can try passwords offline. Use a high-entropy passphrase.

| Byte offsets | Contents |
| --- | --- |
| 0–7 | ASCII `VEILKEY1` |
| 8–23 | Public video ID |
| 24–39 | Random salt |
| 40–51 | Random GCM nonce |
| 52–99 | Encrypted 32-byte content key and 16-byte authentication tag |

The existing authenticated local vault stores the complete canonical key and its creation marker inside ciphertext. The worker receives no vault password. Reveal re-derives a key from a new password entry and authenticates the current stored ciphertext. The popup rechecks the same open session and selected key before display. Page scripts and in-page playback receive no original key.

## Repeat the checks

Install the project's Python dependencies, Selenium, Node 24, ffmpeg/ffprobe and the respective WebDriver on PATH. Set `VEIL_CHROME` and `VEIL_FF` to the browser binaries. Tests use temporary profiles and generated media. For a compatibility check with the prior reader, use a second checkout of commit `2cf8018dd8cd8185883370273c8774f6df6f437217bc40f64d2c29afe71b2bab`. Run `npm ci --ignore-scripts` there and build its standard packages and Watch to the absolute paths of `build/player` and `build/watch` in this checkout. Omit `--reader build/player` below to test the current version alone. The Watch test enters only a synthetic key in a loopback copy of the standalone player and checks both a wrong key and the correct key.

```sh
python grid/build.py
python tests/local_export.py
python tests/local_browser.py firefox --packages build/standard --reader build/player --watch build/watch
python tests/local_browser.py chrome --packages build/standard --reader build/player --watch build/watch
python tests/standard_packages.py
```

The short fixture plays three notes in order (440, 880 and 660 Hz). The tests compare decoded PCM and the complete source after recovery, then compare the coded pictures at both speeds with Admin. Add `--check-pcm` to either browser command to verify each decoded note in the private player before silent output. This works headlessly and does not use a microphone. Use `--silent --slow` separately to test an input without audio and the 8 fps download. CI adds `--check-output` with a dedicated Linux PulseAudio null sink called `veil_test`. The test reads only that virtual sink’s monitor and checks the three notes after browser playback.

### Check the optional Panel Grid path

Use the [Orbit guide](../../docs/Panel-Grid.md) to check the separate
packager prerequisites. From the repository root, run the following
with an existing standard build. The browser test uses a disposable
creator and a separate recipient. It checks the new option, damage to
the access file, a rejected 720p resize, a refused overlong site clock, decoded audio, advancing
picture, the ending and both SHA-256 digests.

```sh
python tests/panel_checks.py
python tests/panel_browser.py chrome --packages build/standard
python tests/panel_browser.py firefox --packages build/standard
```

To test an archived candidate, extract its Chrome ZIP into the
`chrome` subdirectory of an empty folder. Put its XPI next to the
subdirectory. Use that folder for `--packages` and pass the path to
the extracted companion script with `--command`. Add
`--previous-packages` with a second such folder containing the
verified 0.5.7 files to check an upgrade of the generated key.

### Check the optional Transcode Grid path

Use the same prerequisites and the matching
[Transcode Grid packager](../../docs/Transcode-Grid.md). From the
repository root, run the following with the standard build.

```sh
python tests/transcode_checks.py
python tests/transcode_browser.py chrome --packages build/standard
python tests/transcode_browser.py firefox --packages build/standard
```

The browser test creates an eight-second 1080p chart with a tone,
uses the toolbar's encrypted object export and imports the protected
access file in a second profile. It checks that a damaged first record
prevents presentation, a damaged last record stops the session without
a verification result and an intact carrier restores picture, sound and
both digests. Use `--command` with the extracted `transcode_grid.py` to
test an archived writer. These checks use a local HTML page. Test a
processed copy on the actual service separately before sharing it.

## Add access from a page

On a permitted, top-level HTTP or HTTPS page, click an actual `veil://grant/v2#…` link. The legacy v1 form must be opened on the intended HTTPS playback site. For an offline key, select exactly one complete `ODRK2` value in ordinary page text, right-click and choose **Add to VEIL**. The `contextMenus` permission enables this command. Browser-provided selection text is used only for that command. The extension does not search page text, read fields or poll the clipboard for credentials.

VEIL opens a private review tab, without the secret in its URL. If the vault is locked, unlock it in the browser toolbar. Check the video ID or verify the issuer and every site. **Save key to vault** saves an offline key. **Trust and save** explicitly enrolls the browser with the listed issuer using the existing grant protocol. Check a separate box to replace conflicting access. Closing the source, cancelling, relocking or waiting two minutes discards a pending review. Keep the source open during enrollment. If an approved enrollment is interrupted after reaching the issuer, ask the owner to check the device and issue a fresh invitation if needed.

An exact saved key is left intact. VEIL stores a domain-separated SHA-256 receipt of the issuer and random invitation token alongside each new device in the extension’s existing private IndexedDB. Reopening the same invitation, including after restart, does not enroll twice. Devices enrolled before 0.5.7 have no receipt. A consumed invite can be refused by the issuer. A receipt never authorizes playback. The issuer remains responsible for expiry and revocation.

The original **Add access** paste workflow still accepts the existing formats. A website already containing an invitation or key can read it. Keep real invitations private. Never put credentials in a query string, page analytics, public examples or test output. Restricted browser pages, frames, text without a real link, address-bar custom schemes and external application launches are outside this click handler. The extension registers no system protocol and installs no helper.

### Optional first-party HTTPS invitation

For an invitation that needs to open the browser from another app, the build also writes a standalone `veil-import.html` next to the packages. Hosting is optional. Nothing is deployed by the build. Serve it at the root of your **trusted HTTPS site**, without redirects, injected scripts, analytics or an untrusted service worker. Add the response headers `Cache-Control: no-store`, `Referrer-Policy: no-referrer` and `Content-Security-Policy: frame-ancestors 'none'`. Preserve the built file byte for byte so its inline CSP hashes remain valid.

Construct the private link locally as `trustedOrigin + '/veil-import.html#veil=' + encodeURIComponent(existingV2Invite)`. Use the canonical v2 grant already issued by Admin. This handoff deliberately excludes raw keys, signed Watch links and legacy grants tied to a particular playback page. No new grant scheme is defined. The page receives a normal request without the fragment. Its first script clears the URL even if the extension is absent. With the extension present, the isolated listener retains the fragment briefly for a real click on **Review in VEIL**. The browser and the app that handled the link can still retain a copy. Use a trusted device and private delivery channel.

### Import checks

Use a disposable browser profile with NSS `certutil`. The test uses generated HTTPS certificates and grants with VEIL's actual enrollment policy. With `--playback` it creates a new video in a disposable owner profile and provisions a test issuer with that synthetic key. A separate recipient confirms the grant. The test checks that an unapproved page cannot obtain access, the approved player matches both hashes and a new session is refused after revocation. For Chrome, run on a disposable Linux Xvfb display with `xdotool`, the English Chrome for Testing menu and no other extensions. The test activates the native menu item immediately above Inspect. Run the optional direct-navigation probe only on an isolated system with no native scheme handler.

```sh
python tests/local_import.py firefox --packages build/standard --expiry --playback
VEIL_DISPOSABLE_XVFB=1 xvfb-run -a python tests/local_import.py chrome --packages build/standard --expiry --playback
python tests/local_browser.py firefox --packages build/standard --reader build/player --progressive
python tests/local_browser.py chrome --packages build/standard --reader build/player --progressive
python tests/local_browser.py firefox --packages build/standard --reader build/player --progressive --slow
python tests/local_browser.py chrome --packages build/standard --reader build/player --progressive --slow
```

The browser tests compare the encrypted and original hashes shown in the private toolbar. Use `--slow` to play the optional 8 fps export at its normal rate. The diagnostic flag `--carrier-rate .25` changes only the synthetic host’s playback rate. In CPU-only Chrome emulation, reducing the host speed did not reliably recover the larger 20 fps file in the previous reader. The 8 fps export played at normal speed. Report host speed and export rate separately.

For a hardware check in a fresh headless Chrome for Testing session on macOS, use `--progressive --hardware-chrome` without `--slow`. The test requires hardware video decoding and GPU compositing, the platform decoder on the 1080p carrier and zero dropped frames at normal speed. See the [versioned results](TEST-MATRIX.md).
