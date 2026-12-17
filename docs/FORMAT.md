# ODRB v2 wire contract

All integers are big endian. Each new immutable object gets a cryptographically random 16-byte ID and an independent random 32-byte AES key. Never supply an existing key to encode. Re-encoding generates both anew.

| Offset | Bytes | Meaning |
| --- | ---: | --- |
| 0 | 24 | ASCII ODRB, version byte 2, three zero bytes and object ID |
| 24 | 528 | AES-256-GCM-encrypted manifest, including 16-byte tag |
| 552 | variable | Encrypted track records in manifest order, each with its own 16-byte tag |

The authenticated manifest is UTF-8 JSON padded on the right with ASCII spaces to 512 bytes. It contains `chunk` in bytes and ordered `tracks`. Each track has `kind`, `mime`, plaintext `size` and lowercase hex `sha256`. Original comes first. Optional tracks are play and vtt. Each track starts a new record. Its last record carries only remaining data. Record sizes supported in KiB are 64, 128, 256, 512 and 1024. A record's AES-GCM nonce is eight zero bytes followed by its 32-bit sequence. Additional authenticated data is the complete 24-byte prefix followed by the same four sequence bytes. Sequence 0 is the manifest. Data records start at 1 and never restart across tracks. The object cannot exceed 2³²−1 data records. Header and tags cost exactly 552 + 16 × record count bytes. A stored compatibility copy or caption track adds its own plaintext length and record tags.

`ODRK2.<id>.<key>` uses 32 lowercase hexadecimal ID characters and unpadded base64url key bytes. A v2 link is `https://watch.example.org/#odrm=<base64url>` with unpadded base64url JSON containing `v: 2`, `id`, `url`, and optionally `key` as an ODRK2 string. The fragment is encoded in cleartext. The host receives the path only. The page clears the fragment before loading the reader. The authorized media host receives only its signed URL. Watch checks the deployment allowlist and ID before fetching. The local HTTP read grant is HMAC-SHA256 over the UTF-8 string `ODRB2 read\n<ID>\n<expiry-in-Unix-seconds>`, using a separate random 32-byte signing secret. Its unpadded base64url signature authorizes only that object and expiry.

Video carrier links are separate from ODRB. VEIL 6.2 Watch continues to read legacy ODC2–5 carriers with their fixed six-repair-frame cadence. New ODC6/7 carriers specify 0–10 repair frames and authenticate that count; old Watch cannot decode them. Desktop key backups, encrypted movie files and Cloudflare connection backups have distinct formats. ODRK2 files are for this new path only. This version is experimental and has not received an independent security audit.
