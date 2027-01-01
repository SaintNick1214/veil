# Version changes

## Browser extension 0.6.0 preview

[Download](https://github.com/SaintNick1214/veil/releases/tag/browser-extension-v0.6.0) · [Build from source](integrations/browser-extension/README.md#build-from-this-checkout) · [Try Orbit](docs/Panel-Grid.md) · [Compatibility](integrations/browser-extension/TEST-MATRIX.md)

- Encrypt video identifies the original AAC audio or a silent input. The public MP4 stays silent. An authorized viewer can click **Play video** when the browser blocks autoplay. Standard Grid matches Admin's default of two repair frames per 24 data frames at both export speeds.
- Choose the object-only export to save a local .odrb and password-protected .veilkey without rendering standard MP4s. Existing vaults, per-movie keys, ODRB v2 authentication and grant checks are unchanged.
- The optional Panel Grid command uses the encrypted .odrb and duration to produce a silent AV1 carrier for hosts that keep its original samples. The reader uses the existing player and visible-frame checks. It can identify a resized copy when its format marker survives.
- The [Transcode Grid companion](docs/Transcode-Grid.md) protects the visible carrier against some changes to the public picture. Chrome and Firefox each verified a short owner-authorized promo and a synthetic chart on YouTube at **1080p60**. Auto and fixed 720p failed on both uploads. Use the normal Quality menu, restart at zero and check both file digests at the end.
- A damaged first Grid record prevents playback. A later authentication failure closes the private player and clears the verification result, even when the player requests the damaged record before background verification reaches it.
- The player explains when a site's controls cannot match a longer Grid carrier to the original movie. When seeking back within the received part of Panel Grid, VEIL rebuilds a short playback buffer.
- Both Panel Grid and Transcode Grid require the new reader. A provider's 1080p label alone does not guarantee compatible pixels. Use standard Grid or Watch for older readers. Desktop and Watch are separate distributions.

## Browser extension 0.5.7

[Download](https://github.com/SaintNick1214/veil/releases/tag/browser-extension-v0.5.7) · [Install](docs/wiki/Browser-extension.md#download-and-install) · [Local video and access guide](integrations/browser-extension/LOCAL-TOOLS.md) · [Privacy](integrations/browser-extension/PRIVACY.md)

- Manage the vault, playback and settings in the toolbar. Close the popup while watching. Existing vaults keep their passwords and saved access.
- Encrypt a compatible MP4 on this device and download a 20 fps or 8 fps Grid MP4, an authenticated ODRB object and a separate password-protected access file. Each video gets a new random key. Offline access cannot be revoked.
- Reveal a key created here after fresh vault password confirmation. The popup masks it again after 15 seconds or on dismissal, loss of focus or lock.
- Click an invitation on a permitted page or select one viewing key and choose **Add to VEIL** from the context menu. Check the video ID or issuer and sites before accepting. Paste still works. Online grants still require issuer approval for a new playback session.
- Verify either unsigned package using the matching reviewer source and checksums. Each package includes a release-specific scope schedule and upstream notices.

## Browser extension 0.5.6

[Download the extension](https://github.com/SaintNick1214/veil/releases/tag/browser-extension-v0.5.6) · [Installation and first playback](docs/wiki/Browser-extension.md) · [Test matrix](integrations/browser-extension/TEST-MATRIX.md#what-has-been-checked)

- Play an authorized VEIL Grid movie in the original video area on YouTube and Plex Web. Other players can work when the browser can read enough intact frames.
- Save a viewing key once for matching copies across websites or accept a direct invitation limited to the owner’s approved HTTPS sites. Pause automatic detection from the vault.
- On a Firefox upgrade, VEIL now checks the website permissions the browser actually granted and offers one request if access is missing. Reload open pages after approval. Saved keys and the pause setting carry over.
- Install the unsigned Chrome ZIP unpacked or load the Firefox XPI temporarily. The extension ships separately from desktop, Watch and the Jellyfin plugin. This release does not change the VEIL 6.2.0 desktop packages.

## VEIL 6.2.0

- Choose **0–10 repair frames** per group for new Grid and Classic video carriers. Both local and uploaded video carriers default to **2**; each group has 24 data frames. The source Grid CLI exposes `--repair-frames`.
- Update standalone or separately hosted Watch before sharing new carriers. The new ODC6 and ODC7 formats authenticate the repair count and need Watch 6.2 or later, even if a new encode uses six repair frames. Watch 6.2 still plays older ODC2–5 carriers with their original cadence.
- Encrypted byte-store objects (ODRB) are unchanged. Provider-dependent transcoding can still make a carrier unreadable; this release does not claim new provider or rendition support.
- The separate Jellyfin 0.1.1 download is unchanged and remains in the [6.1.0 release](https://github.com/SaintNick1214/veil/releases/tag/v6.1.0).

## VEIL 6.1.0

VEIL stands for **Video Encryption for Independent Libraries**. This release adds the portable desktop and integrations to the 6.0 standalone distribution. It succeeds O-DRM 5.3.0. The major version introduces a new name and entry points. It requires no change to existing encrypted data.

- Added an editable identity and updated the comparison app, Admin Center, standalone Watch, platform launchers, integration labels and [setup guides](docs/wiki/README.md).
- Added `veil-media` alongside `odrm`. Kept the original Python distribution and module names, package identifiers, environment variables, hook names, plugin ID, signing workspace, browser database, encrypted records, carrier layout and link formats.
- Included the post-5.3.0 [Cloudflare R2 CLI](docs/wiki/R2.md) and [library verification and integration guides](docs/wiki/Hook-setup.md).
- Improved immediate restarts on Linux after active connections close. A second owner still cannot take over an active port.
- Added [two-way upgrade tests](docs/wiki/Contributing.md#test-a-version-transition) and mixed-version owner and Watch tests against compatible sources.

Read [Upgrade and rollback](docs/wiki/Upgrade.md) before switching versions. The release includes portable archives. Existing Watch deployments remain on their current versions until their operators update them. Prior test reports identify the versions, devices and services measured.

- Saint Nick LLC is the licensor of the VEIL portions in this release. Nicholas Geil created VEIL. Existing grants remain in effect.
- Added matching source archives for the native and browser FFmpeg commands and released the separate Jellyfin extension under GPL-3.0-only. Windows uses the installed Visual C++ runtime. Linux uses the system GCC libraries.

## VEIL 6.0.0

The first standalone distribution introduced the encoder wheel and a static Watch ZIP with local JavaScript hashing. The [original release](https://github.com/SaintNick1214/veil/releases/tag/v6.0.0) and its terms remain available.
