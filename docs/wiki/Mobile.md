[VEIL](README.md)  /  **Playback**  /  6.1.0

## Watch on a phone or tablet

Use the full link in a current browser. Open it in Safari directly if an embedded browser lacks playback features. You need a trusted HTTPS player and a media address the device can reach. The computer’s built-in loopback services are local to that computer.

### For the sender

- Prefer [ODRB with a front-indexed H.264/AAC MP4](Encode-and-restore.md) for fast seeking. The default record size is 128 KiB. Include an optional playback copy if the phone cannot decode the original.
- Build [Watch with the correct storage origin](HTTPS.md). Supply an encrypted UTF-8 WebVTT track for captions. Use a separate viewing key or explicitly choose an included-key link.
- Allow enough time for viewing and seeking before the grant expires. Switch to a fresh link if the connection expires during a seek.

### For the recipient

Open the link and select a key file if prompted. Press play, unmute and try a seek. A failed decryption can mean the wrong key, expired grant, blocked CORS or a response that lost the requested range. A valid restore with no playable picture can mean the device lacks the correct codec. See [Troubleshooting](Troubleshooting.md).

### A short clip works but a longer movie fails

For ODRB playback, Watch normally uses a service worker and authenticates records as the player asks for them. If worker registration fails, Watch can verify the **entire selected playback track** in memory up to 32 MiB. This fallback can hide a deployment problem during a short test.

Open the player directly over trusted HTTPS, check that `/playback-worker.js` is served at the root as JavaScript with no redirect, and use a dedicated origin with no conflicting service worker. Then repeat with a playable track larger than 32 MiB. The [range measurements](../safari-ranges.md) explain the 128 KiB default and the small in-memory cache.

A local Chromium boundary test used the same synthetic MP4 with a padding box. With service workers blocked, the 33,554,432-byte track played and the 33,554,433-byte track stopped at the service-worker requirement. With the worker active, both played. These are track sizes before encryption.

### Safari and Matroska

The **desktop comparison app** has a local FFmpeg helper. For large MKVs on browsers with native HLS, it can prepare short playback sections on demand. That preview uses a picture up to 1080p and stereo audio from the first track. The source and its bytes remain available to Original mode. Smaller or incompatible files can use temporary MP4 copies. This conversion service is absent from the static recipient player.

This path applies to compatible Matroska sources over 128 MiB. The helper prepares six-second segments and keeps up to eight of them in memory. Text cues load on demand. [Desktop preview details](../../README-DESKTOP.md#safari-playback).

### What has been measured

In [two iOS simulator runs](../mobile-checks.md), an encrypted 180-second sample at a 12 Mbit/s cap started after reading roughly 263–657 kB, depending on key flow and runtime. Seeks skipped most of the intervening ciphertext. Test cases also covered wrong keys, absent CORS and later record loss. These figures describe the measured simulator runs.

**[Physical device · one Wi-Fi check](../mobile-checks.md#physical-iphone-field-check)** · A private HTTPS harness used the 5.3.0 Watch scripts with a 65-second encrypted 720p test pattern and timed audio cues. In Safari, the included-key flow displayed a picture after about 2.17 seconds, used the range worker and showed the first caption. A second manual check confirmed a jump to 0:54 and alignment of the tone with the colored cue. Playback stayed paused during an app switch. The initial sample counted 108 partial reads and 13.90 MB by the time of reporting. That total includes playback after startup.

The test used same-origin synthetic storage behind a private preview and a development iOS build. Separate-key selection, cellular delivery, post-switch resumption, low memory, live R2, Stream and Mux playback still need their own device checks. A phone result does not establish behavior on other models or OS builds.

To check a new client, compare both key flows with the same short sample over the intended network. Listen for audio alignment, watch the first caption, seek to the end, then background and resume. Record browser and OS versions and timings without sharing grants. Physical devices, memory pressure and cellular links can behave differently. A Grid movie has a separate whole-movie verification step before the first picture.

---

[← Self-host Watch](HTTPS.md)  ·  [All guides](README.md)
