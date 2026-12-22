[VEIL](README.md)  /  **Reference**  /  6.1.0

## Find the first step that failed

Keep the original, matching key and any receipt. Start with the [Orbit sample](../../static/orbit.mp4) in a fresh test directory. A local success narrows the problem to delivery, the recipient or a particular input. **Avoid repeating an upload until its first reservation is accounted for.**

### Launch and local playback

| Symptom | First check | Next action |
| --- | --- | --- |
| No owner window | Is the launcher terminal still running? | Open the printed owner URL. Extract the whole archive if tools are missing. See [Desktop quick start](Desktop.md). |
| Local storage says **Needs attention** | Check the version, launcher and addresses under **Admin → Destinations → Local storage**. | Launch VEIL through the desktop entry point. Keep its terminal open. The bare comparison server starts no playback pair. |
| The ports differ from a guide | Another process may be using 8910 or 8911. | Use the assigned ports in Admin and issue new signed links. Avoid stopping unrelated services. |
| Existing objects and a missing or invalid signer | Verify the exact workspace, permissions and original signing backup. | Keep the old store intact. Restore the correct signer, or try a fresh empty workspace with `--local-dir`. See [Local storage](Local-storage.md). |
| A link works on the sender’s computer only | Look for `localhost` or `127.0.0.1` in either origin. | Set up [reachable services](HTTPS.md) and create a fresh link. Opening the owner port to the network is unsafe. |
| Watch opens to an empty field | The player launched without a complete link. | Paste the original full link. The browser can clear its fragment after use. |

### Input, preview and audio

- **No playable picture** · Try the bundled MP4. Check free temporary disk space and the FFmpeg tools. Open a fresh preview. A damaged input, missing decoder or unsupported codec can prevent playback even when encryption works. See [Safari and MKV](Mobile.md#safari-and-matroska).
- **Two subtitle tracks or unexpected captions** · Check for both an embedded track and an added sidecar. Use **CC** to cycle tracks or switch captions off. Text burned into the picture cannot be switched off. Review [track controls](Quality-and-size.md#track-controls) before exporting.
- **No sound in a shared movie** · Check mute, the selected source track and the audio mode. The shared player omits separate clear audio. Rebuild with **Encrypt** for private shared sound.
- **Quality setting unavailable or output larger than expected** · Check the codec and mode. Compare prepared bytes, carrier bytes and delivered media separately. A whole-movie carrier can run far longer than its payload.
- **Verified restore, browser cannot play it** · Check native browser codec support. [Add a compatible playback copy](Encode-and-restore.md#add-an-optional-playback-copy) while keeping the original.

### Browser extension on YouTube, Plex Web and other sites

If you see only blocks, open VEIL and unlock the vault. The [0.5.6 download](Browser-extension.md#first-playback-check) needs its **Device vault** tab open. With the [0.5.6.2 toolbar preview](Browser-extension.md#toolbar-preview), you can close the popup after unlocking.

Check that the browser allows access to the page and detection is running. If Firefox shows **Website access needed** after an update, review the request and reload the video page. Start at the beginning with a single visible player. A grant must include the exact site.

See the [extension troubleshooting table](Browser-extension.md#troubleshooting) for missing frames, sound, seeking and access errors. Keep invitations, viewing keys and private links out of support reports.

### Watch, access and recovery

| Result | Likely cause and safe next step |
| --- | --- |
| 401 or 403 | Check expiry, clock, original signed URL, intended host and signer. Request a fresh grant for the same object. |
| 200 instead of 206 on a range request | Confirm a single Range header reached the origin and the reverse proxy preserved the status and byte range. |
| CORS or trust error | Compare scheme, host and port on Watch, the build allowlist, the signed URL and the store’s CORS response. Expose Content-Range. See [Self-host Watch](HTTPS.md). |
| Key rejected | Match the file type and object ID. The viewing `.odrmkey` is bound to one exact signed Stream URL. A byte-store link takes `.odrk`. See [Files and formats](Formats.md). |
| Small ODRB clips work, larger movies require service workers | Confirm a dedicated HTTPS origin and an accessible `/playback-worker.js` at its root. The in-memory fallback stops at 32 MiB. See [the long-movie check](Mobile.md#a-short-clip-works-but-a-longer-movie-fails). |
| Playback stalls on a later seek | Check grant expiry, missing bytes and worker or proxy changes. Try a fresh grant, then run a complete restore. |
| Grid plays blocks or never starts | A carrier-only link shows the encrypted MP4. Use a verified Watch link. Recovery waits for all required records. A lower rendition can lose the entire layer. |
| Saved key or profile missing | Use the same browser profile, hostname and port, then unlock. Import a backup if needed. Clearing site data can destroy the only saved copy. |

### Provider and queue failures

- **Stream rejects a token** · Fix and verify the intended account first. If no reservation exists, review and retry. For an existing asset, resume or reload it from the same account. See [the retry decision](Cloudflare-Stream.md#recover-from-an-interrupted-attempt).
- **S3 privacy check fails** · Verify the dedicated bucket and read permissions. An unsupported policy check cannot establish privacy. Keep the bucket private. See [S3 and RustFS](S3.md).
- **No result after a successful upload** · Follow [Mux](Mux.md) or [PeerTube](PeerTube.md) to verify processing, rendition and expiry. Run recovery on the original receipt. Keep the proof.
- **A hook says success but there is no new object** · A test, excluded category, unrelated event or duplicate can have that outcome. Check the inbox, full CLI status and index. Match numeric UIDs and paths. See [Hook setup](Hook-setup.md) and [Jobs and recovery](Jobs.md).
- **Jellyfin shows no link** · Confirm the plugin loaded, the path inside Jellyfin matches the map and the grant is current. Try Jellyfin Web. See [Jellyfin](Jellyfin.md).

### Report a reproducible problem

Include release, OS and browser versions, synthetic input, selected options, the last successful step and a redacted status or error category. Describe whether an independent restore matched. Omit links, request dumps, screenshots of keys, real filenames, API responses, account IDs, tokens and private settings. See [Build and verify](Contributing.md).

---

[← Security and backups](Security.md)  ·  [All guides](README.md)  ·  [Files and formats →](Formats.md)
