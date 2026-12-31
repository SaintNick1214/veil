# Panel Grid for VEIL 0.6.0

Panel Grid is an optional way to send a VEIL video as a **single silent
1920×1080 AV1 MP4** through a file host that preserves it. Use the same
private access file as the original export. A viewer with an offline key
needs no second host or running issuer. The visible carrier discloses its
duration, approximate data volume, public movie ID and the fact that it is
a VEIL video. Keep the source, the access file and its password private.

## Start with the eight-second Orbit clip

1. Install the unsigned extension in a disposable desktop profile. Extract
   the Chrome review ZIP and use **Extensions → Developer mode → Load
   unpacked**. For Firefox 142+, use **about:debugging → This Firefox →
   Load Temporary Add-on** with the review XPI. The temporary add-on must
   be loaded again after restart. Neither developer package auto-updates.
2. Save the [synthetic Orbit example](https://github.com/SaintNick1214/veil/raw/v6.2.0/static/orbit.mp4)
   or use the existing `static/orbit.mp4` in the repository. Its original
   picture is 1280×720 with AAC audio. Only the carrier is 1080p.
3. Create or unlock a vault from the VEIL toolbar. Choose **Encrypt video**
   and select Orbit. Check **Save only the encrypted object and access
   file for Watch or Panel Grid**. Confirm the separate video password.
   Download both files before closing the tab.
4. Put a copy of the encrypted object in the folder with `panel_grid.py`
   and name the copy `movie.odrb`. Keep the `.veilkey` elsewhere. The
   packaging command never needs a password, key, URL or plaintext MP4.
5. Follow the commands below. For another video use the exact
   `--duration-ms` value shown by the extension. An incorrect duration can
   prevent in-place playback. Keep the original until you have verified
   both files and watched through the ending.

## Run the optional packager

Use a trusted local Python 3.12 environment, NumPy 2.3.5, libaom's
`aomenc` and FFmpeg with the `setts` bitstream filter. The commands
are separate installations with their own licenses. The tested macOS
tools were aomenc 3.15.1 and FFmpeg 9.0.2. The script uses no network
service. Use a new output filename on a local volume with hard links
and space for three copies of the encrypted carrier.

From the extracted source package, verify the published archive checksum
first and then check the contents. An installation of NumPy can contact
your configured package index. Skip that step if it is already installed
in your chosen environment.

```sh
shasum -a 256 -c INPUTS-SHA256SUMS.txt
python3.12 -m venv .venv
.venv/bin/python -m pip install numpy==2.3.5
.venv/bin/python panel_grid.py movie.odrb panel.mp4 --duration-ms 8000
ffprobe -v error -show_entries stream=codec_name,width,height,duration panel.mp4
```

Expect one AV1 video track and no audio track. The source soundtrack stays
inside the authenticated records. Use Control-C to cancel. The command
does not replace an existing destination. If it reports excess data,
use standard Grid, Watch or a lower bitrate H.264/AAC Fast Start source.
The extension still provides both standard Grid MP4 speeds when the
object-only setting is clear.

## Play it privately on this computer

Create an **empty** folder named `public` and put only `panel.mp4` in it.
Never serve the folder containing your source movie, .odrb, password or
access file. Run this from the directory containing the new folder.

```sh
python3 -m http.server 8000 --bind 127.0.0.1 --directory public
```

Open [the local carrier](http://127.0.0.1:8000/panel.mp4) in the test
browser. Allow VEIL on that origin. A new recipient should first use
**Open access file** and enter the video password in the extension.
Start the video at the beginning and keep it visible. Click **Play video**
in the restored player if the browser blocks automatic sound. Expect the
original moving picture and audio. Check the verified file digests in
the toolbar. Use Control-C in the terminal to stop serving.

## Compatibility and limits

- Use desktop Chrome or Firefox with AV1 decoding, Media Source Extensions
  and H.264/AAC support. A single visible, unprotected video on a permitted
  page must be readable through the ordinary canvas API. Browser site
  permissions, vault checks, issuer policy and full-file verification
  remain in effect. No secret travels in a format marker.
- Keep the original AV1 samples, resolution, frame rate and timing.
  Transcoding or scaling can destroy data even at a nominal 1080p.
  YouTube Auto, fixed YouTube quality, resized copies and adaptive
  streaming ladders are outside the supported Panel Grid delivery path.
  A surviving format marker can suggest the original file, but a damaged
  upload may have no readable marker at all.
- Start at normal speed. A host with its own controls must keep the original
  video in place and match the original duration. Leave the tab open to
  hear the short buffered ending after the carrier finishes. Let the
  reader finish verifying before seeking beyond its received prefix.
  Faster playback, missed frames, long interruptions and a throttled
  background tab can break recovery. Restart from zero on failure.
- The command keeps the movie clock. It schedules at most 65,536 panel
  updates, each carrying eight Grid rows. Four groups of 24 data rows
  and two repair rows per group occupy 13 panels. The reader can recover
  one entire missing panel per such bundle. Each payload row must pass
  its address and CRC checks, and the original ODRB manifest and records
  must pass authenticated decryption. A CRC alone grants no access.
- The optional transport requires the new reader. Earlier readers can
  use the ordinary Grid MP4 or the matching .odrb and its original key
  where supported. Offline access cannot be revoked. Use a revocable
  grant for a different access policy. Share only media you may lawfully
  distribute, and follow the host's terms.
