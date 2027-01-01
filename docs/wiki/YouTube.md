[VEIL](README.md) / [Browser extension](Browser-extension.md) / **YouTube**

## Watch a VEIL video on YouTube

Earlier VEIL versions played specific authorized Grid uploads in YouTube's player. Recovery depends on the rendition the player actually serves. See [versioned playback results](https://github.com/SaintNick1214/veil/blob/browser-extension-v0.5.7/integrations/browser-extension/TEST-MATRIX.md#what-has-been-checked). Test the delivered rendition before relying on it. The watch URL stays the same and the silent block pattern may appear briefly.

The optional [Panel Grid](../Panel-Grid.md) reader requires intact AV1 samples. YouTube re-encodes uploads. A 1080p label, a visible marker or playback of an older Grid video does not establish that Panel Grid works on YouTube. Use a host that preserves the file for this format.

### YouTube playback in 0.6.0

The [Transcode Grid](../Transcode-Grid.md) companion’s `hd60` profile
makes a silent carrier for a 1080p60 upload. The packaged
Chrome and Firefox extensions each restored two short uploads through
the end at **1080p60**. One contained a 54-second owner-authorized
promo and the other a 54-second test chart. Both used Fast Start
H.264 video with AAC sound, a saved offline key and normal speed.

1. Unlock VEIL and save the matching access using the steps below.
   Keep the video visible. The public pattern can flicker rapidly.
2. On the watch page, pause and open **Settings → Quality**. Select
   **1080p60**, return to the beginning and press **Play**. If this
   option is missing, wait for HD processing or ask the owner for
   another compatible copy.
3. Wait for the restored picture to move and check the sound.
   If the browser blocks autoplay, press **Play video**. Check both
   file digests in VEIL at the end.

Auto selected 480p or 720p in these tests. Neither upload recovered at
those resolutions. When the marker survives, the toolbar may suggest
restarting at the original quality. After a quality change, choose
1080p60 and restart from zero. If VEIL asks for a restart at the
right quality, check **Stats for nerds** for dropped frames, reduce
other work on the device and try again from zero. Skipped frames
can leave VEIL short of data even with plenty of video buffered.
A site can also change encoding between visits. Check the [tested files and limits](../../integrations/browser-extension/TEST-MATRIX.md#fixed-quality-youtube-check-with-transcode-grid)
before relying on a particular upload. These checks cover short clips
on the regular desktop watch page.

### Standard Grid timing

The site's controls and the restored movie need matching durations.
On an owner-controlled upload, Chrome and Firefox both received 1080p
but the carrier lasted about 607 seconds and the movie lasted about 54.
VEIL reported the mismatch. Choosing a higher resolution cannot change
that clock. For a longer standard Grid export, serve the original file
on a normal HTML page with a visible `<video controls>` element.

Check [the browser matrix](../../integrations/browser-extension/TEST-MATRIX.md)
before relying on a video service. Both loss of optical data and
changes in player behavior can prevent playback.

### Build and install

[Download the unsigned 0.6.0 preview](https://github.com/SaintNick1214/veil/releases/tag/browser-extension-v0.6.0) and [install the Chrome ZIP or Firefox XPI](../../integrations/browser-extension/README.md#install-in-a-dedicated-test-profile). The earlier 0.5.7 packages cannot read Transcode Grid. For a local build, follow the [source instructions](../../integrations/browser-extension/README.md#build-from-this-checkout). No YouTube account credentials belong in the extension.

See the [illustrated toolbar guide](Browser-extension.md#toolbar-preview) for the key and invitation review screens.

### First playback check

1. Open the authorized video on its normal YouTube watch page. Pause at the start and open **VEIL** from the toolbar.
2. Create or unlock your vault. In **Add access**, save the matching `ODRK2` key or verify and accept a direct invitation. For a grant, check that the **Visible frames** list includes the exact page origin, normally `https://www.youtube.com`.
3. Close the popup and leave the vault unlocked. Reload the watch page and play from the beginning. Select **Play video** if asked. Check for the original picture and sound in the same area, then seek back a few seconds.

### Troubleshooting

- **Still seeing blocks?** Check [website permissions and detection](Browser-extension.md#troubleshooting). Keep one visible video playing in the foreground from the beginning.
- **Only one quality setting works?** YouTube can re-encode each rendition differently. Try a stable higher quality through the normal player controls. A successful check on one upload does not guarantee every rendition.
- **The browser cannot read the video?** Ask the owner for a compatible copy or a [Watch link](Watch.md).

### For the owner

To test the 0.6.0 format, save the encrypted object and protected access
file, then use the separate [local packager](../Transcode-Grid.md).
Keep the original movie and private access files on your device.
Only the silent carrier belongs in the upload. Include a warning about
the rapidly changing pattern. Use an unlisted copy for testing and
remember that its link can be forwarded.

For standard Grid, follow the [Grid export and sharing steps](Browser-extension.md#for-the-owner). Test the processed upload before issuing an invitation. Use the page origin in **Direct video sites**, without the watch path or query string. Keep keys and invitations out of video descriptions and comments.

VEIL supplies no YouTube upload or download adapter. Use only content you are authorized to publish and view.

[Plex Web](Browser-extension.md#plex-web) · [Other players](Browser-extension.md#try-another-player) · [Compatibility](Compatibility.md)
