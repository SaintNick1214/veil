[VEIL](README.md)  /  **Reference**  /  6.1.0

## Decide who can read the movie

VEIL encrypts the selected movie before it goes to storage. A storage operator can know the format, obtain the carrier and compare it with a known clip. Confidentiality depends on strong independent keys, correct nonce handling and trusted endpoints. The visible blocks are a transport encoding. **An authorized viewer can keep a copy.** This software has not had an independent security audit.

| Role | Give access to | Keep separate |
| --- | --- | --- |
| Owner | Original, backups, encryption and recovery tools, scoped provider credentials | Public web roots, shared browser profiles and untrusted extensions |
| Storage | Encrypted objects or carrier, signed read requests | Movie keys, provider admin settings and viewing passphrases |
| Watch | Trusted static files and the allowed storage origin | Admin endpoints, analytics, injected scripts and access logs containing grants |
| Recipient | A short-lived link and the correct viewing key | Owner backups, signing key, API tokens and library index |
| Hook or media server | A scoped inbox and read-only input, or a read-only map | Worker database, encryption keys, profile exports and the owner’s home directory |

### Back up before you share

1. **Desktop** · In **Settings → Movie keys** generate and save a key. Use **Back up key** to download its encrypted `.odrmkey`. Preserve both the encrypted movie and the backup. Store the passphrase separately. Try importing the backup in a fresh browser profile and reopening a disposable archive before relying on it.
2. **Byte store** · Back up the `.odrb` object, the matching **raw** `.odrk` file and, separately, the read signer. For a library keep the worker’s database and protected key directory together in a consistent backup. Test [a full restore](Encode-and-restore.md) with the correct key. The signer cannot recover a movie.
3. **Provider CLI** · Keep the `.odrg` proof and the matching `.odrmreceipt` private. Verify an independent download and digest while the source still exists. Save an offline copy if you need long-term access.
4. **Connections** · Use the encrypted export in [Admin Center](Admin.md). Import and verify before changing devices. An encrypted connection backup cannot restore a movie key.

Temporary movie keys have no recovery path after the session ends. A lost passphrase, key or proof can make the only surviving copy useless. No password reset at a hosting provider recovers it.

### Share deliberately

- Check the **exact player origin** before opening a link or importing a key. Serve the static build over HTTPS outside loopback. Keep Admin local. Control scripts, extensions, logs, proxies and third-party resources. See [Self-host Watch](HTTPS.md).
- A URL fragment stays out of the browser’s HTTP request for the page. Player code can read it. Clipboard managers, extensions, chat systems or link previews can retain the complete URL. Treat an included-key link like a copy of the film. Use separate channels for a link and key when possible.
- Signed media URLs can grant access and incur costs even without a movie key. Avoid logging query strings **and paths**, since some providers put signatures in the path. Grant expiry limits new reads. It cannot erase data already obtained.
- Keep audio encrypted unless you intend it to be public to every carrier viewer. External filenames, provider metadata, sizes, durations, thumbnails, timing and access patterns can still disclose information. Review each service’s privacy settings and inspect an authorized sample.

### Browser extension access

[VEIL Browser Extension 0.5.7](Browser-extension.md) requests permission for HTTP and HTTPS websites. It checks visible video locally. Use a separate profile or limit browser access if needed. **Pause detection on all websites** stops automatic checks. Lock the vault before leaving the device.

Save an independent viewing key only on a trusted device. It can open matching copies of the movie across websites, and a grant revocation cannot disable it. For an invitation, verify the issuer and listed sites before enrollment. A device already playing can finish after revocation. To retire a device, ask the owner to revoke it and remove its enrollment and any saved keys locally.

For locally encrypted videos, use a different password for each access file and keep it separate from your vault password. A revealed key gives permanent access. Treat page selections and invitation links like passwords. A website can read any key you place on its pages. **Add to VEIL** requires a user action and a separate review. [Extension privacy policy](https://github.com/SaintNick1214/veil/blob/browser-extension-v0.5.7/integrations/browser-extension/PRIVACY.md)

### Know what stays on disk

Saved desktop movie keys and connection records are sealed in the current browser profile and origin using passphrase-derived keys. The browser uses PBKDF2-HMAC-SHA-256 with 600,000 iterations and AES-256-GCM for these backups. Choose long unique passphrases because an attacker with a copy can guess offline. The owner app handles unlocked credentials in memory. Locking a movie key affects future operations. Close the tab to release active movie state.

An unsupported input can create **clear temporary video and captions**. Tests also spool carrier and recovery files. Closing a preview or discarding a test retires its handle. Existing readers can finish. The app checks inactive tests after about one hour and playback copies after two hours, once per minute. Crashes, forced exits and persistent file locks can leave data behind. Use encrypted local storage. This cleanup provides no secure-erasure guarantee.

Explicit downloads, worker outputs, the playback store, signer and backups persist. Browser or OS buffers, clipboard histories, backups and swap follow their own policies.

### Respond to a leak

| Exposed item | Immediate action |
| --- | --- |
| Provider token | Revoke it at the provider. Replace the active connection and saved copies. Disconnecting the app alone leaves the token valid. |
| Read grant or signer | Restrict further reads using the service’s supported controls. Replace a compromised signer in a planned migration, then issue fresh grants. |
| Viewing link or movie key | Assume the exposed movie can be retained. Restrict new reads and encrypt future copies with a fresh key. |
| Owner backup | Protect associated archives and create new independent keys for future work. Changing only the backup passphrase leaves old copies usable. |

[Desktop key storage](../../README.md) · [Record format and grant model](../byte-watch.md#odrb-v2-wire-contract) · [Files and formats](Formats.md)

---

[← Compatibility](Compatibility.md)  ·  [All guides](README.md)  ·  [Troubleshooting →](Troubleshooting.md)
