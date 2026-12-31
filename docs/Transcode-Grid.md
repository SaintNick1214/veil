# Transcode Grid for VEIL 0.6.0

**Release hold.** The public video service must preserve enough information
for the private player to authenticate the movie. These profiles are under
test. A successful local run does not establish support on YouTube. Keep
the original, the encrypted object and private access until you have watched
a processed copy through the ending and checked both file digests.

## Choose a delivery method

Use [Panel Grid](Panel-Grid.md) on a file host that preserves the original
1080p AV1 file. Continue to use standard Grid or Watch for readers predating
0.6.0. Transcode Grid is a separate optical transport for hosts that change
video pixels. It consumes the same ODRB v2 object. A saved offline key needs
no second host, grant service, helper or private playlist.

The carrier is silent and contains a rapidly changing block of visible
data. **Avoid watching the pattern if sensitive to flicker.** A public
upload discloses the approximate encrypted size, runtime, public video ID
and the fact that VEIL was used. Unlisted links can be forwarded. Protect
the source and distribute access privately.

## Make a test file

1. Install the matching developer package and open **Encrypt video**. See
   the [Orbit walkthrough](Panel-Grid.md) for installation and first use.
   Choose a short, owned, Fast Start MP4 with H.264 video and optional AAC
   audio. A front-loaded index and a reasonably steady data rate matter
   for progressive playback. This writer does not change the source bitrate.
2. Select **Save only the encrypted object and access file**. Choose a
   separate video password and save both downloads. Keep the `.veilkey`
   away from the public video. The vault password stays on your device.
3. Install the local tools described in [the setup guide](Panel-Grid.md#run-the-optional-packager).
   Use the matching companion source archive, with `fec.py`, `panel_grid.py`
   and `transcode_grid.py` together. Check its SHA-256 manifest first.
4. Put only the encrypted object alongside the scripts as `movie.odrb`.
   Substitute the profile and exact duration from the extension. The example
   below is for a 54.059 second movie that fits the HD 60 fps profile.

```sh
python3 transcode_grid.py movie.odrb carrier.mp4 --profile hd60 --duration-ms 54059
```

The writer refuses an existing output, a file without an ODRB v2 header,
an object of two Grid groups or less and a payload that exceeds the selected
schedule. The extension still offers the original 20 and 8 fps standard
Grid exports. To use a lower bitrate, prepare a **separate** movie and
encrypt that copy. Its own exact bytes are the authenticated original for
that export. VEIL never silently recompresses the private movie.

## Test through the ordinary player

Use only a video you have the right to upload. Share only the silent
`carrier.mp4`. Give the recipient the protected access file and password
privately through separate channels. A movie ID alone does not grant access.
Never put a key, passphrase or link containing either into a title,
description, comment or URL.

After processing, add access in the matching extension, unlock the vault,
allow access to the player site and start the visible video from zero at
normal speed. Choose the intended quality before restarting. If the browser
blocks autoplay, press **Play** in the private frame. Wait for moving picture
and sound, watch to the end and compare both file digests in VEIL. Seeking
works inside the verified prefix. A jump over missing frames can require
restarting from zero. A slower network, a missing video frame or a change
of quality can interrupt recovery. A restricted canvas, an ad, protected
video, hidden player, changed route or lost permission stops the reader.

| Profile | Public MP4 | Optical patch | Timing |
| --- | --- | --- | --- |
| `hd` | 1920 × 1080 at 30 fps | 512 × 162 | Three frames per update and a three-second tail |
| `hd60` | 1920 × 1080 at 60 fps | 512 × 162 | Two or three frames per update, longer first exposure and three-second tail |
| `wide` | 1920 × 1080 at 30 fps | 1024 × 324 | Larger symbols and a five-second tail |
| `uhd` | 3840 × 2160 at 30 fps | 1024 × 324 | Interleaved stripes and a three-second tail |

With enough space for three displays per update, `hd60` can spread
rows from four groups across the same image. After nine opening updates, each new
image carries at most one row per group. This lets the two standard
repair rows cover two missing updates in that group. Any losses in the
opening also use the same repair budget. Denser files keep the earlier
two-lane order to meet their running time. The receiver accepts both.

The dimensions above describe the public carrier. The private picture
retains the dimensions of the encrypted input. The decoder can also test
a 1440p rendition of `uhd` or a 720p rendition of `wide`. No lower
rendition is guaranteed. An unsupported quality may leave only the public
pattern visible. Try the original quality from the beginning. The
extension can sometimes recognize a damaged public marker and warn you.
That warning cannot unlock a movie or verify a record.

## Format and verification

The 16-byte VLS2 header contains the profile, pitch, frame address and a
CRC. Compact and wide HD use four rows per update, version 1, pitch 1 and
2 respectively. UHD uses version 209 at pitch 2. Each block carries four
ordinary 4050-byte Grid packets. A fixed systematic 5:4 parity code places
two bits in each of 81,000 Gray-coded luminance samples. UHD distributes
the cells over 13 or 26 neighboring updates to spread picture losses.
The receiver checks the original packet CRC after optical repair and
retains the standard two repair rows per 24 data rows.

Public checksums are error detectors. Only a matching enrollment and
authenticated records permit private playback. The extension retains the
same vault, per-video key, grant policy and complete-file verification.
Its isolated reader samples the displayed video through the browser's
ordinary canvas API. It makes no alternate media requests. A profile's
fixed timing allowance is limited to a matching progressive Grid slot.
Normal Panel Grid and library timing checks stay in force.
