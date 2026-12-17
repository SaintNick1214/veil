[VEIL](README.md)  /  **Start here**  /  6.1.0

## Run a private comparison

Use a short H.264/AAC MP4 you are allowed to copy. The [eight-second Orbit clip](../../static/orbit.mp4) is a synthetic example. Download the raw file if you want to repeat this test. The example already visible on launch shows a previous compact result.

1. For a one-off test, leave **Temporary key** selected. To keep the result, use **Settings → Movie keys → Generate a new key**, enter a passphrase twice, then choose **Generate & save key**. Use **Back up key** and keep that file and its passphrase separately.
2. Select **Choose video**. For an exact copy select **Whole video**, **Original**, **Reduce size → Off**, **Audio → Encrypt**, **Subtitles → Encrypt**. Leave external subtitles empty.
3. Choose **Preview**. The right pane now shows the planned movie before encryption. Compare dimensions, duration, sound and the estimated upload. Nothing has been sent to a provider.
4. Select **Run local test**. The app encrypts, builds an H.264 carrier, simulates a transcode and verifies recovery. Wait for **Verified** and the full authenticated block count.
5. Select **Show encrypted video** for a synchronized third pane. Scrub through the scene. Press **Esc** to hide it.

![Local test of Orbit with a 3.63 MB original, a 5.54 MB Grid carrier and 38 of 38 authenticated records](images/original.png)

In this local run the eight-second, 720p movie became a **38-second 1080p carrier**. All 38 records authenticated. The **15.70 MB returned media** figure describes the local transcode. The upload would have been **5.54 MB**. Neither number predicts a provider’s output.

### Keep a movie offline

| Starting point | Action |
| --- | --- |
| After Preview with a saved key unlocked | Choose **Encrypt to file** to create a local archive directly. |
| After a verified test with the active saved key | Choose **Save encrypted movie** while the result is open. |
| Reopening an archive | Choose **Settings → Movie keys**, unlock the matching owner key and select **Open encrypted movie**. |

Check the saved file in a second session before discarding anything. A temporary key cannot be reconstructed later. The [signed store](Local-storage.md) serves `.odrb` files from the CLI. Keep a desktop `.odrm` archive with its own backup.

### What does Verified mean?

The decrypted bytes matched the **planned movie**. Keeping Original and all default track options preserves the source file byte for byte. Editing resolution, sound or subtitles can change the planned bytes before encryption. For an independent file comparison, follow [Encode and restore](Encode-and-restore.md). For a real private upload, follow [Cloudflare Stream](Cloudflare-Stream.md).

---

[← Desktop quick start](Desktop.md)  ·  [All guides](README.md)  ·  [Admin Center →](Admin.md)
