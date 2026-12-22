[VEIL](README.md) / **Playback** / Browser extension

## Play a VEIL video in the original player

[Toolbar preview](#toolbar-preview) · [Install 0.5.6](#download-and-install) · [First playback with 0.5.6](#first-playback-check) · [Troubleshooting](#troubleshooting)

VEIL runs in desktop Chrome and Firefox 142+. The [0.5.6 download](https://github.com/SaintNick1214/veil/releases/tag/browser-extension-v0.5.6) uses a separate vault tab. The **0.5.6.2 preview** on `main` keeps everything in the toolbar. Both are unsigned developer builds, separate from VEIL Desktop 6.2.0, with no store installation or automatic updates.

Playback is confirmed on **[YouTube](YouTube.md)** and **[Plex Web](#plex-web)**. VEIL reads visible video frames locally, so another website can work without a site-specific integration. Try [the same short test](#first-playback-check) on each new player or rendition.

You need permission to watch the video, a **VEIL Grid carrier** containing an ODRB v2 movie and either the matching viewing key or an invitation from its owner. The carrier is the silent block pattern a viewer sees without access. VEIL does not unlock ordinary videos, protected streams or private accounts.

### Toolbar preview

[Build and install 0.5.6.2 from source](https://github.com/SaintNick1214/veil/blob/7596306d2909e459498f445ac906b9bb4b90f8fc8fe39ccb65f31497c05fb5b2/integrations/browser-extension/README.md#build-from-this-checkout). The Chrome and Firefox screenshots below use sample data. Both browsers support viewing keys and invitations.

**1. Open VEIL in the toolbar.** Create a unique local password of at least 8 characters or unlock your vault with the full existing password. Choose **Add access** and paste one item into **Grant link or viewing key**.

**2. Review what you’re saving.** For a **viewing key**, check the video ID and choose **Save key to vault**, as shown in Chrome. The key works offline for readable copies of the matching movie. The owner cannot revoke it.

<p align="center">
  <img src="https://raw.githubusercontent.com/SaintNick1214/veil/7596306d2909e459498f445ac906b9bb4b90f8fc8fe39ccb65f31497c05fb5b2/integrations/browser-extension/screenshots/chrome-add.png" width="320" alt="Chrome’s Add access screen with the empty Grant link or viewing key field">
  &nbsp;
  <img src="https://raw.githubusercontent.com/SaintNick1214/veil/7596306d2909e459498f445ac906b9bb4b90f8fc8fe39ccb65f31497c05fb5b2/integrations/browser-extension/screenshots/chrome-review.png" width="320" alt="Chrome’s viewing key review shows the video ID and the Save key to vault button">
</p>

For an **invitation**, confirm the issuer and each **Visible frames** site with the owner before choosing **Trust and save**. Each new playback session needs the issuer’s approval.

**3. Play on the original page.** Leave the vault unlocked and close the popup. Reload the page and play from the beginning. Select **Play video** if prompted. Check for the restored picture and sound in the same player, then seek back a few seconds. Reopen VEIL to see which grant or key is in use. The Firefox examples show the grant review and playback status.

<p align="center">
  <img src="https://raw.githubusercontent.com/SaintNick1214/veil/7596306d2909e459498f445ac906b9bb4b90f8fc8fe39ccb65f31497c05fb5b2/integrations/browser-extension/screenshots/firefox-grant-review.png" width="320" alt="Firefox’s grant review lists the issuer and approved playback sites above Trust and save">
  &nbsp;
  <img src="https://raw.githubusercontent.com/SaintNick1214/veil/7596306d2909e459498f445ac906b9bb4b90f8fc8fe39ccb65f31497c05fb5b2/integrations/browser-extension/screenshots/firefox-playing.png" width="320" alt="Firefox shows Playing in the original video position, the grant for this video and the Stop playback control">
</p>

Search **My vault** by video ID, issuer or site. **Auto-lock** defaults to 15 minutes of inactivity. Playing a private video keeps the vault unlocked. **Lock** stops playback immediately. Use **Settings** to pause detection.

If **Website access needed** appears, [check browser permissions](#troubleshooting). Website access leaves the vault lock and the owner’s approved sites unchanged.

[See all nine toolbar screenshots](https://github.com/SaintNick1214/veil/blob/7596306d2909e459498f445ac906b9bb4b90f8fc8fe39ccb65f31497c05fb5b2/integrations/browser-extension/README.md#toolbar-screenshots)

### Download and install

The [0.5.6 download](https://github.com/SaintNick1214/veil/releases/tag/browser-extension-v0.5.6) uses a vault tab. Both versions request access to **all HTTP and HTTPS websites** to find visible Grid videos. Use a dedicated profile to keep it separate from everyday browsing. You can pause detection in VEIL or limit website access in the browser.

| Desktop browser | Installation |
| --- | --- |
| Chrome | Download the [Chrome ZIP](https://github.com/SaintNick1214/veil/releases/download/browser-extension-v0.5.6/VEIL-0.5.6-chrome-review.zip) and extract it into a folder you can keep. Open `chrome://extensions`, switch on **Developer mode**, choose [Load unpacked](https://developer.chrome.com/docs/extensions/get-started/tutorial/hello-world) and select the folder containing `manifest.json`. |
| Firefox 142 or later | Save the [Firefox XPI](https://github.com/SaintNick1214/veil/releases/download/browser-extension-v0.5.6/VEIL-0.5.6-firefox-review.xpi) to disk. Use **Save Link As** if Firefox tries to install it directly. Open `about:debugging#/runtime/this-firefox` and choose [Load Temporary Add-on](https://extensionworkshop.com/documentation/develop/temporary-installation-in-firefox/). Select the XPI. Load it again after restarting Firefox. A permanent installation in standard Firefox requires [Mozilla signing](https://extensionworkshop.com/documentation/publish/signing-and-distribution-overview/). |

Compare the file’s SHA-256 digest with [SHA256SUMS.txt](https://github.com/SaintNick1214/veil/releases/download/browser-extension-v0.5.6/SHA256SUMS.txt) before loading it. Use `shasum -a 256 filename` on macOS, `sha256sum filename` on Linux or `Get-FileHash filename -Algorithm SHA256` in PowerShell. Replace `filename` with the file you downloaded. Stop if the digest differs. The [tagged source](https://github.com/SaintNick1214/veil/archive/refs/tags/browser-extension-v0.5.6.zip) and [build steps](https://github.com/SaintNick1214/veil/blob/browser-extension-v0.5.6/integrations/browser-extension/README.md#build-from-this-checkout) are available separately.

### First playback check

These steps are for the **0.5.6 download**. The [toolbar preview](#toolbar-preview) has its own setup steps.

1. Open the original video page and pause at the start. Open **VEIL** from the extensions menu. Under **Device vault**, create and confirm a passphrase of at least 12 characters, or unlock your existing vault.
2. In **Shared access → Grant link or viewing key**, paste one item. With a matching `ODRK2` key from a `.odrk` file, choose **Save key to vault**. With a one-use invitation, check the issuer and the exact **Visible frames** sites with the owner, then choose **Trust and save**.
3. Leave the vault tab open and unlocked. Reload the video page and play from the beginning. Keep the video visible. If asked, press **Play video** in the same area. The picture should replace the blocks at the same URL and position. Listen for the original audio and seek back a few seconds.

**A saved viewing key works across readable copies of that movie.** The owner cannot revoke a key you already hold. A grant checks the issuer at each new session and covers only the listed sites. Revocation can stop new sessions. It cannot recall a key already issued. Paste credentials only in VEIL, never in the host’s search bar, comments or support logs.

### Plex Web

Open the item in the local Plex Web app or [hosted Plex Web](https://app.plex.tv/desktop/) and start at the beginning. Prefer **Original** quality and **Direct Play** where available. A transcode can damage the encoded pattern. If the browser pauses after the picture changes, press **Play video**. Try a short seek using the Plex timeline.

A matching offline key needs no Plex item registration. The optional [paired-library fallback](https://github.com/SaintNick1214/veil/blob/browser-extension-v0.5.6/integrations/browser-extension/README.md#local-plex-web-fallback) is a separate path for local Plex Web. Native Plex apps and casting are outside the extension.

### Try another player

Open the page that hosts the video directly. VEIL needs a visible HTML video in the top-level page, browser permission to read its frames and enough intact Grid data. A native MP4 or a web player using HLS can work. An embedded player, inaccessible cross-origin video, protected media or heavy transcoding can prevent recovery. A successful test covers the rendition you played.

### Troubleshooting

| Symptom | What to do |
| --- | --- |
| **Website access needed** after a Firefox update | Select **Allow access to all websites** and review Firefox’s prompt. If you prefer limited access, allow the intended site in the browser. Reload open video pages. Granting access preserves saved keys and the pause setting. |
| Only blocks, a badge or a replay notice | Unlock the vault, check that detection is running and confirm the key or the exact site on the grant. Start at the beginning with one visible video playing. A badge indicates detection only. |
| Missing groups or a seek that stops | Leave the tab in the foreground, let more frames arrive and try a short backward seek. Restart at a stable higher quality if possible. Skipping unread data or switching renditions can interrupt recovery. |
| Picture but no sound | Check that the original includes audio, unmute the player and press **Play video** if prompted. The carrier itself is silent. |
| Access denied or no connection to the issuer | Check the issuer with the owner. An expired, used or revoked invitation may require a fresh invitation or grant. Browser permission cannot extend a grant. |
| Frames are unreadable | Ask the owner for a compatible copy or a [Watch link](Watch.md). Respect the browser’s access decision. |

**Pause detection on all websites** stops automatic checks. Resume detection before trying again. In the toolbar preview, use **Lock** to end playback and **Forget key** to remove a saved key. In 0.5.6, use **Lock & close movie** and **Forget**. **Forget device** removes a local enrollment. Ask the owner to revoke an old device separately.

### For the owner

Use Admin from the [0.5.6 source tree](https://github.com/SaintNick1214/veil/archive/refs/tags/browser-extension-v0.5.6.zip) with Grid and a [trusted HTTPS issuer](https://github.com/SaintNick1214/veil/blob/browser-extension-v0.5.6/docs/standard-extension.md#owner). The desktop 6.2.0 download predates this workflow. In **Sharing → Encrypt a video**, choose **Build an encrypted MP4** and **Match the original duration**. Select **Encrypt and register**, then **Download encrypted MP4**. This form keeps the key with the issuer. Preserve the original and the issuer backup.

Test the delivered rendition before sharing it. For a direct grant, choose one video, select **Standard extension** in **Create invite** and enter the exact HTTPS page origins in **Direct video sites**. Omit paths and trailing slashes. Send a fresh invitation privately to each browser profile.

[Compatibility](Compatibility.md) · [Playback tests](https://github.com/SaintNick1214/veil/blob/browser-extension-v0.5.6/integrations/browser-extension/TEST-MATRIX.md#what-has-been-checked) · [Key safety](Security.md)
