# Safari range and seek experiment

The initial default is **128 KiB per authenticated record**, with a 3 MiB page cache and two concurrent encrypted reads. On this test it produced the fastest included-key start and reached the target within 85 ms of the fastest seek. Smaller records can cost more round trips. Larger ones can help with high bitrate or high-latency links. This is a starting point for testing.

## What ran

On December 15, 2026, a disposable iPhone 17 Pro simulator running iOS 26.5 opened the static player in Mobile Safari from a separate loopback origin. The source was a generated 72-second, 1280 × 720, 24 fps H.264 fast-start MP4 with AAC tone and two WebVTT cues. The MP4 was 31,580,977 bytes. The server delayed successful range responses by 25 ms plus a shared 16 Mbit/s transfer budget. This is a simple latency model. It omits real radio, TLS, congestion and CDN behavior.

The browser test opened both a complete link and a separate-key link. The latter first tried an incorrect key. First-frame time runs from navigation for a complete link or submission of the corrected key for separate delivery. It stops at the first observed playable, visible video with nonzero dimensions. Seek time starts at a jump from near the start to second 67 and stops when seeking ends with a decoded frame. The test waited for playback to progress beyond 67.4 seconds and checked the second cue. Body counts include completed encrypted ranges and repeat reads as observed by the server. They exclude HTTP overhead and unrelated assets.

| Record | Encrypted object with captions | First frame, complete link | Encrypted body at first frame | Seek, complete link | Seek, separate key |
| --- | ---: | ---: | ---: | ---: | ---: |
| 64 KiB | 31,589,353 B | 330 ms | 131,768 B | 1,380 ms | 1,290 ms |
| 128 KiB | 31,585,497 B | 292 ms | 131,752 B | 1,116 ms | 1,116 ms |
| 256 KiB | 31,583,577 B | 367 ms | 262,824 B | 1,251 ms | 1,110 ms |
| 512 KiB | 31,582,617 B | 491 ms | 524,968 B | 1,031 ms | 1,028 ms |
| 1024 KiB | 31,582,137 B | 802 ms | 1,049,256 B | 1,427 ms | 1,427 ms |

[All 20 observations](safari-ranges.csv) include the first three-record cache and the second byte-budgeted cache. With three 128 KiB records the two seeks took 2,966 and 2,785 ms and duplicated about 5.6 MB of range bodies by the end of the seek. The larger window reduced each to 1,116 ms. Each configuration received one trial per link type. Differences of a few milliseconds are not significant.

A fresh verification run at 128 KiB took 303 ms to the first visible frame and 1,114 ms to seek on the included-key path. It skipped a contiguous 27,266,304 bytes even after the seek. This proves random access on that fixture. Native prefetch varies. On unthrottled loopback the earlier 24-second clip could be fully buffered by the seek. A fast connection may transfer much more data before the user seeks.

## Failure and compatibility checks

- Safari rejected expired access, tampered data, a missing initial media record, ignored range requests and blocked CORS. A later record missing at seek time stopped playback. No unverified record reached the media element.
- The original was independently restored and compared byte for byte for each run. Successful normal viewing authenticates only the records actually fetched.
- Safari exposed an enabled audio track, decoded video frames and both timed caption cues. Desktop Chrome reported decoded audio bytes. This test did not measure audible sync, physical device performance, memory pressure from the OS or a real mobile network.
- The pressure flag makes page storage getters fail during the exercise. This is a synthetic storage check. Cache sizing excludes native media buffers, the worker stream, transient decryption buffers and the optional in-memory caption track.
- With service workers explicitly disabled, Chrome authenticated the whole 10.53 MB movie, including the SHA-256 of the playable track, before playing. The fallback is limited to 32 MiB to avoid buffering feature-length movies on small devices. Long movies require the worker.
- The existing desktop round trip through the version 1 Watch reader passed in a fresh headless Chrome profile, including 720p, 360p, 144p, signed HLS simulation, wrong key, expiry, fallback playback and original restore. No Cloudflare requests were made.

## Repeat

Use a dedicated simulator and pass its ID to the test harness. The case list uses the synthetic fixture exclusively. Only the test harness injects the local measurement script, and the public static build excludes it. The harness uses loopback HTTP so a physical phone would need a different deployment.

```sh
for size in 64 128 256 512 1024; do
  python tests/byte_browser.py --simctl "$(xcrun -f simctl)" --simulator "$DEVICE_ID" \
    --seconds 72 --mbps 16 --latency-ms 25 --pressure --require-skip --chunk "$size" \
    --cases included,recipient --report "build/ios-$size.json"
done
python tests/byte_browser.py --simctl "$(xcrun -f simctl)" --simulator "$DEVICE_ID" \
  --seconds 72 --mbps 16 --latency-ms 25 --pressure --require-skip \
  --cases included,recipient,late-loss,tampered,expired,missing,ignored-range,no-cors
```
