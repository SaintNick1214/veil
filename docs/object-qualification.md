# Private object tests

## Local S3-compatible storage

The local baseline costs no hosted storage or network fees. An isolated RustFS 1.0.7 server listened on loopback only, with random credentials, no admin console and a disposable volume. The Linux x86-64 run on 16 December 2026 used Chromium 156, FFmpeg, boto3 1.45.1 and a temporary memory-backed filesystem. The S3 object store received ciphertext. The browser opened a link and imported the viewing key separately.

| 1080p test | Observation |
| --- | ---: |
| Generated H.264/AAC original | 698,565,484 B over 778.12 s |
| Encrypted object with a 96 B WebVTT track | 698,651,428 B |
| Increase | 85,944 B (0.0123%) |
| Object layout | 5,331 records of up to 128 KiB plus an authenticated header |
| Encode and separate full restore | 3.15 s and 3.12 s |
| Upload and verification, including full ciphertext read | 6.65 s |
| First loaded data after key selection | 137 ms, 1,704,808 B transferred |
| Seek to 715 s | 191 ms, 5,899,624 B transferred cumulatively |

A repeated synthetic 12-second pattern approximated a large file without using any personal video. No playback copy was included. The independent full restore matched the source SHA-256. The recipient displayed both caption cues, decoded audio and skipped a 636,825,504-byte span. These are local warm-machine observations. Real storage, mobile performance and HTTPS latency can dominate. Video duration and picture complexity have little direct effect on object overhead. Each 128 KiB record adds a 16-byte authentication tag. The encrypted header is 552 bytes. A separate playback copy, if requested, adds its own media and tags.

### Multipart boundary

We transferred a sparse 5,368,725,504-byte synthetic **transport fixture** using the actual 5 GiB switch. Its 321 parts took 42.48 seconds. Anonymous denial, a signed partial response and whole-object SHA-256 verification took 7.19 seconds. This isolates S3 transfer semantics. The larger fixture was neither a movie nor an encryption throughput benchmark.

A second conditional completion for the same key was refused. Its probe used the same client with the threshold lowered only in the test to avoid a redundant 5 GiB transfer. The existing object's size remained intact and the bucket had zero unfinished multipart uploads. The uploader now aborts only its own uncommitted transaction after an explicit 409 or 412. A timeout or server error while completing is ambiguous. Check the same key and provider's unfinished upload list before deciding whether to retry.

### Reproduce offline

Install the [development dependencies](compatibility.md#reproduce-the-combined-checks), including the S3 extra. Use a trusted [RustFS 1.0.7 release binary](https://github.com/rustfs/rustfs/releases/tag/1.0.7). We verified the Linux musl archive against the publisher's release digest before extracting the single binary. Set `CHROME_BIN` to a Chromium executable with H.264 and AAC support. No real account credentials are required.

```sh
python tests/object_checks.py
python tests/native_objects.py --rustfs /path/to/rustfs
python tests/native_objects.py --rustfs /path/to/rustfs --movie-mb 700 --tmp /scratch
python tests/native_objects.py --rustfs /path/to/rustfs --multipart --tmp /scratch
```

Use a private scratch parent with sufficient headroom. Allow at least 3.5 GB for the movie and 6.8 GB for the multipart run on a filesystem supporting sparse files. A smaller `--movie-mb 80` fixture is also available. The native run used a separate executable because a second Docker engine with a copy-based filesystem could not fit the RustFS image and container layers. The [original Docker check](../tests/rustfs_local.py) passed separately on Docker Desktop.

## Cloudflare R2 Standard

**Hosted qualification · 16 December 2026.** One conditional write to a private Standard bucket succeeded with temporary credentials. An earlier credential set had returned HTTP 403. After granting access to the test bucket, three read-only checks reused the same object. Each check used a new signed grant. This is a CLI feature on the main branch. The 5.3.0 desktop S3 editor still rejects R2 endpoints.

| Check | Result |
| --- | --- |
| Scope | Default account endpoint, managed domain disabled, zero custom domains, one loopback Watch origin |
| Media | 24 seconds of synthetic 1280 × 720 H.264 and AAC, 10,534,026 bytes, plus 96 bytes of WebVTT |
| Stored object | 10,535,986 bytes. Full ciphertext SHA-256 matched. Independent restores of the original and VTT were byte-identical |
| Anonymous request | HTTP 400 with R2's exact XML error `InvalidArgument` / `Authorization` at the unsigned API URL |
| Signed request | HTTP 206 with the exact offset and length. Only the configured origin received CORS access. A different origin could not read the response |
| Chromium 156, Linux x86-64 | First visible player in 840 / 908 / 835 ms. Seek to 19 s and advance 250 ms in 827 / 927 / 963 ms. Audio decoded and both caption cues appeared |
| Browser transfer | 18 / 17 / 17 signed range responses, 2,098,072 / 1,966,984 / 1,966,984 bytes through the seek check. Full verification downloads were measured separately |
| Expiry | A five-second grant returned 206 while valid and 403 after expiry |

The three browser runs include network and browser work under these test conditions. They do not predict full-title throughput, physical iPhone performance or R2 multipart behavior. The API's unsigned response alone cannot verify domain or Worker privacy. The R2 verifier accepts only 401, 403 or the narrowly matched missing-authorization error above at the pinned HTTPS endpoint. Other 400 responses fail the check. Generic S3 continues to require 401 or 403.

R2's [S3 compatibility matrix](https://developers.cloudflare.com/r2/api/s3/api/) omits GetBucketPolicy and GetBucketAcl. Generic S3 mode continues to require those checks. The separate R2 mode pins the account endpoint and requires the operator to verify [public access settings](https://developers.cloudflare.com/r2/buckets/public-buckets/).

1. Use a dedicated Standard bucket at the default jurisdiction endpoint. Verify r2.dev is disabled, there are no custom public domains, and no Worker, CDN or other route publicly serves the bucket. CORS alone cannot make a bucket private.
2. Allow only the actual Watch origin through CORS, with GET and HEAD, request header Range and exposed headers Content-Range, Accept-Ranges and Content-Length. See [R2 CORS](https://developers.cloudflare.com/r2/buckets/cors/).
3. Bind `CF_ACCOUNT_ID`, `R2_BUCKET`, `R2_ACCESS_KEY_ID` and `R2_SECRET_ACCESS_KEY` through a secure environment. The [R2 S3 pair](https://developers.cloudflare.com/r2/api/tokens/) should have Object Read & Write scoped to that bucket. For [temporary credentials](https://developers.cloudflare.com/r2/api/s3/temporary-credentials/), bind `R2_SESSION_TOKEN` as well. For a small synthetic upload and verification the test granted GetObject, HeadObject and PutObject. The read-only repeats used only GetObject and HeadObject. Set `--ttl` within the remaining credential lifetime. Session expiry can invalidate a longer grant. Keep the account token out of the Watch build. Review [free allowances and usage costs](https://developers.cloudflare.com/r2/pricing/).
4. Build Watch in a fresh directory. Serve only that directory. Set the actual Watch origin and paths appropriate to your installation.

```sh
python viewer/build.py build/watch-r2 \
  --storage-origin "https://${CF_ACCOUNT_ID}.r2.cloudflarestorage.com"
odrm s3 /private/objects/OBJECT_ID.odrb --r2-env --confirm-private-r2 \
  --key /private/owner/movie.odrk --upload --watch https://watch.example.org \
  --out /private/owner/movie.link
```

Use `--network-env` for signed verification behind a trusted HTTP proxy and local CA. A verified grant requires anonymous denial, exact 206 range semantics, the explicit Watch origin with Content-Range exposed and a complete ciphertext hash match. Allow time and transfer budget for the full readback. The CLI does not inspect management settings or fall back to a Stream token. A failed check can leave a remote object. Use `--existing` and a fresh private output to recheck without uploading again. The link omits the viewing key unless `--include-key` is explicit. The account identifier is visible in the R2 hostname. A presigned URL is sensitive even without the AES key. Neither belongs in request logs.

### Rehearse and qualify signed playback

`python tests/live_r2.py` defaults to a **local-only** Docker RustFS rehearsal with random credentials. Only the test harness redirects the SDK client to loopback. It runs the R2 argument parser, privacy confirmation, conditional write, existing-object check, signed access and browser playback logic. The hosted test path has no SDK redirect. It accepts no media path and never lists, configures or deletes hosted objects.

Both local runs restored the 10,530,487-byte generated source and its captions from the 10,532,447-byte downloaded object. The returned ciphertext SHA-256 matched. Anonymous access and an expired 5-second grant each returned HTTP 403. The Chromium recipient read 32 signed HTTP 206 responses on the initial run, decoded audio, displayed both caption cues and sought to 19 seconds. A separate read-only repeat passed with 31 signed ranges. These numbers characterize RustFS only. A Linux x86-64 repeat using the RustFS 1.0.7 binary also passed both paths, each with 29 signed responses. A second write for the existing key was refused in the generic S3 test.

For an authorized live test, first verify the dedicated private bucket and bindings above. Allow the exact origin `http://127.0.0.1:18493`. Set `CHROME_BIN` to Chromium with H.264 and AAC support, install the same test dependencies as the offline suite and choose a new private directory outside the repository. The first command can incur storage and request charges and leaves a single encrypted object on the provider. The second uses the same local evidence without issuing a write. Use it to check an ambiguous first result before considering another upload.

```sh
python tests/live_r2.py --confirm-private-r2 --confirm-synthetic-upload /private/new-run
python tests/live_r2.py --confirm-private-r2 --existing /private/new-run
```

The local directory contains only generated media, its encrypted object, a private synthetic movie key and a destination fingerprint. Keep it private. The presigned URL remains in memory. A successful check requires anonymous denial, an exact CORS origin, exclusion of an unrelated origin, signed partial reads, complete ciphertext and restored source checks, successful separate-key Watch playback, seeking and actual read expiry. Use `--network-env` only for a trusted proxy and CA configuration.
