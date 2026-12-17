# Local encoder and static Watch

The [desktop launcher](admin.md#built-in-local-playback) starts the signed store and Watch automatically. This guide covers the independent CLI and static player. No Cloudflare account is needed for either local path.

## First run

Use Python 3.10 or newer and Node with npm. From the checkout, create the owner environment and build the standalone site. Run the commands in the same shell. The video stays on this computer.

```sh
umask 077
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
npm ci --ignore-scripts --no-audit --no-fund
python viewer/build.py build/watch
mkdir -p build/demo/private build/demo/objects
odrm init-signer --out build/demo/private/signing
odrm encode /path/to/video.mp4 --store build/demo/objects --key-out build/demo/private/movie.odrk
odrm share --key build/demo/private/movie.odrk --signing-key build/demo/private/signing \
    --watch http://127.0.0.1:8787 --out build/demo/private/watch.link
odrm serve --store build/demo/objects --signing-key build/demo/private/signing --viewer build/watch
```

Open **http://127.0.0.1:8787/** on the same machine. Paste the contents of `watch.link` and select the key file when prompted. Stop the local server with Control+C. The default read grant expires after one hour. Create a new link with a new output filename to renew. To restore the full original in a second terminal, replace `OBJECT_ID` with the random ID printed by encode.

```sh
.venv/bin/odrm restore build/demo/objects/OBJECT_ID.odrb \
    --key build/demo/private/movie.odrk --out build/demo/original.mp4
cmp /path/to/video.mp4 build/demo/original.mp4
```

- Original files are always stored byte for byte. Browser playback requires native codec support. An H.264/AAC MP4 with a front-loaded movie index starts quickly. For other media, optionally add `--playback compatible.mp4` to encrypt a separate copy alongside the original. Its size adds to storage. Watch uses it for playback. Restore still selects the exact original by default.
- Add `--captions subtitle.vtt` to encrypt one UTF-8 WebVTT track. Watch authenticates and checks its SHA-256 before enabling it. The in-memory caption budget is 4 MiB. Original embedded streams remain intact. Use `restore --track vtt` or `--track play` to check optional tracks separately.
- Send the link and key by different channels. For a self-contained bearer link, explicitly add `--include-key` to share. Anyone with that complete link may decrypt and keep the movie. Use a private folder on a local filesystem that supports hard links, restrict ACLs and keep offline backups. The raw ODRK2 file is the decryption key. Losing it can permanently lose access. This command never overwrites an existing output.
- The signing file is a different secret, used to authorize ciphertext reads. Keep it on the HTTP service and owner side. Keep all owner files outside the object directory and public site. Treat signed URLs as sensitive. Disable URL, query and request body logging at reverse proxies. Only send the object file to storage.

## Two independent services

`viewer/build.py` copies an allowlist of static files. Deploy only its output at the root of a dedicated HTTPS origin. Never deploy the source checkout or owner directory. Set `Content-Type: text/javascript` for JS and MJS. Serve `/playback-worker.js` without redirects or aggressive caching. Set `Content-Security-Policy: frame-ancestors 'none'` on the host. Keep the built page's policy intact. The page loads its scripts, fonts and worker from its own origin. No third-party script host, analytics, account, runtime secrets or owner API is needed. A malicious or compromised player host can still capture keys. Review and pin the static bundle before trusting it.

For separate origins, build with `python viewer/build.py build/watch --storage-origin https://media.example.org`. Serve the output on `https://watch.example.org`. Run `odrm serve` without `--viewer` behind a TLS reverse proxy, passing `--watch https://watch.example.org`. Share with that same `--watch` plus `--storage https://media.example.org`. Keep direct backend access private. The supplied HTTP server is a small reference service with no write API. Use a production gateway with connection limits and log redaction for multi-user deployment.

The browser requests exact single byte ranges with no cookies, authorization headers, redirects or referrer. The store must allow the exact Watch origin and GET, HEAD and Range. Return 206, an accurate Content-Length and Content-Range, and expose Content-Range to CORS. Disable compression or transformations for these objects. A 200 full response to a partial request fails. The service worker sends authenticated bytes to the browser's native media element. Only a random, tab-scoped route and the requested bytes reach that worker. Plaintext, links and keys are never written to Cache Storage, IndexedDB or localStorage by this player. Browser internals, temporary files, clipboard and OS memory management are outside this promise.

Each store request checks the signature and expiry. A grant can expire during playback and seeking. Previously obtained data, buffered content, keys and copies cannot be remotely erased. The format protects confidentiality and integrity against storage operators. It cannot prevent copying by a legitimate recipient. An observer can estimate size, timing, network addresses and access patterns.

## ODRB v2 wire contract

All integers are big endian. Each new immutable object gets a cryptographically random 16-byte ID and an independent random 32-byte AES key. Never supply an existing key to encode. Re-encoding generates both anew.

| Offset | Bytes | Meaning |
| --- | ---: | --- |
| 0 | 24 | ASCII ODRB, version byte 2, three zero bytes and object ID |
| 24 | 528 | AES-256-GCM-encrypted manifest, including 16-byte tag |
| 552 | variable | Encrypted track records in manifest order, each with its own 16-byte tag |

The authenticated manifest is UTF-8 JSON padded on the right with ASCII spaces to 512 bytes. It contains `chunk` in bytes and ordered `tracks`. Each track has `kind`, `mime`, plaintext `size` and lowercase hex `sha256`. Original comes first. Optional tracks are play and vtt. Each track starts a new record. Its last record carries only remaining data. Record sizes supported in KiB are 64, 128, 256, 512 and 1024. A record's AES-GCM nonce is eight zero bytes followed by its 32-bit sequence. Additional authenticated data is the complete 24-byte prefix followed by the same four sequence bytes. Sequence 0 is the manifest. Data records start at 1 and never restart across tracks. The object cannot exceed 2³²−1 data records. Header and tags cost exactly 552 + 16 × record count bytes. A stored compatibility copy or caption track adds its own plaintext length and record tags.

`ODRK2.<id>.<key>` uses 32 lowercase hexadecimal ID characters and unpadded base64url key bytes. A v2 link is `https://watch.example.org/#odrm=<base64url>` with unpadded base64url JSON containing `v: 2`, `id`, `url`, and optionally `key` as an ODRK2 string. The fragment is encoded in cleartext. The host receives the path only. The page clears the fragment before loading the reader. The authorized media host receives only its signed URL. Watch checks the deployment allowlist and ID before fetching. The local HTTP read grant is HMAC-SHA256 over the UTF-8 string `ODRB2 read\n<ID>\n<expiry-in-Unix-seconds>`, using a separate random 32-byte signing secret. Its unpadded base64url signature authorizes only that object and expiry.

Legacy v1 `#watch=` links continue through the existing ODC2–5 receiver. Desktop key backups, encrypted movie files and Cloudflare connection backups have distinct formats. ODRK2 files are for this new path only. This version is experimental and has not received an independent security audit.

## Verification

See [the iOS measurements and limits](safari-ranges.md) for the 128 KiB default and the difference between playback verification and a whole-original restore.

```sh
python tests/byte_checks.py -v
python -m pip install playwright
python tests/byte_browser.py --chrome /path/to/chrome --report build/byte-browser.json
python tests/byte_browser.py --simulator BOOTED_DISPOSABLE_ID --simctl /path/to/simctl
```

The browser suite additionally needs FFmpeg with libx264, the locked npm dependencies and either Chrome or an existing disposable booted iOS Simulator. It generates all media, links, keys and a local measurement script in temporary test infrastructure. The production static build contains none of those test endpoints. The test counts successful encrypted response body ranges requested at each milestone. Native media buffering, plaintext size and total bytes across the network are distinct. An exact restore validates the complete original independently from any playback test.
