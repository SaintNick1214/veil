[VEIL](README.md)  /  **Start here**  /  6.1.0

## Move from O-DRM to VEIL

**Keep your originals, keys and existing app.** The name changes to VEIL, short for Video Encryption for Independent Libraries. Version 6.1.0 uses the same encrypted data and playback links. You should not need to re-encrypt a library or re-upload any video.

### Before switching

For VEIL 6.2, update any separately hosted Watch before sharing newly encoded Grid or Classic carriers. Existing carriers still play in 6.2. Watch 6.1 and earlier cannot read ODC6/7, even when the new encode selects six repair frames. ODRB is unchanged.

1. Finish active comparisons and uploads. Save anything you need from a temporary session while it is open. A restart discards that session.
2. In **Settings → Movie keys**, export each matching encrypted `.odrmkey` backup. Keep its passphrase separately. Check one backup by opening a disposable sample in a fresh browser profile. Preserve encrypted provider profiles separately.
3. Keep your exact browser profile and owner URL, normally `http://127.0.0.1:8765/`. Browser storage belongs to the scheme, host and port. `localhost` and `127.0.0.1` can show different keys.
4. Pause the library worker between jobs. Back up the owner directory, queue database, inbox, configuration, signing key and encrypted objects together, outside any web root. Keep a private copy of each `.odrk`, proof and receipt. See [Security and backups](Security.md).
5. Quit the previous launcher with **Ctrl+C** in its terminal. Closing a tab does not stop the process. Keep the old installation intact.

### Start and verify

Use a separate folder and environment. Follow [desktop from source](CLI.md#desktop-from-source) or [archive instructions](Desktop.md) for a published archive. If the owner port is occupied, first check for a running copy. On Linux the previous launcher may need about a minute to release the old port. Wait for that address instead of switching ports if you rely on saved browser keys.

| Area | What to check |
| --- | --- |
| Desktop | Use the same OS account, browser profile and address. Unlock an existing key and play a known `.odrm` archive. A missing key list usually means a different profile or origin. |
| Admin | Verify the expected local Watch and storage addresses under **Destinations**. Signer and objects stay in the [existing playback workspace](Local-storage.md). An encrypted connection may need unlocking. A session-only token needs re-entry. |
| CLI | `veil-media --version` identifies the installed version. `odrm` and `python -m odrm` still work. Leave `ODRM_*` names, `.odrb` objects, `.odrk` keys and command arguments unchanged. Check absolute executable paths if you move environments. |
| Worker and hooks | Keep the same service identity, mount paths and job configuration. Retain the original extension ID and plugin GUID. Run only one worker against the working directory. Try a [dry run](Hook-setup.md) before resuming. |
| Watch | Reopen an unexpired link in a clean profile. Keep the existing HTTPS origin, root worker path, storage allowlist, range support and CORS. Test included and separate keys. Keep older players available for existing recipients. |

A desktop install does not upgrade a separately hosted Watch player or install a CLI, worker or hook. Do not rename the O-DRM application data folders. The words in older files and internal identifiers are intentional.

### What was tested

A synthetic Linux and Chromium check between O-DRM 5.3.0 and a pre-release VEIL build ran in both directions. It verified exact SHA-256 recovery of direct ODR5 and recovered ODR4 archives with retained and imported keys, encrypted connection and storage profiles, signed ODRB links, exact movie and caption restoration, audio decoding, a caption after seeking and a pending local queue item. Local Stream fixtures also exercised mixed owner and Watch versions. [Repeat the checks](Contributing.md#test-a-version-transition).

No live provider, old hosted player, physical device or platform installer is certified by these tests. A verified playback range covers just those bytes. Use [full restoration](Encode-and-restore.md) for an entire object. Existing links still depend on the original host, object, key and expiry.

### Roll back

Stop new submissions and the new worker. Save new outputs separately. Quit the new launcher and reopen the old installation on the same owner URL. Check the same sample and signer before resuming jobs. If a restore is necessary, recover a consistent private snapshot in an empty directory before replacing live data. Do not restore a stale inbox over newer work. Features added after 5.3.0, including the dedicated R2 commands, need the newer CLI.

---

[All guides](README.md)  ·  [Version changes](../../CHANGELOG.md)  ·  [Troubleshooting](Troubleshooting.md)
