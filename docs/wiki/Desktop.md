[VEIL](README.md)  /  **Start here**  /  6.2.0

## Start the desktop app

[**Download VEIL 6.2.0**](https://github.com/SaintNick1214/veil/releases/tag/v6.2.0) with `SHA256SUMS.txt`, or [run from source](CLI.md#desktop-from-source).

Use video and audio you have permission to process. Confirm the rights for every destination and recipient.

Open **How it works → Software and source** for the FFmpeg licenses and the self-contained codec source download. The matching ZIP is also in `_internal/codec/` on Mac and Linux or `app/codec/` on Windows. It is not needed for installation. Keep the folder together. See [the build and replacement instructions](../../packaging/codecs/README.md).

The portable download includes the comparison app, Admin, Watch, a read-only signed store, FFmpeg and the Grid helper. Install the [encoder](CLI.md), [worker](Queue.md), [hooks](Hook-setup.md) and [library plugin](Jellyfin.md) separately if needed. You can start offline without an account.

### Apple Silicon Mac

1. Use `VEIL-Mac-arm64.zip`. Open Terminal in the download folder.
2. Run `shasum -a 256 VEIL-Mac-arm64.zip` and compare all 64 characters with the matching line in the checksum file.
3. Extract the entire ZIP in Finder. Open **Start VEIL.command** from the extracted folder. Leave its terminal open.
4. Use current Safari or Chromium. See [Safari playback](Mobile.md) for large Matroska files.

The build has no Developer ID signature or Apple notarization. Verify its origin. If local policy blocks it, use a reviewed [source build](CLI.md#desktop-from-source) or contact your administrator. Intel Macs have no portable download in this release.

### Windows x64

The launcher automatically uses the installed Microsoft Visual C++ v14 runtime. If it is missing, install the [current x64 Redistributable from Microsoft](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist) and start VEIL again. The archive does not supply or download those DLLs.

Use `VEIL-Windows-x64.zip`. In PowerShell in the download directory, inspect the two values.

```powershell
Get-FileHash -Algorithm SHA256 -LiteralPath .\VEIL-Windows-x64.zip
Select-String -LiteralPath .\SHA256SUMS.txt -Pattern 'VEIL-Windows-x64.zip'
```

If they match, use **Extract All**, then open **Start VEIL.cmd** in the new folder. Keep `runtime` and `app` together. Use a current Chromium browser. The package is unsigned. Admin can export a queue configuration for a POSIX worker.

### Linux x86-64

Use a current x86-64 glibc desktop with the GCC runtime libraries (Debian 13 packages `libgcc-s1` and `libstdc++6`) and `VEIL-Linux-x64.tar.gz`. From a new directory containing the archive and checksum file, verify the matching entry before extracting.

```sh
grep '  VEIL-Linux-x64.tar.gz$' SHA256SUMS.txt | sha256sum --check -
```

Continue only after **OK**.

```sh
tar -xzf VEIL-Linux-x64.tar.gz
cd VEIL-Linux-x64
./VEIL
```

### Check the launch

Open the address printed in the terminal, normally `http://127.0.0.1:8765/`. The Orbit sample should appear. In **Admin → Destinations → Local storage**, check for **Verified**. Choose **Open Watch**. The player should ask for a link. These addresses work on this computer only.

If another process uses a playback port, use the addresses in Admin. If the owner address is occupied, check for an existing VEIL window before choosing another port. See [Local storage](Local-storage.md).

### Upgrade safely

Finish active jobs and back up movie keys first. Quit the old copy with **Ctrl+C** in its terminal. Closing a browser tab leaves the process running. Extract the full new archive into a fresh folder. Keep the same browser profile and owner origin, including the port. Unlock saved connections again after restart. Stored ciphertext and the signer live outside the app directory. See [Upgrade from O-DRM](Upgrade.md) and [Security and backups](Security.md).

---

[All guides](README.md)  ·  [First movie →](First-movie.md)
