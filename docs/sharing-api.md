# Grant service API v1

[Installation and operations](sharing.md) · [VEIL byte format](FORMAT.md)

Use a dedicated canonical origin. All operations except public `GET /v1/info` use JSON POST bodies with `Content-Type: application/json` and a required `issuer` field equal to the configured origin. Requests with cookies or query parameters are refused. Never put tokens, keys, invites or proofs in URLs. Disable tracing, redirects and response caching. The static player sends credential-free cross-origin requests. The issuer answers preflights only on device routes. Origin checks are browser safeguards. Possession and policy checks apply even to non-browser clients.

## Owner API

Use `Authorization: Bearer <owner credential>` only from the loopback Admin backend to the exact issuer. An optional reader credential has access only to `status`. Browser-origin requests to owner routes are rejected. Paths below are relative to `/v1/admin/`.

| Operation | Additional JSON fields | Result |
| --- | --- | --- |
| `status` | None | Version, issuer, management permission (`canManage`), server time, assets, collections, members, grants, scope, invites, devices and latest 100 audit events |
| `asset` | `name`, `key`, optional `link` | Register a fresh or existing ODRK2 key under its public object ID. Duplicate IDs fail |
| `locator` | `id`, `link` | Replace the attached separate-key Watch link or clear it with an empty string |
| `disable` | `id` | Deny future issuance for that asset |
| `collection` | `name` | Create an empty group |
| `add`, `remove` | `collection`, `asset` | Edit membership. Only live grants follow changes |
| `grant` | `name`, exactly one of `asset` or `collection`, optional `expires`, optional boolean `live` | Freeze membership by default. Only collections accept live mode |
| `invite` | Grant `id`, optional integer `ttl` in seconds (60–604800) | Return invite ID, effective expiry and one-time code in this response only |
| `cancel` | Invite `id` | Cancel an unredeemed invite |
| `revoke` | Grant `id` | Revoke the grant and cancel outstanding invites |
| `pair` | `origin`, `item`, `asset`, `durationMs` | Add an immutable Direct Play association to a linked, active asset |
| `unpair` | Association `id` | Remove a single item association for future paired opens |
| `disconnect` | Device `id` | Revoke one enrolled credential |

Mutations return an `id`. IDs are 32 lowercase hexadecimal characters. Dates are Unix seconds. Labels must be printable and 1–80 characters. URL, invite and key formats and runs of 43 or more base64url characters are rejected to reduce accidental credential exposure. Scopes are immutable except for live collection membership. An inactive asset overrides both scope types. Empty collections cannot be granted. Invites are bearer secrets until redeemed. Store only their SHA-256 digest and erase it on consumption or cancellation. A read-only status response contains public references and labels. It excludes cryptographic keys, invite digests, codes and attached URLs.

## Device API

Device routes live under `/v1/device/`. A client must trust the exact issuer before sending any request. Neither the document origin on a media page nor a detected ID, watch fragment or link can add an issuer. All binary values use unpadded base64url. Signed messages are UTF-8 JSON arrays with compact separators and restricted ASCII fields. Version and operation provide separate signing contexts.

1. **enroll** takes `token`, `signing`, `wrapping`, `signature`. The private code has the form `VEIL1 <issuer> <token>`. Admin represents this as `veil://grant/v1#<percent-encoded-issuer>!<token>` for direct paste in an installed extension or trusted Watch build. No system protocol registration is required. Keep this paste-only value out of web links and logs. Generate an independent Ed25519 signing key pair and a 3072-bit RSA-OAEP pair with exponent 65537 and SHA-256 in the player. Send the raw Ed25519 public key, DER SPKI wrapping public key and a signature over `["VEIL/1",issuer,"enroll",token,signing,wrapping]`. The transaction checks expiry and grant state, verifies the signature, binds both public keys, consumes the invite and returns `id` and `grant`. An enabled direct video with an attached locator also returns the nonsecret `asset` ID. A collection returns no membership. Store the device reference, optional public ID and non-exportable private keys locally. Signed links and content keys require a fresh proof. An interrupted enrollment may require a new code.
2. **challenge** takes `device` and `asset`. An eligible pair receives a random 32-byte `nonce`, valid for 60 seconds. At most 16 unexpired challenges may be outstanding per enrollment.
3. **issue** takes `device`, `asset`, `nonce` and the Ed25519 `signature` over `["VEIL/1",issuer,"issue",device,asset,nonce]`. The service acquires the write transaction before checking time, rechecks all policy, verifies the proof and consumes the exact pending nonce. It opens one AES-GCM envelope using authenticated issuer and asset context, wraps that one 256-bit key to the registered RSA public key using OAEP and MGF1 with SHA-256 and the signed message as the OAEP label, and returns `wrapped` plus the optional attached `link`. Clients validate its store origin and ID and unwrap directly to a non-exportable AES-GCM decrypt key for the session. A lost response requires a fresh challenge.

The wrapping key is distinct from the signing key. All private operations use [Web Crypto](https://www.w3.org/TR/WebCryptoAPI/) or [cryptography](https://cryptography.io/en/latest/hazmat/primitives/asymmetric/rsa/). At rest, [AES-GCM](https://cryptography.io/en/latest/hazmat/primitives/aead/) uses a fresh 12-byte nonce per write and separate key and link contexts. There is no endpoint for exporting plaintext keys. A compromised issuer, replacement player, authorized recipient or compromised device remains a trusted-party failure.

HTTP 400 denotes malformed requests, 401 missing authentication, 403 a policy, credential, origin, issuer, invite or proof rejection, 404 an unknown operation, 409 a state conflict, 413 an oversized body, 429 capacity or rate limiting, and 503 unavailable processing. Reject expired, unknown, consumed and cancelled invites uniformly. Never automatically resubmit a failed mutation after a timeout. Reload status first. An offline service cannot grant new playback.

## Optional direct publication contract

The issuer migration appends table `jellyfin_items` at schema version 4. Owner status includes `jellyfin` rows with an association ID, exact canonical origin, public library item, asset and integer duration in milliseconds. The pair (origin, item) is unique. Each video’s publication list must fit the recipient enrollment message. Link or video keys never go into these rows. Use a disposable database for review. Preserve backups before adopting any schema change.

1. A trusted extension can POST `{issuer,digest}` to `/v1/device/libraries` with the unpadded base64url SHA-256 of the UTF-8 invite token text. The service returns only a sorted array named `origins` for current direct publications. It checks invite validity without consuming it. A collection returns an empty list. This digest identifies an invite to the issuer and must stay out of logs.
2. With consent, the normal `enroll` body includes `jellyfin` set to `direct-v1` and the approved `origins`. A changed set causes an atomic conflict and leaves the invite unused. The normal response gains an optional `jellyfin` array of `{origin,item,asset,durationMs}`. No existing enrollment fields need to change. A simple Watch client can still use the ordinary enrollment flow.
3. For a paired open the usual `issue` request includes `jellyfin` containing exactly `{origin,item,durationMs}`. Append `"jellyfin-direct-v1",origin,item,durationMs` to the existing JSON proof array after the nonce. The same bytes form the RSA-OAEP label. The issuer checks direct grant eligibility and the exact current item binding inside the issuance transaction. Standard unpaired opens retain their original proof. Pairing removal does not revoke a direct standalone credential.
4. The browser rejects page declarations for enrolled library origins. Its HTML media check only matches a single visible non-DRM stock Direct Play video and a trusted item with presentation duration within 125 ms. It revalidates at authorization, staging and placement. A changed source, dropped permission or closed port removes the private view.

## Standard HTTPS invitations

An authenticated owner can add `"standard": true` to the existing invite operation. In addition to the legacy response, `standard` carries `veil://grant/v2#<descriptor>!<token>`. The base descriptor is unpadded base64url of compact JSON with the three fields `issuer`, `store` and `origins` in that order. The issuer derives the store from sealed locators belonging to the grant. The base deployment requires one eligible storage origin and a sorted list of distinct HTTPS library origins. The invitation includes no item IDs, credentials for media reads, signed locators or content keys. Both formats refer to the same one-time token.

The standard client parses the descriptor locally without an issuer lookup. After explicit approval it sends the usual proof and public keys, `jellyfin: "direct-v1"`, the approved `origins` and the exact `deployment` object on enrollment. The service checks the current deployment in the same transaction and returns it alongside approved item bindings. A conflict rolls back token consumption. The device stores the approved binding locally. A changed storage origin on a later response is rejected before any read. The legacy enrollment and issue messages remain available. See [standard extension trust and privacy](standard-extension.md#trust-and-privacy).

### Visible-frame invitations

Schema version 5 adds nullable `invites.frame_origins`. Existing invitations retain their original scope and devices need no migration to continue using their old paths. Upgrade the issuer before offering this option. Only a new invitation carries consent for visible-frame playback.

For one eligible, individual video, an owner can supply `"standard": true` and `"frames": ["https://library.example", "https://video.example"]` to `invite`. The v2 descriptor appends `frames` to the existing three fields. Use distinct canonical HTTPS origins sorted in ASCII order. Omit paths, user information, query strings, fragments and the issuer itself. Site names receive the same validation. A frame invitation requires its matching v2 descriptor at enrollment. The serialized v2 descriptor must fit its 10,000-character encoded field. Both the enrollment request and the compact JSON reply must fit 16,384 bytes each. The issuer refuses an oversized deployment before issuing a standard invitation and rechecks the actual reply before committing enrollment. The same approved site may support both transports. If the item has no locator, an individual frames invitation with no library pairs may have `"store": null`. A direct-only invitation requires no browser permission for a separate store.

The issuer compares the exact descriptor in the one-use enrollment transaction against the persisted scope and the current grant and storage configuration. The returned individual `asset` can be matched locally. A frame header cannot add an origin or choose an issuer. A changed descriptor, ineligible video or replay cannot enroll.

For a matching frame session the extension requests an ordinary one-use challenge, then sends `"transport": "frames-v1"` on `issue` without a `jellyfin` field. The Ed25519 proof message and RSA-OAEP label use the existing compact UTF-8 JSON context with `"frames-v1"` appended after the nonce. Device, signed purpose, invitation scope, challenge, asset and grant are checked transactionally. The only result field is `wrapped`. No locator or media-site address is needed on this path. The origin list constrains extension behavior. It cannot constrain a recipient who already saved the key or plaintext.

## Validation

For the HTTPS proxy test, put Nginx with TLS support and OpenSSL on PATH. It uses temporary certificates and private loopback ports. From the source root after setup, install Selenium and place matching ChromeDriver and geckodriver binaries on PATH. Use Chrome for Testing with unpacked extension support and a current Firefox. The harness creates isolated profiles and temporary synthetic content. Firefox toolbar inspection uses privileged automation only inside its disposable test profile.

```sh
python -m pip install selenium==4.55.0
python tests/sharing.py -v
python tests/owner_console.py
python tests/desktop_local.py
python tests/byte_checks.py
python integrations/browser-extension/smoke.py --node-only
export MOZ_NO_REMOTE=1
python tests/sharing_browser.py --chrome "$CHROME" --firefox "$FIREFOX"
python grid/build.py
python tests/sharing_export.py --chrome "$CHROME" --firefox "$FIREFOX" --transcode --two-origins
python integrations/browser-extension/discovery_browser.py --chrome "$CHROME" --firefox "$FIREFOX"
```

Set `CHROME` and `FIREFOX` to the browser executable paths. Add `--desktop` to the sharing browser check on macOS with the verified codec kit to launch `Start VEIL.command`. Both paths open the owner page, embedded Admin, independently built Watch, installed extension, signed store and actual issuer CLI. Validate successful enrollment, failed reuse, authenticated seek, caption and decoded audio, offline behavior, restart, live policy changes, denial before additional authenticated reads and preserved manual playback.

For the one-link Admin and two-library checks, follow [Reproduce the stock checks](../integrations/browser-extension/README.md#reproduce-the-stock-checks). Run them separately from the walkthrough. The paired package pins the issuer and store before the test creates any library, while the generic two-origin publisher example above configures its known origins at build time.

### Disposable HTTPS deployment

Use a local Docker engine with Compose, nginx with TLS, OpenSSL 3, NSS `certutil`, Firefox, geckodriver, Selenium, FFmpeg, and the dependencies above. Run from the source root after building Grid. On Linux install `libnss3-tools` for `certutil`. Set the browser binaries as above. The default uses Firefox for Admin, Watch and the recipient extension. Adding `--chrome` selects Chrome for both recipient clients with independent, temporary NSS trust directories.

```sh
python tests/sharing_deployment.py --firefox "$FIREFOX"
# Linux with Chrome for Testing and chromedriver
python tests/sharing_deployment.py --firefox "$FIREFOX" --chrome "$CHROME"
```

The check builds a private Compose project, initializes a signer and an issuer, upgrades a disposable schema 1 fixture, and runs Admin with a direct TLS listener. A temporary CA is trusted only by the test clients. The test encrypts a synthetic video with WebVTT through Admin and verifies its downloaded MP4, device enrollment, replay refusal, issuer outage, key rotation, restart, two publisher origins, seek, decoded audio, caption display, live revocation and quarantined restore. It checks both clean and enrolled profiles at the same URLs and rectangles. The two test publishers serve the same encrypted export with first-party asset metadata and different layouts. These checks use development packages configured for the test origins. They do not demonstrate a universal extension or any third-party platform.

Run on a local engine with a shared build directory and the same non-root UID as the owner. Use a separate test machine or CI runner if other local services could conflict. The test removes its own project and temporary data on normal exit. After an abrupt interruption identify the exact project printed at startup before removing any resources.

## Encrypted MP4 carrier for ODRB

Admin can append an optional UTF-8 WebVTT file to its local video upload. `X-Veil-Caption-Bytes` gives the trailing byte count, up to 4 MiB. The service encrypts it as a standard separate VTT track after the MP4. The default single-layer carrier uses 24 data rows of 4,038 bytes and two repair rows per group. The exported MP4 has no clear audio. Original audio stays inside the encrypted MP4 track.

With `X-Veil-Carrier: 2`, the opt-in second Grid layer duplicates the same ODRB envelope in 438-byte rows with ten repair frames per group. The group count uses this lower-capacity layer. At full resolution the 4,038-byte rows can finish earlier. Each path deduplicates rows, validates the finite envelope, and passes only authenticated records to playback. Repair checks never replace ODRB authentication. The option requires Grid. Plan for the additional groups, storage space and playback time. Short untimed exports repeat complete cycles.

Optional `X-Veil-Playback-Ms` matches a custom player clock to the positive duration measured in Admin. The Grid muxer preserves the full first pass and repeats a prefix as needed. Timestamps must fit the 90 kHz clock. A dense export can demand more frames per second than a host delivers. Verify the uploaded rendition or reduce the source bitrate.

The concatenated data rows contain eight ASCII bytes `VEILGB01`, an unsigned 64-bit big-endian ODRB length, that many exact ODRB bytes and zero padding through the last group. The first data row starts with that envelope at payload offset 0. The ODRB prefix starts at offset 16 and its 16-byte public object ID at offset 24. For a single layer count groups as the ceiling of (16 + length) / 96912. For two layers use the ceiling of (16 + length) / 10512. Validate packet CRC and repair, the envelope, bounds, prefix, expected ID and padding. Only the existing ODRB authentication and track digest checks authorize recovered content. The ID is public routing information. It cannot authenticate a carrier or supply an issuer.

A service that re-encodes or strips media may destroy this payload or remove browser access to its metadata. A successful local transcode is evidence only for that exact encoding. The visible-frame reader works only with pixels the browser exposes during ordinary viewing. Check the original watch page for each hosted rendition.
