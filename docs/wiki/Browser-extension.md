[VEIL](README.md) / **Playback** / Browser extension

## Play a VEIL video in the original player

[Toolbar preview](#toolbar-preview) · [Install 0.6.0](../../integrations/browser-extension/README.md#install-in-a-dedicated-test-profile) · [Install 0.5.7](#download-and-install) · [First playback](#first-playback-check) · [Troubleshooting](#troubleshooting)

VEIL runs in desktop Chrome and Firefox 142+. The [0.5.7 download](https://github.com/SaintNick1214/veil/releases/tag/browser-extension-v0.5.7) keeps the vault in the toolbar and opens the video creator in a dedicated tab. These unsigned packages are separate from VEIL Desktop 6.2.0. They have no store installation or automatic updates.

Earlier releases played authorized Grid uploads on **[YouTube](YouTube.md)** and **[Plex Web](#plex-web)**. VEIL reads visible video frames locally, so another website can work without a site-specific integration. Try [the same short test](#first-playback-check) on each new player or rendition.

You need permission to watch the video, a **VEIL Grid carrier** containing an ODRB v2 movie and either the matching viewing key or an invitation from its owner. The carrier is the silent block pattern a viewer sees without access. VEIL does not unlock ordinary videos, protected streams or private accounts.

### Browser extension 0.6.0

[Download the unsigned preview](https://github.com/SaintNick1214/veil/releases/tag/browser-extension-v0.6.0). For short [YouTube videos](YouTube.md#youtube-playback-in-060) use the [Transcode Grid companion](../Transcode-Grid.md) with `hd60`. Choose **1080p60** on the desktop watch page and restart from zero at normal speed. Auto and 720p failed on both tested uploads. Long-form YouTube playback remains unverified.

The [new reader and optional script](../Panel-Grid.md) work together for hosts that preserve a 1920×1080 AV1 file. Start with the [eight-second Orbit example](../../static/orbit.mp4). Keep your .veilkey away from the host. The same file and password authorize either Grid format for that export. Standard Grid remains the default. The 0.5.7 download below cannot read either Panel Grid or Transcode Grid.

### Toolbar preview

[Build and install 0.5.7 from source](https://github.com/SaintNick1214/veil/blob/browser-extension-v0.5.7/integrations/browser-extension/README.md#build-from-this-checkout). The screenshots below show the earlier toolbar with sample data. The current toolbar also offers **Encrypt video** and **Open access file**.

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

For 0.6.0, [use a dedicated profile](../../integrations/browser-extension/README.md#install-in-a-dedicated-test-profile) and start with [Orbit](../Panel-Grid.md). The links below are specific to 0.5.7. Keep your profile and unpacked location stable for an upgrade. Use the checksums for the version you download.

The extension requests access to **all HTTP and HTTPS websites** to find visible Grid videos. Use a dedicated profile for testing. You can pause detection in VEIL or limit website access in the browser. Read the [privacy policy](https://github.com/SaintNick1214/veil/blob/browser-extension-v0.5.7/integrations/browser-extension/PRIVACY.md).

| Desktop browser | Installation |
| --- | --- |
| Chrome | Download the [Chrome ZIP](https://github.com/SaintNick1214/veil/releases/download/browser-extension-v0.5.7/VEIL-0.5.7-chrome-review.zip) and extract it into a folder you can keep. Open `chrome://extensions`, switch on **Developer mode**, choose [Load unpacked](https://developer.chrome.com/docs/extensions/get-started/tutorial/hello-world) and select the folder containing `manifest.json`. |
| Firefox 142 or later | Save the [Firefox XPI](https://github.com/SaintNick1214/veil/releases/download/browser-extension-v0.5.7/VEIL-0.5.7-firefox-review.xpi) to disk. Use **Save Link As** if Firefox tries to install it directly. Open `about:debugging#/runtime/this-firefox` and choose [Load Temporary Add-on](https://extensionworkshop.com/documentation/develop/temporary-installation-in-firefox/). Select the XPI. Load it again after restarting Firefox. A permanent installation in standard Firefox requires [Mozilla signing](https://extensionworkshop.com/documentation/publish/signing-and-distribution-overview/). |

Compare the file’s SHA-256 digest with [SHA256SUMS.txt](https://github.com/SaintNick1214/veil/releases/download/browser-extension-v0.5.7/SHA256SUMS.txt) before loading it. Use `shasum -a 256 filename` on macOS, `sha256sum filename` on Linux or `Get-FileHash filename -Algorithm SHA256` in PowerShell. Replace `filename` with the file you downloaded. Stop if the digest differs. The [tagged source](https://github.com/SaintNick1214/veil/archive/refs/tags/browser-extension-v0.5.7.zip) and [build steps](https://github.com/SaintNick1214/veil/blob/browser-extension-v0.5.7/integrations/browser-extension/README.md#build-from-this-checkout) are available separately.

### First playback check

Start with a short video. The [toolbar examples](#toolbar-preview) show the key and grant review screens.

1. Pause at the start of the authorized video. Open VEIL from the toolbar. Create a vault with a unique password of at least eight characters or unlock your existing vault.
2. Choose **Open access file** for a `.veilkey` and enter the video password. Or choose **Add access**, paste a key or invitation, check the video ID or the issuer and sites, then select **Save key to vault** or **Trust and save**.
3. Close the popup and leave the vault unlocked. Reload the video page, play from the beginning and keep the video visible. Press **Play video** if asked. Check the picture and sound at the original URL and seek back a few seconds.

On a page where VEIL has access, click a real `veil://` invitation or select a complete `ODRK2` key in page text and right-click **Add to VEIL**. Keep the source page open. Unlock through the toolbar if needed, review the details in the extension tab and confirm before saving. The extension registers no system protocol. Use **Add access** if the browser or app cannot route the link.

**A saved viewing key works across readable copies of that movie.** The owner cannot revoke a key you already hold. A grant checks the issuer at each new session and covers only the listed sites. Revocation can stop new sessions. It cannot recall a key already issued. Paste credentials only in VEIL, never in the host’s search bar, comments or support logs.

### Plex Web

Open the item in the local Plex Web app or [hosted Plex Web](https://app.plex.tv/desktop/) and start at the beginning. Prefer **Original** quality and **Direct Play** where available. A transcode can damage the encoded pattern. If the browser pauses after the picture changes, press **Play video**. Try a short seek using the Plex timeline.

A matching offline key needs no Plex item registration. The optional [paired-library fallback](https://github.com/SaintNick1214/veil/blob/browser-extension-v0.5.7/integrations/browser-extension/README.md#local-plex-web-fallback) is a separate path for local Plex Web. Native Plex apps and casting are outside the extension.

### Try another player

Open the page that hosts the video directly. VEIL needs a visible HTML video in the top-level page, browser permission to read its frames and enough intact Grid data. A native MP4 or a web player using HLS can work. An embedded player, inaccessible cross-origin video, protected media or heavy transcoding can prevent recovery. A successful test covers the rendition you played.

### Troubleshooting

| Symptom | What to do |
| --- | --- |
| **Website access needed** after a Firefox update | Select **Allow access to all websites** and review Firefox’s prompt. If you prefer limited access, allow the intended site in the browser. Reload open video pages. Granting access preserves saved keys and the pause setting. |
| Only blocks, a badge or a replay notice | Unlock the vault, check that detection is running and confirm the key or the exact site on the grant. Start at the beginning with one visible video playing. A badge indicates detection only. |
| Missing groups or a seek that stops | Leave the tab in the foreground, let more frames arrive and try a short backward seek. Restart at a stable higher quality if possible. Skipping unread data or switching renditions can interrupt recovery. |
| Picture but no sound | The public grid has no audible soundtrack. After VEIL restores the picture, press **Play video** if prompted and check the volume. If needed, ask the owner to check the original for an AAC track. |
| Access denied or no connection to the issuer | Check the issuer with the owner. An expired, used or revoked invitation may require a fresh invitation or grant. Browser permission cannot extend a grant. |
| Frames are unreadable | Ask the owner for a compatible copy or a [Watch link](Watch.md). Respect the browser’s access decision. |

**Pause detection on all websites** stops automatic checks. Resume detection before trying again. Use **Lock** to end playback and **Forget key** to remove a saved key. **Forget device** removes a local enrollment. Ask the owner to revoke an old device separately.

### For the owner

For **offline access**, choose **Encrypt video** in the unlocked toolbar. Select an authorized H.264 MP4 with or without AAC sound, choose a unique video password and select **Encrypt and save key**. VEIL protects the entire original. Both MP4 download speeds preserve any AAC soundtrack for authorized playback and use the same two repair frames per 24 data frames as Admin’s default Grid mode. Download an encrypted MP4 and the access file separately before closing the tab. Keep the original. Share the access file privately and the password through another channel. **Reveal viewing key** requires fresh vault password confirmation and is available only for keys you generated. [Local tools and limits](https://github.com/SaintNick1214/veil/blob/browser-extension-v0.5.7/integrations/browser-extension/LOCAL-TOOLS.md)

For **revocable access**, use Admin from the [0.5.7 source tree](https://github.com/SaintNick1214/veil/archive/refs/tags/browser-extension-v0.5.7.zip) with Grid and a [trusted HTTPS issuer](https://github.com/SaintNick1214/veil/blob/browser-extension-v0.5.7/docs/standard-extension.md#owner). The desktop 6.2.0 download predates this workflow. In **Sharing → Encrypt a video**, choose **Build an encrypted MP4** and **Match the original duration**. Select **Encrypt and register**, then **Download encrypted MP4**. This form keeps the key with the issuer. Preserve the original and the issuer backup.

Test the delivered rendition before sharing it. For a direct grant, choose one video, select **Standard extension** in **Create invite** and enter the exact HTTPS page origins in **Direct video sites**. Omit paths and trailing slashes. Send a fresh invitation privately to each browser profile.

[Compatibility](Compatibility.md) · [Playback tests](https://github.com/SaintNick1214/veil/blob/browser-extension-v0.5.7/integrations/browser-extension/TEST-MATRIX.md#what-has-been-checked) · [Key safety](Security.md)
