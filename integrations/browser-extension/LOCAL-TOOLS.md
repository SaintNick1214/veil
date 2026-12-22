# Local video tools · development preview

Build only in a development checkout. Use a separate browser profile. This preview uses the existing Firefox extension ID and local vault format. Keep it separate from a signed installation, store package or real vault.

```sh
npm ci --ignore-scripts
python integrations/browser-extension/build.py build/player --standard
python integrations/browser-extension/build.py build/preview --local-admin
```

In Chrome for Testing, open **Manage extensions**, enable developer mode and **Load unpacked** from `build/preview/chrome`. In Firefox, use **about:debugging → This Firefox → Load Temporary Add-on** and choose the preview XPI. Firefox removes a temporary add-on on browser exit. Load the same XPI in the same profile to test a restart. The default build and `--standard` omit these tools.

## Create and open a video

1. Open the VEIL toolbar button. Create or unlock the local vault. Choose **Encrypt video**.
2. Select an authorized local MP4. Use a strong, unique video password different from your vault password. Confirm it and choose **Encrypt and save key**. Keep the tab open. You can cancel until the final vault write begins.
3. After VEIL confirms the save, download the **encrypted MP4** and **access file** separately. Keep your original until you have checked playback. Closing the tab or locking the vault discards the temporary downloads. The vault keeps the key, never the video. Repeating encryption creates a different ID and key.
4. Give the intended viewer the small `.veilkey` file privately. Deliver the video password through another channel. Only the encrypted MP4 goes on a video host. The viewer unlocks their own vault, chooses **Open access file**, checks the video ID and enters the video password. Play the MP4 from the beginning on a permitted page where VEIL can read visible frames.
5. For an older VEIL reader, use the original `ODRK2` viewing key. For Watch or the CLI, **Other VEIL readers** also provides the authenticated `.odrb` object. The new password file needs this preview. It does not replace a grant or enable revocation.

**Reveal viewing key** is available only for a key created here. Select its entry in **My vault**, choose Reveal and confirm the **vault password** each time. The popup hides the value after 15 seconds, on dismissal, loss of focus, navigation or lock. VEIL never automatically copies it. Anyone with that key can read the matching video indefinitely without the video password. For revocable access, use the existing issuer and online grant flow.

## Boundaries and interoperability

- The file picker, passwords and exports stay inside the extension. A dedicated worker handles encryption and encoding. Cancellation terminates the worker and releases the selection. Save in the encrypted vault must succeed before the download buttons appear. The browser controls the download location and can retain file history.
- Use one H.264 video track with optional AAC audio in a nonfragmented MP4, up to 2 GiB and 10 hours. Larger objects need the MP4 index at the front for progressive playback. Export with Fast Start if prompted. There is no transcoding or third-party media capture. Browser memory, disk space and vault auto-lock can limit long jobs.
- The output is a silent 1080p30 Grid carrier. It transports 24 × 4,038 encrypted bytes per 26 pictures, including two repair rows. A high bitrate source needs a longer carrier. Duration-matched players may reject it. Standard controls are recommended. Re-encoding, frame drops, blocked canvas access or a host that cannot seek can prevent recovery. Use a range-capable host and keep the original file.
- A fresh 16-byte public ID and independent 32-byte key come from Web Crypto for each video. The ODRB v2 manifest and original-byte records follow [the existing format](../../docs/FORMAT.md). The Grid writer uses the native CABAC tables and the receiver’s field and CRC code. The single-track AVC muxer includes no source filename or audio.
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

Install the project's Python dependencies, Selenium, Node 24, ffmpeg/ffprobe and the respective WebDriver on PATH. Set `VEIL_CHROME` and `VEIL_FF` to the browser binaries. Tests use temporary profiles and generated media. Pass an unchanged build of the base revision as `--reader` for the strongest backwards compatibility check.

```sh
python grid/build.py
python tests/local_export.py
python tests/local_browser.py firefox --packages build/preview --reader build/player
python tests/local_browser.py chrome --packages build/preview --reader build/player
python tests/standard_packages.py
```
