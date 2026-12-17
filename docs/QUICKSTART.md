# First video

[Home](../README.md) · [Host Watch](HOSTING.md) · [Storage](OBJECTS.md) · [Security](../SECURITY.md)

Use a private local directory on a filesystem that supports hard links. Use a fresh output name for every link, key and restored file. VEIL refuses to overwrite existing files. The default service binds only to 127.0.0.1. Keep the same browser origin throughout the test.

## Check the downloads

Get the wheel, Watch ZIP and checksum file from the [same release](https://github.com/SaintNick1214/veil/releases/tag/v6.1.0). Compare each file's digest to its line in SHA256SUMS.txt. A matching hash confirms the copy relative to that reference. It does not authenticate the publisher independently.

```sh
# macOS
shasum -a 256 odrm_local-6.1.0-py3-none-any.whl VEIL-Watch-6.1.0.zip
# Linux
sha256sum odrm_local-6.1.0-py3-none-any.whl VEIL-Watch-6.1.0.zip
```

```powershell
Get-FileHash -Algorithm SHA256 -LiteralPath .\odrm_local-6.1.0-py3-none-any.whl,.\VEIL-Watch-6.1.0.zip
```

Use Python 3.10 or later. The install uses pip to fetch cryptography and any required dependencies. Pip may need an updated version to find the appropriate package for your system. Watch is prebuilt. No Node installation is needed to run it.

## macOS and Linux

Follow the [first run](../README.md#first-run). For the commands below, activate the same virtual environment with `. .venv/bin/activate`. An installation of the Python venv package may be necessary on Linux.

## Windows

Open PowerShell in a private NTFS folder with the downloads and a compatible video named `example.mp4`. Restrict the folder to your account. Windows file ACLs determine who can read key files. No change to script execution policy is required.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install .\odrm_local-6.1.0-py3-none-any.whl
.\.venv\Scripts\python.exe -m zipfile -e .\VEIL-Watch-6.1.0.zip watch
$veil = '.\.venv\Scripts\veil-media.exe'
& $veil init-signer --out private/signing.key
& $veil encode example.mp4 --store objects --key-out private/movie.odrk
& $veil share --watch http://127.0.0.1:8787 --signing-key private/signing.key --key private/movie.odrk --out private/watch.link
& $veil serve --store objects --viewer watch --signing-key private/signing.key
```

Open http://127.0.0.1:8787/ and paste the contents of the link file. Use the viewing key file when prompted. In a second PowerShell session, define the same `$veil` variable before using the examples below. Replace `veil-media` with `& $veil` in PowerShell.

## Two ways to share

**Separate key** is the default. Give the recipient the contents of the link file and send the viewing key by a different trusted channel. Do not send the signing key. A link can be renewed without encrypting the original again. For example, issue a two-hour local link to a different file.

```sh
veil-media share --key private/movie.odrk --signing-key private/signing.key --watch http://127.0.0.1:8787 --ttl 7200 --out private/renewed.link
```

**Combined link** adds `--include-key` to the share command. Anyone with the complete link has both the read grant and the viewing key. The link fragment is processed locally by Watch. Chat history, extensions, clipboard managers, browser history and the receiving device can expose it. An already issued link is independent of any new link you make.

Do not send another device a 127.0.0.1 address. Use [HTTPS hosting](HOSTING.md) with the actual Watch origin and storage endpoint. If the link expires before a seek finishes, issue a fresh grant.

## Restore and verify

The encode result includes a 32-character `id`. Substitute it for `OBJECT_ID`. The command writes the result only after the requested track passes authentication and its complete SHA-256 check.

```sh
veil-media restore objects/OBJECT_ID.odrb --key private/movie.odrk --out restored.mp4
cmp example.mp4 restored.mp4
```

On Windows compare the hashes with `Get-FileHash -Algorithm SHA256 -LiteralPath example.mp4,restored.mp4`. Keep original files until the restored bytes and independent backups have been checked.

## Captions and playback copies

Original mode preserves all input bytes and embedded tracks. Native browser playback depends on the browser, container and codecs. For an archive such as MKV, supply an existing browser-compatible MP4 rendition. VEIL encrypts both tracks independently in one object. The additional tracks increase storage by their own sizes and authentication overhead.

```sh
veil-media encode archive.mkv --store objects --key-out private/archive.odrk --playback compatible.mp4 --captions subtitles.vtt
```

Watch prefers the playback copy when present. Use a fast-start MP4 with H.264 video and AAC audio for broad compatibility. Supply one UTF-8 WebVTT caption file of at most 4 MiB. Use `restore --track play` or `restore --track vtt` with the matching object and key to recover those tracks. The default is always `original`.

## Common failures

| Symptom | Action |
| --- | --- |
| Destination exists | Use a new output path. Never overwrite a backup to resolve this error. |
| Wrong key or authentication failure | Check the object ID, key backup and stored object. Damaged records are rejected. |
| Cannot play an otherwise restorable file | Supply a browser-compatible MP4 playback copy on a new encode. |
| Missing range, CORS or service worker error | Check the HTTPS origin, exact 206 responses, worker scope and [hosting requirements](HOSTING.md). |
| Another computer cannot open the link | A loopback URL reaches the recipient's own machine. Set up an accessible HTTPS origin. |
