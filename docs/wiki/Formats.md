[VEIL](README.md)  /  **Reference**  /  6.1.0

## Identify the file before opening it

A desktop archive, an object for range playback and an ordinary-looking carrier MP4 use different readers. **Keep private files outside any served directory.**

| File or link | Contents | Open with |
| --- | --- | --- |
| `.odrm` | Desktop encrypted movie, possibly with deliberately clear companion sound | Desktop **Settings → Movie keys → Open encrypted movie** |
| Owner `.odrmkey` | Passphrase-protected movie key backup | Desktop **Import backup**. Never send this to a viewer. |
| Viewing `.odrmkey` | Sealed rendition key and metadata bound to one exact signed URL | Desktop **Import key**, then **Open stream** with the matching URL |
| `.odrb` | Encrypted object with original and optional playback or WebVTT tracks | `odrm restore` or a signed URL through Watch |
| `.odrk` | Raw ODRK2 viewing key and object ID | Watch file prompt or owner CLI. Anyone with this key and object can decrypt it. |
| `.link` | Complete URL, possibly including the key | Trusted Watch page or, for a carrier-only grant, the media player specified by the sender |
| `.mp4` carrier or signed HLS | Encrypted payload represented as video, sometimes with clear audio | A normal player shows blocks. Watch needs recovery metadata and a key. |
| `.odrg` | Private owner proof containing the decryption material and digests | `python -m destinations check` or `recover` |
| `.odrmreceipt` | Remote job reference associated with one carrier and destination | `python -m destinations recover` with the proof and matching account |
| `.odrmstream`, `.odrmprofile` | Sealed Stream connection or Admin profile | Settings, Admin or compatible interactive CLI |
| `.odrmcredentials` | Plaintext provider settings | Secure owner process only. Restrict permissions to the owner. |
| `.odrmjob` | Submission with local file identity and event details | The configured POSIX worker |
| `.odrmindex` | Private export locating completed objects and their keys | Owner for recovery and [backup verification](Jobs.md) |

### Three recovery paths

**Desktop archives** · ODR4 saves verified encrypted carrier records with an authenticated encrypted header. ODR5 supports direct file encryption and separate clear audio. It uses a fresh salt, HKDF-derived archive key, authenticated manifest and 4 MiB AES-GCM chunks. Verify all records before playback. See [First movie](First-movie.md).

**Video carriers** · Grid and Classic use the same record reader. Older ODC2 and ODC3 data remain readable. ODC4 and ODC5 support longer single and dual layers. New ODC6 and ODC7 carriers carry an authenticated repair-frame count; upgrade Watch before opening them. The video channel can introduce errors. The decoder corrects what it can, then verifies every required authenticated record and the selected movie digest. V1 `#watch=` links carry receiver metadata. See [Grid provider CLI](Provider-CLI.md).

**Byte-preserving storage** · ODRB v2 uses a fresh 16-byte object ID and a fresh 32-byte key per immutable object. The 24-byte prefix and 528-byte sealed manifest precede the data. Each encrypted record adds a 16-byte authentication tag. Each track starts a new record. The default record size is 128 KiB.

```text
object bytes = sum of plaintext track lengths + 552 + 16 × data record count
```

For a single 10,534,026-byte file, 81 records add 1,848 bytes. Optional tracks add their full length and their own tags. Each read authenticates the requested records. A complete restore checks the selected track’s SHA-256 separately.

V2 `#odrm=` links carry the version, object ID, signed URL and possibly the ODRK2 viewing key. The fragment is encoded in cleartext. A separate service signer lets the host validate read requests without the movie key.

### Pick a compatible input

The desktop can preview common MP4, MOV, MKV, WebM, AVI, WMV, MPEG, Ogg, FLV and MXF files subject to the bundled decoders. Use a local, authorized, unprotected file. A browser’s ability to play the decrypted result is a separate requirement. For range playback, keep the original and add a front-indexed H.264/AAC copy plus UTF-8 WebVTT when needed. See [the playback-copy example](Encode-and-restore.md#add-an-optional-playback-copy).

[ODRB v2 specification](../byte-watch.md#odrb-v2-wire-contract) · [Grid transport](../../grid/README.md) · [Desktop formats](../../README.md)

### What the squares mean

A whole-movie carrier represents each bit as an 8 × 8 patch at one of two gray levels. Compact combines a fine grid with a coarser fallback and uses four levels. The patterns carry encrypted bytes, so most symbols do not repeat predictably. Grid saves space by expressing the known block geometry directly in H.264. Each group contains 24 data frames and 0–10 repair frames (default 2) at 30 frames per second. Existing ODC2–5 carriers keep six repair frames. A provider can still alter enough cells to make a layer unrecoverable. See the [wire layout](../../grid/README.md#wire-format) and [Quality and size](Quality-and-size.md).

---

[← Troubleshooting](Troubleshooting.md)  ·  [All guides](README.md)  ·  [Build and verify →](Contributing.md)
