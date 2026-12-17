# Watch on two Safari runtimes

**Use the byte store for fast start and seeking.** It can authenticate a small part of the file, then skip ahead. The optional Mux Grid reader reconstructed the whole movie before playback on both simulators. A quick seek after that wait says little about startup.

These are individual local runs on an Apple Silicon Mac. Safari ran in disposable iPhone 17 Pro (iOS 26.5) and iPhone Air (iOS 27.0) simulators. The test inputs were generated H.264/AAC clips. No personal files or live account credentials were used. Results on a phone, over cellular, or under OS memory pressure may differ.

## Byte store

Watch fetched 128 KiB encrypted records from a separate signed loopback origin. The 72 s run used a 16 Mbit/s aggregate cap and 25 ms response delay. The 180 s run used 12 Mbit/s and 50 ms. The fixtures grew from 31,580,977 to 31,585,497 bytes and from 78,963,347 to 78,973,659 bytes, including encrypted captions. A separate restore matched every source byte for both clips.

| iOS | Clip | Key | First visible (ms) | Body bytes at first frame | Seek (ms) | Largest skipped span after seek (bytes) |
| --- | ---: | --- | ---: | ---: | ---: | ---: |
| 26.5 | 72 s | Included | 2,201 | 262,840 | 1,109 | 27,135,216 |
| 26.5 | 72 s | Separate | 244 | 132,304 | 1,283 | 27,397,392 |
| 27.0 | 72 s | Included | 1,438 | 1,180,456 | 546 | 27,135,216 |
| 27.0 | 72 s | Separate | 845 | 918,832 | 626 | 27,397,392 |
| 26.5 | 180 s | Included | 616 | 262,840 | 1,503 | 74,851,248 |
| 26.5 | 180 s | Separate | 537 | 263,392 | 1,546 | 74,851,248 |
| 27.0 | 180 s | Included | 1,070 | 656,104 | 672 | 75,244,512 |
| 27.0 | 180 s | Separate | 954 | 656,656 | 670 | 75,244,512 |

Included-key timing starts at page navigation. Separate-key timing starts with the correct key after a rejected wrong key. The latter runs can reuse a warm worker. They exclude typing time. Seek targets were 67 and 175 seconds. The harness counts completed range bodies, including repeats, without protocol overhead. In all positive cases the player advanced with an enabled audio track and the correct first and second caption cues.

Both runtimes rejected missing and tampered data, expired access, ignored ranges and blocked CORS. A missing record encountered after playback began stopped playback and hid the video. The longer run repeated both key flows and that late failure. The pressure switch disables page access to local storage, session storage and IndexedDB during the exercise. It does not exhaust RAM or measure system eviction. On the first boot of the iOS 27 simulator, Safari initially failed to reach the loopback site. After restarting that disposable device and verifying page reachability, both runs passed.

## Grid MP4 reader

The test build enables the Mux reader. A test-only fetch shim maps one synthetic signed-URL shape to a second loopback origin serving a generated Grid carrier. The test confines the worker's network access to loopback. The normal validation, range requests, MP4 parser, WebCodecs decoder and authenticated reconstruction still run. See [the separate live Mux checks](mux-watch.md) for actual CDN responses on desktop Chromium.

| iOS | Source | Grid bytes | Ranges | Visible after (ms) | Seek after recovery (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 26.5 | 9 s / 3,945,928 B | 6,040,952 | 2 | 6,380 | 155 |
| 27.0 | 9 s / 3,945,928 B | 6,040,945 | 2 | 12,644 | 182 |
| 26.5 | 24 s / 10,530,487 B | 16,053,027 | 4 | 17,949 | 153 |
| 27.0 | 24 s / 10,530,487 B | 16,053,281 | 4 | 28,840 | 152 |

The final repeat passed all six 9 s cases and the 24 s positive case on each simulator. The 24 s repeat took 11,396 ms on iOS 26.5 and 23,710 ms on iOS 27.0, then 155 ms to seek on both. This variability is a reason to measure on the intended hardware. The same scenarios passed in desktop Chromium.

Each success covered every carrier byte in ranges of up to 4 MiB. The instrumented recipient hashed the reconstructed Blob and compared it with the original SHA-256. Both runtimes played and sought to 7 or 19 seconds. New encryption randomness changes carrier size slightly. Both 9 s suites rejected a wrong key, pre-expired link, access denial after the first range, ignored ranges and missing CORS. No negative case produced a movie Blob. Only synthetic tests install these probes. Safari reported an enabled audio track during muted playback. These measurements cannot establish audible synchronization or live Mux behavior on a physical device.

## Physical iPhone field check

A separate, manual check used Safari on a physical iPhone running a development iOS build over Wi-Fi. A private HTTPS test page loaded the 5.3.0 Watch scripts with an included key, a 65-second synthetic 1280 × 720 H.264/AAC clip, WebVTT, and a timed square and tone every two seconds. Only the synthetic media route used same-origin preview authentication. This run exercised the browser player separately from provider CORS and signed R2 or Stream delivery.

- The first run displayed a picture in 2,172 ms, used the range worker, unmuted and showed the first caption. The report sampled 108 partial reads and 13.90 MB after playback had already begun. This is a cumulative count.
- A follow-up confirmed a manual jump to 54 seconds and audible alignment of the tone with the square. There was no measured seek time or independent audio-offset measurement. Playback remained paused during an app switch.
- Separate-key entry on hardware, post-switch resumption, a confirmed late caption, low storage, memory pressure, cellular service and provider-specific playback remain unverified. The two simulator runs above remain independent measurements.

## Reproduce

Install [development dependencies](compatibility.md#reproduce-the-combined-checks), build Grid and boot a disposable simulator with Safari. Set `DEVICE_ID` to its identifier. Use an isolated simulator set with its own `simctl` wrapper when necessary.

```sh
SC="$(xcrun -f simctl)"
python tests/byte_browser.py --simctl "$SC" --simulator "$DEVICE_ID" \
  --seconds 72 --mbps 16 --latency-ms 25 --pressure --require-skip \
  --cases included,recipient,late-loss,tampered,expired,missing,ignored-range,no-cors
python tests/byte_browser.py --simctl "$SC" --simulator "$DEVICE_ID" \
  --seconds 180 --mbps 12 --latency-ms 50 --pressure --require-skip \
  --cases included,recipient,late-loss
python tests/mux_mobile.py --simctl "$SC" --simulator "$DEVICE_ID"
python tests/mux_mobile.py --simctl "$SC" --simulator "$DEVICE_ID" --seconds 24 --cases good
```

For a desktop check, replace the simulator arguments with `--chrome "$CHROME_BIN"`. Reports are optional via `--report` and contain only test outcomes and measurements. The temporary server delivers the synthetic test link directly to the disposable browser so it stays out of command arguments.
