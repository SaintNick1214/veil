# Private delivery tests, 16 December 2026

The two services both returned an authentic original for this fixture. The most efficient verified Stream rendition was **1080p**, even though the movie itself was 720p. Pin a verified rendition. Do not let a bandwidth estimate select a different one. A single successful clip cannot establish general reliability.

## One identical input

A generated 24 s, 1280 × 720 H.264/AAC MP4 measured 10,534,026 B. It used testsrc2, a 440 Hz tone, 24 fps, CRF 19 and two-second GOPs. The [local benchmark](../tests/compare_delivery.py) regenerated the same source on Linux. We compared source SHA-256 before comparing measurements. The previous [Mac measurements](providers.md#same-file-local-comparison) use a different FFmpeg build.

Both live providers received the **same 16,053,404 B encrypted MP4**. The upload was 1.524× the source bytes. Its 109 s duration was 4.54× the original duration, which also affects providers that charge by the minute. The carrier was 1920 × 1080 at 30 fps. Only one H.264 track reached the video providers. The original audio was part of the encrypted payload.

| Path | Delivered media, bytes | Average Mbit/s | Intact rows of 3,270 | Authenticated records of 109 | SHA-256 matched |
| --- | ---: | ---: | ---: | ---: | --- |
| Stream HLS 1080p | 43,266,468 | 3.176 | 3,270 | 109 | Yes |
| Stream HLS 720p | 98,405,463 | 7.222 | 2,663 | 109 | Yes |
| Stream HLS 480p | 49,259,256 | 3.615 | 2 | 0 | No output |
| Stream HLS 360p | 21,907,570 | 1.608 | 0 | 0 | No output |
| Stream HLS 240p | 10,979,173 | 0.806 | 2 | 0 | No output |
| Mux Plus highest static 1080p | 43,435,441 | 3.188 | 3,270 | 109 | Yes |
| Local libx264 1080p simulation | 45,523,460 | 3.341 | 3,270 | 109 | Yes |

HLS counts include init and media responses, excluding playlist, request and HTTP overhead. Actual delivered bitrate uses the 109 s carrier duration. Upload bytes are file bytes. The 720p Stream rendition needed erasure recovery and 424 additional corrected bits. Local Chromium replay of its unmodified fMP4 bytes with synthetic playlists also recovered the original SHA-256. Removing a segment or changing the key prevented playback. The three lower renditions failed in both CLI and browser. A video encoder can inflate bytes and still destroy data. Reject incomplete records before showing any frames.

| Warm Watch page, Chromium 156 | Bytes at first frame | Link to loadeddata | Seek to 19 s |
| --- | ---: | ---: | ---: |
| Signed local byte store | 393,816 | 131 ms | 298 ms |
| Live signed Stream 1080p | 43,266,468 media bytes | 11,845 ms | 63 ms |
| Local simulated Stream 1080p | 45,524,107 with playlists | 10,643 ms | 64 ms |

The signed byte object was 10,535,874 B (+1,848 B, 81 encrypted records). It transferred 1,704,696 B by the seek. Grid first reconstructed the whole movie, so seeking afterward did not require another network read. The Stream recipient decoded audio, advanced playback and cleared the fragment. The browser used a disposable profile with the workspace's existing public trust roots. No TLS checks were disabled. Timings are individual observations on different delivery paths, including local loopback. They are not estimates of mobile startup. Mux was verified with the owner CLI in this comparison.

## Privacy and expiry

| Surface | Anonymous | Signed | Short grant after expiry |
| --- | --- | --- | --- |
| Cloudflare Stream HLS and DASH | 401 | 200 | HLS 401 |
| Stream JPEG and 8-frame GIF | 401 | 200 | Not checked separately |
| Mux static MP4 range | 403 | 206, exact range, CORS exposed | 403 |
| Mux HLS, JPEG and 50-cue storyboard | 403 | 200, storyboard sprite fetched | Not checked separately |

The sampled JPEG and sprite pixels were gray. The GIF had minor palette variation. These checks cover only the sampled previews. The Stream API and tested manifests exposed no separate storyboard track. A separate Cloudflare storyboard endpoint was not verified. The providers still see the carrier, size, timing and access patterns. Revocation cannot erase recovered movies or keys. Nothing here tests protection against an authorized viewer.

## Resuming a second private Stream upload

A 26 s MKV had one video, two AAC tracks, two SubRip tracks, language labels and a title. Its original 11,640,306 B became a 17,819,072 B Grid carrier lasting 121 s. The harness invoked the production tus path directly below the normal 200,000,000 B switch. It dropped the first successful acknowledgement locally, read the remote offset by HEAD and sent only the remaining 1,041,856 B. One reservation was used. The first part was 16,777,216 B. The 47,811,089 B returned 1080p rendition yielded all 3,630 rows, all 121 authenticated records and a byte-identical MKV. This checks an interrupted two-part upload in one process. A 347,320,000 B mock separately exercised the normal switch. Browser codec support for that MKV is outside this restore check.

## Repeat with a dedicated account

Use [the source dependencies](compatibility.md#reproduce-the-combined-checks) and Pillow for preview inspection. No live operation runs during the default offline tests. Keep the work directory outside served locations. Prepare one synthetic source in a clean shell without provider credentials.

```sh
umask 077
PYTHONPATH=tests python -c 'from pathlib import Path; from byte_browser import fixture; fixture(Path("build/private-test"))'
d=build/private-test
python -m destinations grid "$d/input.mp4" --proof "$d/owner.odrg" --out "$d/grid.mp4"
python -m destinations check "$d/grid.mp4" --proof "$d/owner.odrg" --out "$d/local.mp4"
cmp "$d/input.mp4" "$d/local.mp4"
```

Pass only the chosen service's variables to this process through a secret manager. Stream uses `CF_ACCOUNT_ID` and `cf_key`. Mux uses `MUX_TOKEN_ID`, `MUX_TOKEN_SECRET`, `MUX_SIGNING_KEY_ID` and `MUX_SIGNING_PRIVATE_KEY` as PEM or base64 PEM. Mux accepts `--network-env` when the system requires a trusted proxy and CA. The default keeps environment proxies disabled for Mux. Each provider needs its own new receipt. Do not put secrets in commands or logs.

The following operations can incur charges. Run publish once per intended private upload. On interruption, inspect its receipt and recover from the same private job. There is no automatic republish or deletion. Use the ordinary signed-only Mux asset type. Mux's optional [test flag](https://www.mux.com/docs/api-reference/video/assets) watermarks the video and truncates it to ten seconds.

```sh
provider=stream  # or mux
receipt="$d/$provider.odrmreceipt"
python -m destinations publish "$d/grid.mp4" --proof "$d/owner.odrg" \
    --receipt "$receipt" --"$provider"-env --confirm-private-upload
# Wait for this asset's final rendition before readback.
python -m destinations recover --proof "$d/owner.odrg" --receipt "$receipt" \
    --"$provider"-env --out "$d/$provider.mp4"
cmp "$d/input.mp4" "$d/$provider.mp4"
python tests/live_delivery.py --proof "$d/owner.odrg" --receipt "$receipt" \
    --"$provider"-env --privacy --confirm-delivery
# This next step downloads each rendition, including the top one again.
python tests/live_delivery.py --proof "$d/owner.odrg" --receipt "$receipt" \
    --"$provider"-env --renditions --confirm-delivery
```

The tus test is optional. It creates another private Stream asset only in the explicit upload step. Prepare a new directory each time. The receipt cannot restore the short-lived tus URL after the process exits.

```sh
python tests/live_tus.py build/private-tus --prepare
python tests/live_tus.py build/private-tus --confirm-private-upload
python -m destinations recover --stream-env --proof build/private-tus/tus.odrg \
    --receipt build/private-tus/job.odrmreceipt --out build/private-tus/recovered.mkv
cmp build/private-tus/compact.mkv build/private-tus/recovered.mkv
```

See [Stream signing](https://developers.cloudflare.com/stream/viewing-videos/securing-your-stream/), [thumbnails](https://developers.cloudflare.com/stream/viewing-videos/displaying-thumbnails/), [Mux static renditions](https://www.mux.com/docs/guides/enable-static-mp4-renditions) and [Mux signing audiences](https://www.mux.com/docs/guides/secure-video-playback).
