# Watch a private Mux Grid movie

Enable this only on a trusted standalone Watch deployment that needs Mux. The default viewer continues to accept existing Stream and ODRB links. The Mux module and its media origin are omitted unless opted in. This does not update a published site or the installed desktop app.

## Build and share

Use the same source dependencies and signed-only upload as the [provider check](live-providers.md). The owner supplies the Mux API token pair and playback signing key pair. Use secure bindings. For a fresh build directory, run the following command.

```sh
python viewer/build.py build/watch-mux --mux
```

Alternatively use `WATCH_MUX=1 docker compose build watch` with the [existing Compose setup](deployment.md), or build the Watch image with `--build-arg WATCH_MUX=1`. The storage allowlist remains separate. If npm needs a trusted local CA, add `--secret id=registry_ca,src=/path/to/public-ca-bundle.pem` to the Docker build. BuildKit exposes the public trust anchors only during dependency installation. Serve all output files from the root of one HTTPS origin with JavaScript MIME types for both .js and .mjs. Keep analytics and injected scripts off this origin.

Once the highest static MP4 is ready, verify it with the owner CLI. Replace the example Watch origin and paths. Add `--network-env` only for a trusted proxy and CA environment. This command consumes one full delivery.

```sh
python -m destinations recover --mux-env \
    --receipt build/private-test/mux.odrmreceipt \
    --proof build/private-test/owner.odrg \
    --out build/private-test/checked-copy.mp4 \
    --watch https://watch.example.org --watch-link build/private-test/movie.link \
    --include-key
```

Treat the entire contents of the link file as a secret. Its fragment includes the viewing key and a one-hour playback grant. Send it privately. For separate-key delivery, use the [byte store](byte-watch.md) instead. The recipient needs neither a Mux account nor signing material. The Watch page clears the fragment, checks expiry, verifies the signed URL fingerprint and gives only the delivery grant and public carrier parameters to its worker. It accepts the exact signed highest MP4 URL shape on `stream.mux.com`. Redirects and non-206 responses are refused.

The reader requires an indexed, fast-start, single-track H.264 carrier. It uses 4 MiB range windows and reads samples in decode order. A split sample is copied across a window boundary. Index and sample sizes are checked before allocating. The Reed–Solomon decoder and the per-record AES-GCM and complete SHA-256 checks are shared with Stream. Watch only opens the restored movie after verifying it. The network buffer is bounded, but the MP4 index, decoded frames and complete authenticated movie also consume memory or temporary storage. Use an original that the recipient's browser supports. A compatible MP4 is the safest choice.

## Verification

The existing [109-second signed Mux delivery](live-providers.md) opened on a clean Linux Chromium 156 recipient. It made 11 range requests totaling 43,435,441 bytes, without a referrer, account headers, cookies or any unexpected origin. The 24-second verified movie's SHA-256 matched the original 10,534,026-byte MP4. Two successful online runs took 15,924 ms and 12,633 ms to load the first frame after link dispatch. Seeking to 19 s after full reconstruction took 65 ms and 73 ms. Audio decoded and playback advanced. A third attempt without the workspace’s required proxy failed to connect. The opt-in network flag now passes only network and browser runtime settings to the clean recipient, leaving account credentials out. The fixture's separate test hash calculation is additional instrumentation.

```sh
python tests/mux_watch.py --chrome "$CHROME_BIN"
```

On an x86-64 Linux host the Watch container ran with a read-only filesystem, all capabilities dropped and UID 101. Its nginx origin rejected a source path and emitted no access log. Chromium played an independent signed HTTP object and replayed the actual Mux rendition bytes through simulated ranges on that build. The online benchmark above used the standalone static build directly.

The offline test uses a local synthetic carrier. It checks one positive case plus disabled support, wrong host, extra URL arguments, expiry, ignored ranges, authorization refusal, a missing later range, truncated data, changing object length, a mismatched CORS origin, a malformed index and a wrong key. No failed case produced a movie URL.

To repeat on the original 24-second synthetic Mux receipt, add `--proof build/private-test/owner.odrg --receipt build/private-test/mux.odrmreceipt --confirm-delivery`. This consumes two complete reads for the owner and recipient. No link is saved by the test. Use a clean shell containing only the necessary owner bindings. Physical devices, third-party players, other codecs, other Mux rendition types and long-title performance remain unverified.
