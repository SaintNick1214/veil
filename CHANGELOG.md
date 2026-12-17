# Version changes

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
