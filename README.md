<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="brand/veil-on-dark.svg">
    <img src="brand/veil-on-light.svg" width="264" alt="VEIL">
  </picture>
</p>

<h1 align="center">Video Encryption for Independent Libraries</h1>

<p align="center">Encrypt a video locally. Share a private Watch link or play it on the original website.</p>
<p align="center">
  <a href="https://github.com/SaintNick1214/veil/releases/tag/v6.2.0">Desktop 6.2.0</a> ·
  <a href="https://github.com/SaintNick1214/veil/releases/tag/browser-extension-v0.6.0">Browser extension 0.6.0 preview</a> ·
  <a href="https://github.com/SaintNick1214/veil/wiki">Wiki</a> ·
  <a href="docs/QUICKSTART.md">First video</a> ·
  <a href="docs/HOSTING.md">Host Watch</a> ·
  <a href="docs/FORMAT.md">File format</a> ·
  <a href="SECURITY.md">Security</a>
</p>

**VEIL 6.2.0** adds configurable video repair frames (0–10, default 2). Update Watch before sharing new Grid or Classic carriers; older carriers and ODRB still play.

VEIL includes a portable desktop, a command-line encoder and a static browser player. It writes an encrypted object and a separate viewing key. Watch reads just the authenticated ranges it needs to play and seek. Restore verifies the entire requested track against its encrypted SHA-256 digest.

This is **source-available software for individual, noncommercial use**. Read the [personal license](LICENSE) and [commercial licensing guide](COMMERCIAL.md). Process and share only media you have permission or another lawful basis to use.

![A synthetic landscape before encryption, the encrypted video carrier and the authenticated picture after recovery](docs/wiki/images/panes.png)

## Play a VEIL video on the original website

VEIL can restore picture and sound in place in desktop Chrome and Firefox 142+. Earlier releases worked on specific [YouTube](docs/wiki/YouTube.md) and [Plex Web](docs/wiki/Browser-extension.md#plex-web) renditions. You need permission to watch the VEIL Grid video and a matching viewing key or grant. VEIL reads visible frames locally, so [other players](docs/wiki/Browser-extension.md#try-another-player) can work when the frames are readable and enough Grid data survives transcoding.

**[Browser release files](https://github.com/SaintNick1214/veil/releases)** · [Install in Chrome or Firefox](integrations/browser-extension/README.md#install-in-a-dedicated-test-profile) · [First playback](docs/wiki/Browser-extension.md#first-playback-check) · [Prepare a video](docs/standard-extension.md#owner)

The unsigned extension can [encrypt a local MP4](integrations/browser-extension/LOCAL-TOOLS.md) and save its key in an encrypted vault. Share the access file privately and deliver the video password separately. For revocable access, use [Admin and an issuer](docs/standard-extension.md#owner). VEIL requests access to HTTP and HTTPS websites. You can pause detection at any time.

### Browser extension 0.6.0 preview

[Download the unsigned 0.6.0 preview](https://github.com/SaintNick1214/veil/releases/tag/browser-extension-v0.6.0). Choose the Chrome review ZIP or Firefox review XPI. Verify the download against that release's `SHA256SUMS.txt`. The developer packages require a manual install. The separate companion ZIP includes Panel Grid and the experimental [Transcode Grid](docs/Transcode-Grid.md) writer.

**YouTube preview.** Chrome and Firefox restored two authorized 54-second uploads with sound on the desktop watch page. Use the [Transcode Grid companion](docs/Transcode-Grid.md) with `hd60`, set **Quality → 1080p60**, keep the video visible and play from the beginning at normal speed. Auto and 720p failed in these tests. Long-form YouTube playback remains unverified. The promo used a separate lower-bitrate video encode with the original AAC audio. Check both file digests at the end. **The public pattern can flicker rapidly.**

[Build 0.6.0](integrations/browser-extension/README.md#build-from-this-checkout) and try the [eight-second Orbit example](docs/Panel-Grid.md). Standard Grid keeps its 20 and 8 fps MP4 options, including the original audio inside the encrypted records. The optional Panel Grid script can match the original duration on a host that preserves the 1080p AV1 carrier. A transcoder can destroy the payload even at full resolution. See the [verification matrix](integrations/browser-extension/TEST-MATRIX.md) before choosing a format. The [0.5.7 developer packages](https://github.com/SaintNick1214/veil/releases/tag/browser-extension-v0.5.7) support standard Grid only.

### Toolbar preview

Open the toolbar to unlock your vault, add access or check playback. You can close the popup while watching. These examples show the 0.5.6.2 toolbar with sample data. [Build the extension](integrations/browser-extension/README.md#build-from-this-checkout) · [Illustrated guide](docs/wiki/Browser-extension.md#toolbar-preview) · [Privacy](integrations/browser-extension/PRIVACY.md)

<p align="center">
  <img src="https://raw.githubusercontent.com/SaintNick1214/veil/7596306d2909e459498f445ac906b9bb4b90f8fc8fe39ccb65f31497c05fb5b2/integrations/browser-extension/screenshots/chrome-setup.png" width="330" alt="Chrome’s Create your vault screen with two password fields and the Create vault button">
  &nbsp;
  <img src="https://raw.githubusercontent.com/SaintNick1214/veil/7596306d2909e459498f445ac906b9bb4b90f8fc8fe39ccb65f31497c05fb5b2/integrations/browser-extension/screenshots/firefox-mixed.png" width="330" alt="Firefox’s unlocked My vault with Add access, a search field, two saved viewing keys, one grant and a 15-minute auto-lock timer">
</p>

Open **VEIL**, create or unlock your vault and choose **Add access**. Review the key or invitation before saving it. Close the popup, reload the original page and play from the beginning. The picture should replace the silent blocks in the same player. Press **Play video** if prompted, listen for audio and seek back a few seconds.

[All nine screenshots](integrations/browser-extension/README.md#toolbar-screenshots) · [Playback checks by version](integrations/browser-extension/TEST-MATRIX.md) · [Troubleshooting](docs/wiki/Browser-extension.md#troubleshooting) · [Key and grant safety](docs/wiki/Security.md#browser-extension-access)

## Revocable sharing

Use [Admin, the self-hosted grant service and Watch](docs/sharing.md) from this source tree to share an ODRB video or collection with enrolled devices. For direct playback, [create a video invitation for the approved HTTPS sites](docs/standard-extension.md#owner). The [local walkthrough](docs/sharing.md#try-the-workflow) exercises Watch with synthetic media.

## Desktop and media libraries

[**Desktop quick start**](docs/wiki/Desktop.md) · [First movie](docs/wiki/First-movie.md) · [Admin Center](docs/wiki/Admin.md) · [All guides](docs/wiki/README.md) · [Upgrading from O-DRM](docs/wiki/Upgrade.md)

Download a portable archive and [checksums](https://github.com/SaintNick1214/veil/releases/download/v6.2.0/SHA256SUMS.txt). Extract the entire folder and open the launcher. Try the included eight-second Orbit clip in **Run local test** before connecting any service. The owner app, Admin, Watch and signed storage run locally. Both FFmpeg commands and their matching source are included.

| Download | How to start | Platform notes |
| --- | --- | --- |
| [Mac · Apple Silicon](https://github.com/SaintNick1214/veil/releases/download/v6.2.0/VEIL-Mac-arm64.zip) | `Start VEIL.command` | No Developer ID signature or Apple notarization |
| [Windows · x64](https://github.com/SaintNick1214/veil/releases/download/v6.2.0/VEIL-Windows-x64.zip) | `Start VEIL.cmd` | Automatically uses the installed [Microsoft Visual C++ v14 x64 runtime](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist) |
| [Linux · x64](https://github.com/SaintNick1214/veil/releases/download/v6.2.0/VEIL-Linux-x64.tar.gz) | `./VEIL` | Current glibc distribution with libgcc and libstdc++ |
| [Jellyfin · 0.1.1](https://github.com/SaintNick1214/veil/releases/download/v6.1.0/VEIL-Jellyfin-0.1.1.zip) | [Install and map a movie](docs/wiki/Jellyfin.md) | Separate GPL-3.0-only plugin with source, no server bundled |

The desktop archive does **not** install the CLI, queue worker, hooks or Jellyfin plugin. Use the wheel below for the CLI and [POSIX worker](docs/wiki/Queue.md). See [import clients](docs/wiki/Hook-setup.md), the [desktop reference](README-DESKTOP.md) and the [compatibility matrix](docs/wiki/Compatibility.md).

## Standalone encoder and Watch

| Download | Use it for | Requirements |
| --- | --- | --- |
| [Encoder wheel](https://github.com/SaintNick1214/veil/releases/download/v6.2.0/odrm_local-6.2.0-py3-none-any.whl) | Encrypt, restore, create links and serve signed byte ranges | Python 3.10+ and the pip-installed cryptography dependency |
| [Watch ZIP](https://github.com/SaintNick1214/veil/releases/download/v6.2.0/VEIL-Watch-6.2.0.zip) | Play in a browser from the loopback server or a dedicated HTTPS origin | A current browser with Web Crypto and support for your video codec |
| [Source ZIP](https://github.com/SaintNick1214/veil/releases/download/v6.2.0/VEIL-Source-6.2.0.zip) | Read the code, build a custom Watch origin list and run tests | Python 3.10+, Node 20.19+ and npm for the site build |
| [Checksums](https://github.com/SaintNick1214/veil/releases/download/v6.2.0/SHA256SUMS.txt) | Check the release downloads | SHA-256 utility |

Use **both** the wheel and Watch ZIP to play locally. The standalone wheel and Watch ZIP need no service account, FFmpeg installation, browser codec download or plugin. The source archive includes all tools, licenses, integration code, tests and the synthetic demo. Identifiers such as `odrm-local`, the `odrm` command, ODRB v2 and existing Watch fragments are retained for compatibility.

## First run

Download the wheel and Watch ZIP into a new private directory. On macOS or Linux, place an authorized, browser-playable MP4 there as `example.mp4` and run the following commands in that directory. [Windows steps and checksum verification](docs/QUICKSTART.md) are also available.

```sh
umask 077
python3 -m venv .venv
.venv/bin/python -m pip install ./odrm_local-6.2.0-py3-none-any.whl
.venv/bin/python -m zipfile -e VEIL-Watch-6.2.0.zip watch
.venv/bin/veil-media init-signer --out private/signing.key
.venv/bin/veil-media encode example.mp4 --store objects --key-out private/movie.odrk
.venv/bin/veil-media share --watch http://127.0.0.1:8787 --signing-key private/signing.key --key private/movie.odrk --out private/watch.link
.venv/bin/veil-media serve --store objects --viewer watch --signing-key private/signing.key
```

Open **http://127.0.0.1:8787/** on that computer. Paste the complete link saved in `private/watch.link`, select **Watch**, then choose `private/movie.odrk`. Back up the viewing key separately. Losing it can make recovery impossible. Stop the server with Ctrl+C.

**Loopback is for one computer.** A phone or remote recipient needs a reachable [HTTPS player and storage origin](docs/HOSTING.md). The default link expires in one hour. Expiry stops fresh reads. A recipient who already saved the media can keep it.

## What stays private

- Each object uses a new AES-256-GCM key. File names stay local. Contents, track descriptions, optional captions and original digests are encrypted.
- The signer authorizes storage access. It cannot decrypt a movie. The viewing key decrypts one object. Share that key separately unless you intentionally use a [combined link](docs/QUICKSTART.md#two-ways-to-share).
- Length, access timing and network metadata remain visible to storage. A compromised player host can read a key. Keep the player independent of untrusted storage.
- The storage service must return exact bytes and support HTTP ranges. A video service that re-encodes an upload will damage an ODRB object. See [optional S3 and R2 storage](docs/OBJECTS.md).

## Guides

[Restore and verify](docs/QUICKSTART.md#restore-and-verify) · [Captions and compatibility copies](docs/QUICKSTART.md#captions-and-playback-copies) · [Build and test](docs/BUILD.md) · [License scope](COVERED.txt) · [Third-party notices](THIRD_PARTY.md) · [Brand assets](brand/README.md)

VEIL was created by Nicholas Geil. The licensor is Saint Nick LLC.
