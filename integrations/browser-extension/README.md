# VEIL Private Player · Browser extension 0.6.0

[Download 0.6.0 preview](https://github.com/SaintNick1214/veil/releases/tag/browser-extension-v0.6.0) · [Try the toolbar](#first-playback) · [Install the 0.5.7 release](../../docs/wiki/Browser-extension.md#download-and-install) · [Prepare a carrier and grant](../../docs/standard-extension.md#owner) · [Verification matrix](TEST-MATRIX.md)

The standard desktop extension restores compatible VEIL Grid movies in place. Specific earlier releases played selected [YouTube](../../docs/wiki/YouTube.md) and [Plex Web](#plex-web-playback) renditions. It checks visible frames locally and can work on other readable web players. It requests website access for HTTP and HTTPS. A saved offline key follows the matching movie. An online grant remains limited to the owner’s approved origins. The unsigned packages ship separately from VEIL Desktop and Watch.

Choose **Encrypt video** to protect the complete MP4 on this device. The picker shows whether the source has an AAC audio track. Both download speeds carry the same encrypted picture and sound. Only authorized playback restores the soundtrack. [Create a video, recover the original key or import access from a page](LOCAL-TOOLS.md) · [Privacy policy](PRIVACY.md)

## Optional Panel Grid

[Try Orbit with a local file host](../../docs/Panel-Grid.md). For a same-duration carrier use **Encrypt video → Save only the encrypted object and access file** and run the independent Panel Grid script. Only the encrypted object and original duration go into the script. The new reader requires a pristine 1080p AV1 delivery path. Use standard Grid for older readers. A lossy service, including YouTube, can discard the data at every quality setting.

## YouTube preview at 1080p60

[Package a Transcode Grid](../../docs/Transcode-Grid.md) from the same local
encrypted export. Its separate versioned profiles add optical error correction.
The extension uses the same vault and authenticated reader. For YouTube
use `hd60` and select **1080p60** on the desktop watch page. Keep the
player visible and restart at zero at normal speed. Chrome and Firefox
each verified two 54-second uploads with sound. Auto and fixed 720p
failed. Hosted long-form playback remains unverified. Test the processed
copy through the ending before sharing. The public pattern can flicker.

## Build from this checkout

Use this checkout, Python 3.12+, Node 24 and npm. The unsigned release uses a versioned background worker so Chrome loads updated code in existing test profiles. From the repository root, use a new output directory.

```sh
npm ci --ignore-scripts --no-audit --no-fund
python3 integrations/browser-extension/build.py build/standard --standard
(cd build/standard && shasum -a 256 -c SHA256SUMS.txt)
python3 tests/standard_packages.py
```

Both generated files should report `OK`. Use the [published 0.5.7 checksums](https://github.com/SaintNick1214/veil/releases/download/browser-extension-v0.5.7/SHA256SUMS.txt) only for that release. Local 0.6.0 builds have their own checksums. Add `--reviewer-source` to build the matching reviewer ZIP and include its checksum. The default build and `--standard` produce the same browser packages. Each includes `VEIL-license.txt`, `VEIL-scope.txt` and the independent upstream notices. The optional `veil-import.html` is outside both archives. Building it does not deploy a website.

To build the companion ZIP containing both Grid writers, run
`python3 integrations/browser-extension/panel_source.py build/standard` once
in this checkout. It prints the companion checksum. The extension
builder's checksum file covers only the archives it creates.

## Install in a dedicated test profile

[Download the unsigned developer preview](https://github.com/SaintNick1214/veil/releases/tag/browser-extension-v0.6.0)
or build it locally. Verify the downloaded files against
[SHA256SUMS.txt](https://github.com/SaintNick1214/veil/releases/download/browser-extension-v0.6.0/SHA256SUMS.txt). For one archive, run
`shasum -a 256 filename` on macOS or `sha256sum filename` on Linux.
On Windows, use `Get-FileHash -Algorithm SHA256 filename`.
Compare the entire digest before extracting or loading the file. The optional source
command runs separately and requires the [listed local dependencies](../../docs/Panel-Grid.md#run-the-optional-packager).

For a downloaded 0.5.7 package, follow the [release installation guide](../../docs/wiki/Browser-extension.md#download-and-install). For 0.6.0, use the downloaded archive or the matching local build below.

- **Firefox 142+** · In `about:debugging#/runtime/this-firefox` choose **Load Temporary Add-on** and select `VEIL-0.6.0-firefox-review.xpi` from your downloads or `build/standard/`. Reload it after a restart. Normal permanent installs require [Mozilla signing](https://extensionworkshop.com/documentation/publish/signing-and-distribution-overview/).
- **Desktop Chrome** · In `chrome://extensions` enable **Developer mode** and [load the unpacked folder](https://developer.chrome.com/docs/extensions/get-started/tutorial/hello-world) `build/standard/chrome/`. Alternatively, extract `VEIL-0.6.0-chrome-review.zip` and choose the folder containing `manifest.json`. Keep that path stable.

## First playback

Open an authorized VEIL Grid upload, then choose VEIL from the toolbar. Create a unique local password of at least 8 characters or unlock your existing vault. In **Add access → Grant link or viewing key**, paste the matching ODRK2 text or a one-time invitation. For a viewing key choose **Save key to vault**. For an invitation review the issuer and sites before choosing **Trust and save**. If **Website access needed** appears after an update, choose **Allow access to all websites** and review the browser prompt.

Close the popup, reload the original page and play from the beginning. Look for the restored picture in the same player position, listen for audio and seek back a few seconds. Select **Play video** there if prompted. A blocked or unreadable carrier may remain visible. [Troubleshooting](../../docs/wiki/Browser-extension.md#troubleshooting) covers access, permissions and incomplete frames.

Reopen VEIL to check **Playback details**, search saved keys and grants, or change **Auto-lock**. The default is 15 minutes of inactivity. Active private playback keeps the vault open. **Lock** stops private playback. **Settings** contains the detection switch. The video creator and page import review each open a private extension tab. There is no separate options page or welcome tab.

The [owner and recipient guide](../../docs/standard-extension.md) explains the HTTPS invitation, issuer checks, independent keys, playback limits and how to stop automatic detection. Revocation can prevent future grant issuance. Anyone holding the offline key can still use it.

## Design and verification

The toolbar follows the compact navigation, [searchable account selector](https://support.metamask.com/configure/accounts/switching-accounts-in-metamask/), [manual and automatic lock](https://support.metamask.com/configure/wallet/how-do-i-log-out-of-lock-my-wallet/) and [permission review](https://support.metamask.io/fr/more-web3/dapps/connecting-to-a-dapp/) patterns documented by MetaMask. VEIL uses its own wordmark, artwork, media controls and access model. There is no affiliation.

Review a key or the issuer and approved sites before saving. Website permission, the local vault lock and the owner's grant scope are separate. Pasting an invitation does not request browser permission or contact the owner. The [toolbar and upgrade checks](../../docs/standard-extension.md#toolbar-checks) use real action panels and temporary profiles.

### Toolbar screenshots

These Chrome and Firefox screenshots show the earlier 0.5.6.2 toolbar with synthetic media. Version 0.5.7 adds the local video and access controls. The previews show public video identifiers and local fixture origins. No passwords, viewing keys, one-time invitations or signed links are shown.

| Set up | Unlock | Search and auto-lock |
| --- | --- | --- |
| ![Create a vault in Chrome](screenshots/chrome-setup.png) | ![Unlock an existing vault in Chrome](screenshots/chrome-locked.png) | ![Firefox with two viewing keys and a grant](screenshots/firefox-mixed.png) |
| **Add access** | **Review a key** | **Review a grant** |
| ![Chrome paste and Watch options](screenshots/chrome-add.png) | ![Chrome offline key scope and public video ID](screenshots/chrome-review.png) | ![Firefox issuer and playback sites before enrollment](screenshots/firefox-grant-review.png) |
| **Website access** | **Playback** | **Settings** |
| ![Firefox website access preview with an unlocked vault](screenshots/firefox-permission-open.png) | ![Firefox playing a video using a saved grant](screenshots/firefox-playing.png) | ![Chrome detection and lock settings](screenshots/chrome-settings.png) |

## Optional signed storage

The same extension supports first-party publishers and direct library pairings. Direct frame recovery takes priority on approved sites. A recognized carrier that fails authorization or authentication cannot retry through a fallback.

A trusted same-origin publisher can identify an immutable preview with the media response header `Server-Timing: veil;desc="odrb2.<public-id>"`. Replace `<public-id>` with the object’s 32 lowercase hexadecimal digits. The browser must expose a fresh response metric. The public ID alone grants no access. Keep the viewing key, signed link and invite off the host page. A manual separate-key Watch link requires the enabled HTTPS store and matching visible video. For standalone playback use [Watch](../../docs/sharing.md#recipient-playback).

## Owner setup for stock Jellyfin Web

For a library with a compatible Grid carrier, first try [direct frame playback](../../docs/standard-extension.md#owner). The steps below configure an optional signed-storage fallback in the same package.

1. Use a trusted, disposable HTTPS library. Register your video, encrypted store link and silent Grid carrier with the same owner deployment. Select **Download encrypted MP4**. Keep the original and raw export separately. Only the owner needs a local copy of the original.
2. From this directory run `python publish_direct.py prepare original.mp4 carrier.mp4 presentation.mp4` with new output paths. The helper copies the carrier packets, aligns their timeline with the original and verifies packet equality. Record the displayed seconds multiplied by 1,000 and rounded to the nearest integer.
3. Put the timed presentation in each authorized test library through its normal publishing workflow. Choose immutable items with same-origin Direct Play. Get each public item ID from its details page. Never use a signed playback URL, a server token, a password or an API key.
4. In local Admin → **Sharing** → **Library fallback**, choose the registered video. Enter the exact HTTPS server origin including any non-default port, the public item ID and the presentation duration in milliseconds. Choose **Pair item** for each publication. A declaration identifies an item and duration. The owner must ensure it is the right content. The extension cannot verify a replacement file with identical metadata.
5. Create an **individual video grant**. Select **Standard extension** and issue one invitation per recipient profile. Pairings are delivered during enrollment. Changed publications need a fresh invite. Collection membership remains private. A collection invite has no automatic Jellyfin catalog.
6. **Remove pairing** blocks new paired opens for that item. **Revoke grant** blocks new issuance for the whole grant. Neither operation retracts an independent key or an existing authenticated session. When changing a publication, retire outstanding invites and old device enrollments as needed.

This optional fallback uses the stock Web client. Keep the [separate Jellyfin plugin](../jellyfin/README.md) and existing Watch handoffs in place. The browser uses the public item in the stock Direct Play route and standard HTML media timing. The private source remains the separately stored authenticated ODRB. No Jellyfin query string, login, hosted media bytes or pixels go to the issuer. Jellyfin HLS, transcodes, custom paths, native apps, fullscreen and casting are outside this proof.

## Plex Web playback

The [direct frame reader](../../docs/standard-extension.md#frame-playback-limits) works with a compatible, readable carrier. Use the same saved viewing key in the local Plex Web player or on [hosted Plex Web](https://app.plex.tv/desktop/). Open the authorized library, choose the item and play from the beginning. A browser permission change may require reloading the tab. Choose **Play video** in the same area if the browser requires it. See the [playback checks and local two-profile test](TEST-MATRIX.md#what-has-been-checked) for the tested versions and scope.

### Local Plex Web fallback

The standard package can use an approved, same-origin MP4 in the local Plex Web application. Start with the [visible-frame flow](../../docs/standard-extension.md#owner). For a signed-store fallback use an immutable, silent, clock-matched Direct Play item. A library operator can calculate its public item handle offline from the public server identifier, numeric rating key and query-free MP4 part path issued by their own server.

```sh
python publish_plex.py "$MACHINE_ID" "$RATING_KEY" "$PART_PATH"
```

The path must have the form `/library/parts/4/1779270000/file.mp4`. Never enter a token, media URL, cookie or account information. In **Library fallback** enter the local HTTPS origin, printed handle and presentation duration. The same field accepts the normal Jellyfin item ID for Jellyfin. Keep private media URLs and query strings out of Admin. Pairing is optional. If direct reading is enabled on that site, a positive Grid match takes precedence and any grant denial is final.

This integration covers only the local details route with one compatible Direct Play source. Hosted Plex, transcodes through this adapter, and account or server setup are outside this flow. The adapter uses the same storage and grant checks as a stock Jellyfin pairing.

## Authenticated streaming limits

Above 32 MiB the in-page player requires Media Source Extensions and a supported indexed progressive MP4 with a single H.264 track and at most one AAC track. MP4Box.js parses the verified movie index and supplies the fragments. The extension checks each required ODRB record with the existing Web Crypto code before passing it to the isolated frame. Seeking starts at a sync sample. The player keeps a short forward window and trims old media. The index, fragment workspace and browser buffers still consume memory. This is not a fixed process memory guarantee. Limits include a 6 MiB movie index, 500,000 samples per track and 4 MiB sample bounds. Unsupported large tracks cannot fall back to a full download. An authentication failure stops the private session. Existing link expiry and grant limits still apply.
