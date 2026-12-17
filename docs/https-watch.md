# HTTPS playback and concurrency

The packaged Watch build and the signed object server ran on separate HTTPS origins behind Caddy 2.11.9. The test used 127.0.0.1, Chromium 156 on Linux x86-64 and a short-lived test CA trusted only by the temporary browser profile and test HTTP client. The serving process used the standard `python -m odrm serve` command. No network outside loopback, public hostname or production account was needed.

## What passed

- Signed HEAD returned 200, CORS preflight 204, a signed HTTP/2 range 206 with the exact bytes requested, and a multiple range request 416. The signed server denied an unapproved origin, a missing grant and an expired grant with 403. Responses indicated no storage and no compression. The browser made no observed storage request carrying an Authorization, Cookie or Referer header.
- Watch served just the built site. Requests for the temporary TLS key and viewing key on the web origin returned 404. The CLI restored the original Matroska file, separate playable MP4 and WebVTT track byte for byte. The resulting encrypted object was 19,480,912 bytes in 151 records. Storing both movie tracks accounts for most of that size.
- A preflight viewer tested a 22-second 1280 × 720 H.264/AAC fixture at 30 fps. A small white patch, an 880 Hz tone and a caption begin at second 3. A video-frame callback sampled the patch, a Web Audio analyser with a silent output detected the tone and the text track supplied the active cue. Each marker had to appear within 250 ms of the target, a smoke-test tolerance.
- Each concurrent viewer used a fresh browser context. Alternating viewers opened an included-key link or chose a key file. They reached the separate MP4, played past 0.2 s and sought to second 18, where a second caption was active.

## Measured on 16 December 2026

| Concurrent recipients | Successful starts and seeks | First data, ms | Seek, ms | Encrypted response bytes per viewer through seek |
| ---: | ---: | ---: | ---: | ---: |
| 4 | 4/4 | 407–1,098 | 35–194 | 1,311,539–3,933,299 |
| 8 | 8/8 | 458–1,502 | 110–486 | 1,704,803–2,229,155 |
| 16 | 16/16 | 600–3,421 | 179–581 | 1,704,803–2,229,155 |

Each row is one run. First data measures fragment dispatch on the loaded page to the video element's `loadeddata` event, including automated key selection where used. Seek measures setting `currentTime` to the `seeked` event. Bytes sum observed response Content-Length values, including prefetch. Aborted reads can transfer fewer actual bytes. An earlier 16-context run took 513–2,861 ms for first data and 176–591 ms to seek. Clients and servers shared one machine. The test checks concurrent behavior. It gives no production capacity limit or sustained playback guarantee.

| Preflight for each run | Single-viewer first data, ms | Picture, ms | Tone, ms | Caption, ms |
| ---: | ---: | ---: | ---: | ---: |
| 4 | 153 | 3,010 | 3,010 | 3,011 |
| 8 | 162 | 2,989 | 3,021 | 3,029 |
| 16 | 169 | 3,029 | 3,011 | 3,011 |

The largest marker spread on the media clock was 40 ms. This is a coarse synchronization check based on browser sampling. It does not measure actual speaker or display latency. Check physical phones and the intended network separately.

## Run locally

Use the [development setup](compatibility.md#reproduce-the-combined-checks), Linux NSS `certutil` (Debian package `libnss3-tools`), an H.264-enabled Chromium and the official [Caddy release](https://github.com/caddyserver/caddy/releases/tag/v2.11.9). Verify the downloaded executable before running it. The test does not install a system certificate. The server, browser profile, credentials and synthetic media are disposable.

```sh
python -m pip install 'httpx[http2]'
for readers in 4 8 16; do
  python tests/tls_watch.py --caddy /path/to/caddy --chrome "$CHROME_BIN" --clients "$readers"
done
```

For an external deployment, repeat the checks on the actual HTTPS host. Use a trusted static origin with no injected scripts and disable request URL logging at every proxy. Limit CORS to the exact Watch origin and preserve byte ranges. Review [the sharing boundaries](compatibility.md#what-a-link-does) before distributing any link.
