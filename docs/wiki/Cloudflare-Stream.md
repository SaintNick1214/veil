[VEIL](README.md)  /  **Destinations**  /  6.1.0

## Upload a private carrier to Cloudflare Stream

Start with a short, authorized test video. Stream transcodes an encrypted H.264 carrier. **The carrier can be much longer than the movie.** Review [Stream pricing](https://developers.cloudflare.com/stream/pricing/) and the measured carrier duration before confirming. The [local test](First-movie.md) is free of provider operations.

### Connect only the intended account

1. Use a Stream-enabled account. Create an API token restricted to that account’s Stream read and edit operations. Keep the account ID and token on the owner machine. No R2, DNS, domain or account-wide administration permission is needed.
2. Open **Settings → Cloudflare Stream** and enter the account ID and token. Select **Verify & connect**. The same connection appears in **Admin → Destinations → Cloudflare Stream**.
3. To keep a copy, choose **Save encrypted on this device** and set a distinct passphrase before verification. Export a private `.odrmstream` backup. After restart use **Unlock & verify** in the same browser profile.
4. Verification reads `GET /accounts/{account_id}/stream/storage-usage`. It creates no reservation. A token with read access alone can pass. Only the upload checks edit access.

### Check one delivery

- Select **Whole video**, choose the [output](Quality-and-size.md), **Preview**, then **Run local test**. Use encrypted audio for shared playback. Back up the owner key if you want a lasting desktop archive.
- Choose **Upload to Stream**. Verify the displayed account, carrier bytes and duration. Confirm once. The app requires signed-only playback before sending data and checks it again before retrieval.
- Wait for an available high rendition. Check **Verified**, the authenticated count and delivered bytes. Use **Show encrypted video** to inspect the returned carrier. Save any desired archive and create links while the verified result is open.

### Share the right thing

| In **Share stream** | Recipient experience |
| --- | --- |
| **Watch link → Create watch link → Copy watch link** | The complete link includes a rendition key and a signed grant. Open it in a trusted browser. |
| **Separate key → Create link & save key** | Send the exact signed URL and the viewing `.odrmkey` separately. Deliver the viewing passphrase through another trusted channel. Use [the desktop import flow](Watch.md). |
| **Encrypted video → Create signed Cloudflare URL** | Cloudflare displays the encrypted blocks. **Signed HLS URL for media players** gives a playlist. These grants omit the movie key. Clear audio may still be audible. |

The desktop requests one-hour signed HLS access. A dashboard link or asset ID alone lacks the decryption information. A signed grant can incur delivery costs. Only an authorized recipient should receive a link or key.

### Recover from an interrupted attempt

**Rejected before reservation** · Choose **Fix connection**, verify the corrected settings, then **Review upload** or **Retry upload** and confirm again. A failed replacement preserves the previous connection.

**Existing asset** · Restore the original account. Choose **Resume upload** if the resumable URL and app session remain valid, or **Reload Stream** to check the same asset. At 200,000,000 carrier bytes the app switches to tus with 16 MiB chunks. After a lost reservation response, check the displayed test name in the dashboard before trying another write.

**Damaged rendition** · A private 24-second sample restored at 1080p and 720p. The three lower renditions recovered zero of 109 records. Check the highest available version and keep the source. A successful local run cannot guarantee recovery after a provider transcode.

### Headless alternative

Prepare [the local carrier and proof](Provider-CLI.md). Bind `CF_ACCOUNT_ID` and `cf_key` securely to the owner process. Replace `--settings "$profile"` with `--stream-env` in both provider commands, or use the exported Stream backup with `--settings`. Keep every receipt private.

[Stream test report](../live-providers.md) · [Signed playback](https://developers.cloudflare.com/stream/viewing-videos/securing-your-stream/) · [Resumable uploads](https://developers.cloudflare.com/stream/uploading-videos/resumable-uploads/)

### Check duration before a large upload

The carrier path caps each asset at **36,000 seconds**. One whole-movie layer with encrypted or removed audio holds at most **3,488,112,000 prepared bytes** at that duration. Clear audio, account minutes, provider policies and temporary disk can impose lower limits. Check current service terms and capacity before reserving an asset. The desktop’s direct local archive and a byte store bypass the carrier duration limit.

For a large test, leave space for both the carrier and the retrieved media, plus temporary work files. Keep the tab and owner process open. A transfer in 16 MiB parts can recover a lost acknowledgement in the same session. Losing the reservation or upload URL can require an owner check. [Transfer evidence](../live-providers.md#resuming-a-second-private-stream-upload) · [700 MB example](Quality-and-size.md#plan-for-a-700-mb-movie)

---

[← Cloudflare R2](R2.md)  ·  [All guides](README.md)  ·  [Mux →](Mux.md)
