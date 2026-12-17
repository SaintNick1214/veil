[VEIL](README.md)  /  **Start here**  /  6.1.0

## Choose the smallest result you are happy to watch

Start with **Original** and record its estimate. Change one setting at a time, then press **Preview**. Compare the weakest frame, motion, captions and sound. A lower target can produce the same output as the previous one.

![Orbit quality preview with a 95 target, lowest one-second score 95.03, lowest frame 91.64 and estimated Grid size 4.95 MB](images/quality.png)

The slider controls a VMAF picture score. A target of **95** sets a floor for the average score in each successive window of about one second. It says nothing about the percentage of pixels retained. In this example the lowest window was 95.03, yet a single frame scored 91.64. Holding frames can introduce visible stutter. Use **View weakest frame** and watch the motion too.

| Selection | Effect |
| --- | --- |
| Original, reduction off, encrypted tracks and no added caption | Exact source bytes, including metadata. Use for HDR and unusual formats. |
| Smaller resolution | Lanczos resampling and 8-bit 4:2:0 H.264 encoding. Choices descend from the source dimensions, even above 4K. |
| Quality target 5–89 | Tries a new H.264 encode, checks it and may fall back to packet selection. |
| Quality target 90–99 | Tries holding some pictures for an extra interval while keeping the remaining packets. Some targets are unreachable. |
| Quality target 100 | Skips further reduction after the selected edits. It cannot undo a resize or removed tracks. |
| All frames | Keeps every picture during repacking. Metadata or verified silent tracks can change. |
| Compact clip | Re-encodes an interval at 24 fps with a 144p fallback, first audio in mono and no subtitles. |

### Track controls

**Encrypt** protects the source audio tracks. **Remove** excludes them. **Keep clear** leaves audible sound outside movie encryption, including in the carrier and exported archive. The shared player omits that clear companion audio. Choose encrypted audio for a private shared movie.

Subtitles can be encrypted or removed. Add one external SRT or WebVTT file to embedded tracks. Edited output uses MP4 timed text, so styling can change. Bitmap tracks can stay in an untouched original. Burned-in text is part of the picture. **CC** cycles text tracks and off.

### Read the size numbers

- **Prepared movie** is what the app encrypts. **Estimated upload** includes transport overhead. The percentage and multiplier compare the estimate with the file you selected.
- **Measured upload** is the carrier after a local test. **Returned media** counts the bytes delivered by the transcode. Video providers can charge by carrier duration as well as delivered bytes.
- With one whole-movie layer and encrypted or removed sound, estimated carrier seconds equal `ceil(prepared bytes / 96892) × (24 + repair frames) / 30`. Use the measured duration to allow for transport padding. Clear audio can require more time. A 1080p carrier can contain a higher- or lower-resolution original.
- Grid and Classic use the same recovery format. Grid writes H.264 directly and usually costs fewer upload bytes. Classic uses x264. Recheck the chosen carrier after switching.

For example, this 3.63 MB Orbit source at 95 produced a 3.23 MB plan and **4.95 MB estimated** upload. With unchanged Original, the [measured local upload](First-movie.md) was **5.54 MB**. A [byte store](S3.md) avoids carrier expansion entirely.

The scorer works best on constant-frame-rate SDR 8-bit AVC MP4 with WebCodecs and WebAssembly SIMD. When it normalizes the comparison dimensions, judge the score at the displayed analysis size. [Planning details](../../README-DESKTOP.md#how-planning-works) · [Grid measurements](../../grid/README.md)

### Plan for a 700 MB movie

Use decimal units here. Assume exactly **700,000,000 prepared bytes**, encrypted sound, one whole-movie layer, no alternate playback track and no extra captions.

| Choice | Size | How to interpret it |
| --- | ---: | --- |
| ODRB at 128 KiB per record | **700,086,008 bytes** | Measured and restored exactly with a padded test MP4. The object contains 5,341 data records, 16 bytes per tag and a 552-byte header. |
| Grid carrier | **About 1.064 GB** | Measured on a 700 MB synthetic example in the [release notes on Grid](../../README-DESKTOP.md#choose-a-carrier). |
| Delivered Grid media | **About 3.022 GB** | Local 1080p transcode of that example. Actual providers can differ. |

The historical test used six repair frames per group and ran for **7,225 carrier seconds**, or **2 h 00 min 25 s**. At the current two-frame default, the same group count would last about 1 h 44 min 22 s. Changing Grid to Classic changes upload bytes while keeping the same single-layer duration. Reducing the prepared movie changes both. For a billing estimate, check the measured carrier duration before confirming a provider upload.

For comparison, a separate [RustFS experiment](../object-qualification.md#local-s3-compatible-storage) encrypted a 698,565,484-byte synthetic 1080p title with a 96-byte caption track. The object measured 698,651,428 bytes. Its first picture needed about 1.7 MB of local traffic. These tests used different files. See [the matched short-clip comparison](Compatibility.md#how-much-did-delivery-cost-in-bytes) for a single input across providers.

---

[← Admin Center](Admin.md)  ·  [All guides](README.md)  ·  [Command line →](CLI.md)
