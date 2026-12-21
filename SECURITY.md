# Security and acceptable use

For a private security report or a copyright concern, contact [contact@saintnickllc.com](mailto:contact@saintnickllc.com). Include the version, affected component, a description and a reproducible synthetic example if appropriate. For copyright concerns identify the work and the location at issue using a nonsecret reference. Never send working links, viewing keys, service credentials or private videos.

VEIL 6.2.0 has not been independently audited. The format protects media contents against a storage operator without the key. It assumes the sender, recipient, installed software, player host and browser are trusted. It does not prevent an authorized recipient from copying a movie. Access patterns and approximate sizes remain visible. See the [format contract](docs/FORMAT.md).

## Device grants

[Revocable sharing](docs/sharing.md) trusts the owner, dedicated player origin, installed extension, issuer and TLS termination. Protect the issuer master key separately from its database. A restored snapshot can roll back revocations. Quarantine a stale restore offline and re-enroll devices before reconnecting. Treat codes and signed links as secrets. Publishing media metadata makes its random asset ID visible. It confers no key access by itself. Revocation stops subsequent issuance, including when an earlier challenge is still outstanding. It cannot recall issued keys or plaintext.

## Deployment checklist

1. Test with a short recording you are authorized to use. Check that your rights cover each operation and each recipient. A subscription or private installation alone does not grant upload or sharing rights.
2. Protect the local owner account. Store keys, signer, link files, logs and credentials outside published directories. Use restrictive directory ACLs, no shared sync folders and an independent offline key backup. Retain originals until you have tested a complete restore.
3. Use a dedicated HTTPS origin for Watch. Publish only the built static files. Restrict storage CORS to that origin. Do not add third-party scripts, analytics, request capture, caches or service workers from other applications.
4. Use short grants and separate delivery of keys. Treat complete links as bearer secrets. Revoke or disable access you control if necessary. Disabling an object or rotating a signer cannot erase copies already made. A compromised viewing key requires a fresh encrypted object and a new key.
5. Keep dependencies current and backups tested. Browser playback authenticates the records read. Only a complete restore verifies the full requested track.

## Reports and contributions

For public bug reports, describe the behavior with a minimal synthetic reproduction and remove runtime paths, titles, query strings and identifying information. Do not post unauthorized media, credentials, instructions for evading access controls or offers of unauthorized library access. Before submitting code, contact the maintainer to agree on contribution rights. No automatic assignment or blanket relicensing is implied.
