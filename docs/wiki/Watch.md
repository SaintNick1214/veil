[VEIL](README.md)  /  **Playback**  /  6.2.0

## Open a shared movie

**Watch compatibility** · Use Watch 6.2.0 or later for Grid or Classic videos encoded by VEIL 6.2.0, even if the sender selected six repair frames. Older Grid and Classic videos still play in Watch 6.2.0, and ODRB is unchanged. If you host Watch separately, update it before sharing newly encoded links.

A Watch link points to a player and carries instructions for a specific movie. Open it only on an origin you trust. If the link starts with `http://127.0.0.1` or `http://localhost`, it works only on the computer running that player. Ask the sender for a [reachable HTTPS link](HTTPS.md) to watch elsewhere.

![Watch waiting for a complete link, with no link or key entered](images/watch.png)

### Which item did you receive?

| Item | Open it this way |
| --- | --- |
| YouTube, Plex Web or another page with a VEIL Grid video and a key or invitation | Use the [browser extension](Browser-extension.md). Enter access in its vault, then play on the original page. |
| Complete Watch link with the viewing key included | Open the entire link in a current browser. Select play if autoplay is blocked. Anyone with that link can save the movie. |
| Watch link plus a separate `.odrk` file | Open the link or paste it into Watch and choose **Watch**. At the key prompt choose **Choose key file** and select the matching file. |
| Signed Stream URL and a viewing `.odrmkey` file | In the desktop app use **Settings → Movie keys → Import key**, unlock the viewing key, then paste the matching signed URL into **Open stream**. |
| Signed Cloudflare player URL or HLS playlist alone | This shows the encrypted carrier. Ask for a watch link or the proper separate viewing package to see the movie. |
| `.odrm` archive | Use **Open encrypted movie** in the desktop app with the corresponding owner key. See [First movie](First-movie.md). |

If the page clears the fragment from the address bar, that is expected. Use the original complete link for another visit. Do not send a screenshot of the link, passphrase or key to troubleshoot.

### Send a byte-store link

Follow [Encode and restore](Encode-and-restore.md) and [Local storage](Local-storage.md) or [Self-host Watch](HTTPS.md). The default `odrm share` command writes a link and leaves the viewing key separate. Send the link and the `.odrk` through **different trusted channels**. The file contains the raw key.

To make a one-click link, add `--include-key` deliberately and use a new output filename. Set `--ttl` in seconds. The default is one hour. A short expiry can stop playback during a later seek. Renew the grant for the same object and original viewing key.

### Verify as a recipient

1. Use a fresh browser profile with no owner session. Confirm the correct site opened and inspect the first picture.
2. Seek near the end, play through a caption and check the expected audio track. For an ODRB object, the player authenticates each requested record. Perform a separate [full restore](Encode-and-restore.md) to check unplayed portions.
3. With a disposable sample, try a different key and an expired link in fresh sessions. Neither should unlock new content. If a later record is missing or damaged, playback should stop.

![The synthetic Orbit clip playing in Watch with a decrypted WebVTT caption](images/screen.png)

Grid links take longer to start because the entire selected layer must verify first. For sharing controls specific to a video service, see [Cloudflare Stream](Cloudflare-Stream.md) and [Mux](Mux.md).

### What the player keeps

The static ODRB player uses a tab-scoped media route. Its service worker receives authenticated media bytes. The player writes no plaintext, links or keys to Cache Storage, IndexedDB or localStorage. This does not control browser internals, screenshots, clipboard history or operating-system storage. Close the tab when finished. A sender can limit subsequent reads but cannot revoke an already recovered copy. [Player design](../byte-watch.md#two-independent-services).

---

[All guides](README.md)  ·  [Local storage →](Local-storage.md)
