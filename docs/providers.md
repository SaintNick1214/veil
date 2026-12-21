# Storage and delivery adapters

Choose the byte store when you control storage or need random access. Grid exists for a provider that accepts and transcodes a video. In Grid Original mode the visible blocks encode the encrypted compressed file, including all original streams. The carrier duration may greatly exceed the source duration. Access control, provider cost and recoverability must all be checked independently.

## Verification matrix

| Destination | Authorized write and read | Browser path | Privacy and cost | Evidence |
| --- | --- | --- | --- | --- |
| Local HTTP | Local atomic create, signed GET and Range | Static Watch v2 | One-hour grant by default. Host disk and egress. | Independent byte restore, Chrome and iOS Simulator Safari on distinct loopback origins |
| S3-compatible | Conditional PUT, presigned GET and range check | Static Watch v2 with an allowlisted endpoint | Private bucket, no public ACL or bucket policy. Storage, requests, complete verification download and subsequent delivery may be billed. | [RustFS tests](object-qualification.md) on Docker Desktop and Linux verified 698.57 MB playback, single and multipart duplicate protection, a 321-part transfer and full SHA-256. AWS and MinIO remain unverified |
| Cloudflare R2 Standard | Conditional S3 writes and signed ranges via the default account endpoint | Same v2 Watch and CORS requirements | Requires separate confirmation of both public domain settings and any other public routes | [R2 setup](object-qualification.md#cloudflare-r2-standard). Hosted conditional write, signed 206, separate-key Chromium playback and seek, exact movie and caption recovery, anonymous denial and expiry passed. CLI only |
| Cloudflare Stream | Signed-only direct upload or tus, signed HLS readback | Existing v1 Watch or desktop | Scoped account token stays local. One-hour Watch links. Storage and delivery are measured in carrier minutes. | [Signed production check](live-providers.md). 1080p and 720p restored the original. Lower renditions failed. A second private asset resumed by offset and restored a two-audio, two-subtitle MKV |
| PeerTube | Private resumable API, same-origin Web Video MP4 with expiring file token | Local owner recovery. Browser v1 HLS decoder does not accept these MP4 grants | Instance rules, disk, CPU, quotas and egress apply. No federation of public assets is requested. | Private PeerTube 9.0.1 on disposable Docker. 1080p bitstream preserved and verified. Actual 720p transcode failed all 109 seconds. Treat 720p as unsupported |
| Mux | Direct upload, signed-only playback policy, highest static MP4 via RS256 playback JWT | [Optional signed Watch MP4](mux-watch.md) and owner recovery | Static renditions, encoding, delivery and storage may incur charges. One private Plus upload | [Live highest MP4](live-providers.md) restored all 109 records. Signed ranges, CORS, rejection of anonymous previews, actual expiry and exact recovery passed |
| YouTube | No upload or retrieval adapter | [Play a VEIL Grid upload](wiki/YouTube.md) with browser extension 0.5.6 on the original page | Check each processed rendition. The viewer needs the matching key or an eligible grant. |
| Plex Web | Publish through the library’s normal workflow | [Browser extension 0.5.6](wiki/Browser-extension.md#plex-web) can read a compatible carrier on local or hosted Plex Web | Prefer Direct Play. The optional paired fallback is local only. |
| Other HTTP storage | Must return unchanged bytes, exact 206 responses, HEAD/GET, CORS and usable authenticated read URLs | Requires an explicit origin allowlist and adapter | Confirm authorization, grant expiry and pricing before use | Unsupported until qualified |

A signed link authorizes new reads until expiry. It cannot recall a key, buffered video or saved copy. Ciphertext length, access timing, carrier duration and the existence of an asset remain visible. Check thumbnail, poster and storyboard access separately for each deployment. The Grid writer has no plaintext audio or source metadata track. Do not assume a provider's preview privacy until tested.

## Same-file local comparison

Both paths used one generated 24-second 1280 × 720 H.264/AAC MP4, 10,530,487 bytes. No supplementary tracks were added. Each output was restored independently and matched the source SHA-256. The 1080p label describes the Grid carrier. It does not increase the original resolution.

| Measurement | Byte store | Grid, simulated Stream |
| --- | ---: | ---: |
| Upload | 10,532,335 B (1.00018×) | 16,053,227 B (1.52445×) |
| Complete media delivery | 10,532,335 B for one full object | 45,562,902 B of fMP4 |
| Response bodies by first playable observation | 262,728 B | 45,563,549 B including HLS playlists |
| Response bodies by seek | 2,360,136 B | 45,563,549 B |
| Chrome loadeddata from link dispatch | 45 ms | 12,516 ms |
| Seek to 19 s | 196 ms | 11 ms |

The Grid carrier contained 109 seconds at 30 fps. A local 1920 × 1080 libx264 veryfast pass with 7 Mbit/s VBV settings preserved all 3,270 rows. The realized average was about 3.34 Mbit/s. The decoder authenticated all 109 records. Grid could seek immediately after it had fetched and reconstructed the complete movie. The byte store fetched on demand. These are single local observations in a warm browser with the static page already loaded. Browser prefetch, provider encoding, network latency and content change the result. The Grid reader received synthetic HLS via test interception. This experiment made no external provider request. [Raw measurements](delivery.json)

## PeerTube qualification

A separate run on the same 24-second source created a fresh 16,053,295-byte Grid carrier. The local instance received it through the resumable upload API with private visibility. It produced 1080p and 720p Web Videos. For both files a read without a token returned 401. A file token with approximately eight hours left returned 206 to a range request and allowed the test origin through CORS. Actual TTL depends on the instance.

- The 16,053,295-byte 1080p file had a different MP4 container hash but an identical H.264 elementary stream after Annex B extraction. All 3,270 rows survived and all 109 Grid records authenticated. The restored original matched SHA-256.
- The 21,043,220-byte 720p file had a different H.264 stream. The reader recovered 0 of 109 complete seconds. A larger file after transcoding did not preserve the symbols. No plaintext output was committed. The test does not identify the relative contributions of resizing and rate control.
- A second independent encryption produced 16,053,098 bytes at 1080p and 21,060,522 bytes at 720p. The same pass and rejection repeated, respectively. The harness checked that the failure left no plaintext output.
- Use the highest verified rendition or the byte-preserving path. Keep a local original until the delivered version authenticates. The 1080p result establishes pass-through only on this configuration. Other PeerTube installations may re-encode it too.

## Run a local comparison

From a source checkout install the desktop requirements, local CLI and provider extras. Build the Grid helper and static dependencies. The helper is a fixed local executable. The portable core can still run independently without ffmpeg, Node, the SDKs or desktop dependencies.

```sh
python -m pip install -r requirements.txt -r destinations/requirements.txt '.[s3]'
python grid/build.py
npm ci --ignore-scripts --no-audit --no-fund
python tests/provider_checks.py -v
python -m pip install playwright
python tests/compare_delivery.py --chrome /path/to/chrome --report build/delivery.json
```

For Docker-based integration tests, use the local Docker Desktop socket and the exact image digests in the test scripts. Run `CHROME_BIN=/path/to/chrome python tests/rustfs_local.py` and `python tests/peertube_local.py`. They start disposable loopback services with random credentials and synthetic inputs. The test harness stops only its own containers. A production bucket, website, API credential or payment is unnecessary.

## Private operator settings

Use a mode-0600 JSON file away from the site, media library and object directory. Only the following field names are shown. Do not put secret values in a command, commit, issue or shared link. Keep signing credentials separate from movie keys.

| Type | Settings fields |
| --- | --- |
| S3 | `endpoint` (HTTPS origin or HTTP loopback), `region`, `bucket`, `access_id`, `access_secret` |
| Cloudflare | `provider` set to `cloudflare`, `account`, `token` scoped to Stream |
| PeerTube | `provider` set to `peertube`, `endpoint`, `channel` numeric ID, `token` for that account, optional `height` |
| Mux | `provider` set to `mux`, `token_id`, `token_secret`, `signing_id`, `signing_pem` as RSA PEM or base64-encoded PEM |

For Cloudflare R2, use the [dedicated CLI option and scoped environment](object-qualification.md#cloudflare-r2-standard). R2 omits the generic bucket ACL and policy APIs.

For generic S3, create a dedicated private bucket with owner-only ACL, no bucket policy and CORS permitting GET/HEAD, Range, and exposing Content-Range, Accept-Ranges and Content-Length. The client requires read access to bucket policy and ACL for preflight plus read/write to the intended objects. Use path-style addressing. Assumed-role or rotating session tokens are not implemented. Use the endpoint's exact origin when building Watch. The SDK signs the storage request, the key stays local. The optional read grant travels in the URL, so redact proxy and storage query logs. Failing CORS or a failed privacy or integrity check yields no share link. A remote object may exist after failure. Inspect that same object and use `--existing` for re-verification. Do not blindly upload again.

```sh
odrm s3 /private/store/OBJECT_ID.odrb --settings /private/s3.odrmcredentials \
  --key /private/movie.odrk --watch https://watch.example.org \
  --upload --out /private/watch.link
```

The S3 link omits the viewing key by default. Pass `--include-key` only for intentional bearer sharing. Expiry is in seconds with `--ttl`. Renewing a link also verifies the full remote hash and may consume egress.

For transcoding providers, create the carrier locally. Its private `.odrg` proof includes a decryption key, size, original and upload digests. The adapter receives the carrier and its public dimensions only. The two commands after local generation access the selected service. Confirm only if authorized and willing to incur its charges.

```sh
umask 077
python -m destinations grid movie.mp4 --out carrier.mp4 --proof /private/movie.odrg
python -m destinations publish carrier.mp4 --proof /private/movie.odrg \
  --settings /private/provider.odrmcredentials --receipt /private/job.odrmreceipt \
  --confirm-private-upload
python -m destinations recover --proof /private/movie.odrg --out restored.mp4 \
  --settings /private/provider.odrmcredentials --receipt /private/job.odrmreceipt
```

A receipt identifies one job without storing its tokens. If processing is pending, repeat only recover. A partial upload with no confirmed reference requires an owner check. The CLI does not automatically restart ambiguous writes. For Cloudflare or a [Mux-enabled Watch build](mux-watch.md), add `--watch https://watch.example.org --watch-link /private/grant.link --include-key` to recover to issue a full v1 Watch link. For any carrier adapter, an optional `--grant-out` writes a private, time-limited carrier grant without a decryption key. Avoid proxy logs of grant paths and query strings. A third-party origin must support WebCodecs, the receiver's HLS layout and suitable CORS before browser playback can be claimed. Keep originals and proof files until independent recovery succeeds.

## Adapter contract and official references

The byte store preserves records and exposes HTTP ranges. The optional video path implements `Destination.publish(carrier, issued)` and `Destination.fetch(reference, seconds, path)`. Persist only the opaque reference. Resolve processing state, verify private policy, reject redirects and unexpected hosts, and fetch one authorized MP4 representation. Verify H.264 dimensions, recover the protected rows and authenticate every AES-GCM block plus the original digest before exposing output. Reject unqualified renditions. The generic receiver accepts local MP4 data only.

- [Cloudflare private upload](https://developers.cloudflare.com/stream/uploading-videos/direct-creator-uploads/), [tus](https://developers.cloudflare.com/stream/uploading-videos/resumable-uploads/), [signed access](https://developers.cloudflare.com/stream/viewing-videos/securing-your-stream/), [pricing](https://developers.cloudflare.com/stream/pricing/)
- [S3 presigned URLs](https://docs.aws.amazon.com/AmazonS3/latest/userguide/using-presigned-url.html), [conditional writes](https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-writes.html), [RustFS Docker](https://docs.rustfs.com/en/installation/container/docker)
- [Mux direct uploads](https://www.mux.com/docs/api-reference/video/direct-uploads/create-direct-upload), [signed playback](https://www.mux.com/docs/guides/secure-video-playback), [static MP4](https://www.mux.com/docs/guides/enable-static-mp4-renditions), [pricing](https://www.mux.com/docs/pricing/overview)
- [PeerTube video upload and tokens](https://docs.joinpeertube.org/api-rest-reference/api/video.html), [private files](https://docs.joinpeertube.org/api-rest-reference/api/static-video-files.html), [privacy](https://docs.joinpeertube.org/admin/privacy-guide)
- [YouTube API Services developer policies](https://developers.google.com/youtube/terms/developer-policies) restrict downloading and storing audiovisual content without prior written approval.
