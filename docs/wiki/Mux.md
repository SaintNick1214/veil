[VEIL](README.md)  /  **Destinations**  /  6.1.0

## Deliver a signed Mux MP4

Mux support uses an owner-side Grid upload and the **highest static MP4**. The optional recipient module must be enabled in a separate Watch build. The standard desktop player omits this module. Review [Mux pricing](https://www.mux.com/docs/pricing/overview) before uploading.

### Prepare an isolated Mux environment

1. Create an access token with **Video read and write** for the chosen environment. Create a playback signing key in the same environment. Use the signing key ID and an RSA private key of at least 2048 bits. Limit access to the owner process.
2. Open **Admin → Destinations → Mux**. Enter the API token ID and secret and the signing key ID and private key. Use base64 PEM in a single-line form. **Test settings** checks token permissions with `whoami` and parses the signing key locally. It cannot establish that the signing pair works until delivery.
3. Export an encrypted profile for `--settings` or bind `MUX_TOKEN_ID`, `MUX_TOKEN_SECRET`, `MUX_SIGNING_KEY_ID` and `MUX_SIGNING_PRIVATE_KEY` securely to the CLI. For the latter replace `--settings "$profile"` with `--mux-env`. Keep all four values out of Watch and command history.

### Build the recipient site

Follow the [Command line](CLI.md) setup including npm. Use a new build directory and deploy only its contents on a trusted HTTPS origin. For Compose see [Docker Compose](Docker.md).

```sh
python viewer/build.py build/watch-mux --mux
```

This includes the Mux reader and permits the Mux media origin. If also serving ODRB, add your exact `--storage-origin` at build time. Check that the deployment serves JS and MJS correctly and has no third-party scripts.

### Verify the actual rendition

Use [Grid provider CLI](Provider-CLI.md) to create, check and publish one new synthetic carrier privately. The adapter requests **Plus**, a signed-only playback policy and **highest** static output. Mux’s special test mode watermarks and truncates media, which can destroy recovery. An ordinary private upload can incur charges.

Wait for the asset **and** `highest.mp4` to become ready. With `job` and `profile` set as in the provider guide, this optional recipient check performs a full paid read and writes an **included-key** link. Replace the example player origin.

```sh
python -m destinations recover --settings "$profile" \
  --proof "$job/owner.odrg" --receipt "$job/job.odrmreceipt" \
  --out "$job/recipient-check.mp4" --watch https://watch.example.org \
  --watch-link "$job/mux.link" --include-key
cmp static/orbit.mp4 "$job/recipient-check.mp4"
```

Open the link privately in a clean current browser. Check first picture, sound and a seek. The one-hour signed playback token is distinct from the decryption key. This Mux link includes both. Choose [a byte store](S3.md) if you need separate key delivery.

### Common failures

An unfinished static output calls for another **recover** on the same receipt. Check that the original token ID is still in use and the signing key belongs to that Mux environment. `--network-env` is an opt-in for trusted proxy and CA settings on Mux operations. An early seek works only after complete authenticated reconstruction. The reader uses 4 MiB range windows and still needs memory for the reconstructed movie.

[Browser evidence](../mux-watch.md) · [Mux static MP4](https://www.mux.com/docs/guides/enable-static-mp4-renditions) · [Mux signed playback](https://www.mux.com/docs/guides/secure-video-playback)

---

[← Cloudflare Stream](Cloudflare-Stream.md)  ·  [All guides](README.md)  ·  [PeerTube →](PeerTube.md)
