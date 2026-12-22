[VEIL](README.md) / **Playback** / Extension toolbar preview

## Watch a VEIL video on YouTube

**Source preview for desktop browsers.** The owner confirmed playback of one VEIL Grid upload with sound and seeking in the original YouTube player area on Firefox and Chrome using 0.5.2. The watch URL stays the same. You might see the silent block pattern first while VEIL reads the visible frames and checks the recovered video.

You need permission to view the upload, a **VEIL Grid carrier containing an ODRB v2 movie**, and its matching viewing key or a direct invitation from the owner. Use the normal HTTPS watch page. VEIL cannot unlock ordinary videos, read protected streams or grant access to a private page.

### Build and install

The VEIL 6.2.0 downloads do not include the extension. Use a checkout of this toolbar preview. Open a terminal in the folder containing `package.json`. With Python 3.12+, Node.js 24 and npm, run these commands in a POSIX shell. Choose a fresh output directory each time.

```sh
npm ci --ignore-scripts --no-audit --no-fund
python3 integrations/browser-extension/build.py build/standard --standard
(cd build/standard && shasum -a 256 -c SHA256SUMS.txt)
```

Both packages should report `OK`. Use a separate test profile. These are unsigned review builds with no store installation or automatic updates.

| Desktop browser | Install the review build |
| --- | --- |
| **Firefox 142+** | Open `about:debugging#/runtime/this-firefox`, choose **Load Temporary Add-on** and select `build/standard/VEIL-0.5.6.2-firefox-review.xpi`. [Load it again after restarting Firefox](https://extensionworkshop.com/documentation/develop/temporary-installation-in-firefox/). Normal permanent installs require [Mozilla signing](https://extensionworkshop.com/documentation/publish/signing-and-distribution-overview/). |
| **Chrome** | At `chrome://extensions`, enable **Developer mode**, choose [Load unpacked](https://developer.chrome.com/docs/extensions/get-started/tutorial/hello-world) and select `build/standard/chrome/`, the folder containing `manifest.json`. The build also writes `VEIL-0.5.6.2-chrome-review.zip`. |

This preview requests access to all HTTP and HTTPS websites at installation. If **Website access needed** appears in the vault after an update, choose **Allow access to all websites** and confirm the browser prompt. Reload pages that were open during the update. Use **Settings → Pause detection on all websites** to stop automatic checks.

The YouTube result covers one upload. Verify new renditions, browser versions and online grant revocation separately. The owner also confirmed [local and hosted Plex Web playback](../../integrations/browser-extension/README.md#plex-web-playback) in both browsers with 0.5.5.

### First playback check

1. Open the authorized YouTube watch page and pause at the start. Choose **VEIL** from the browser’s extensions menu. In the popup, enter and confirm a unique local password of at least 8 characters, then choose **Create vault**. For an existing vault, choose **Unlock vault**.
2. Paste **one** item into **Add access → Grant link or viewing key** in the extension. For an invitation, check the issuer and site addresses before approving it.
3. Close the popup. Reload the same watch page and play from the beginning. Keep the video visible. Choose **Play video** in the same area if prompted. When the picture appears, listen for the original audio and seek back a few seconds. Playback should resume in the same rectangle.

| What you have | What to check before saving |
| --- | --- |
| A viewing key | Paste `ODRK2` text from the matching `.odrk` file and choose **Save key to vault**. This key works on websites where your browser can read that carrier without a grant service. The owner cannot revoke it. |
| A one-use grant link | Verify the issuer with the owner and look for the exact watch origin under **Visible frames**. Choose **Trust and save**. Each new grant-based session needs the issuer. A new profile needs its own invitation. |

Keep keys and invitations out of the watch page, address bar, comments, screenshots and support logs. Open the toolbar again to see playback details. **Lock** ends private playback. Select a saved entry and choose **Forget key** or **Forget device** to remove it locally. Ask the owner to revoke an old device separately.

### For the owner

Use the same source version of Admin with Grid and a trusted HTTPS issuer. In **Sharing → Encrypt a video**, choose an MP4 you own, leave **Build an encrypted MP4** checked and select **Match the original duration** for a custom player. Choose **Encrypt and register**, then **Download encrypted MP4**. Preserve the original and your issuer backup. This form keeps the new key with the issuer and does not export an offline key file.

If you can publish the carrier under the host’s rules, check the resulting rendition before sharing. Create an individual video grant. In **Create invite**, select **Standard extension** and enter the exact HTTPS watch origin in **Direct video sites**, without paths or a trailing slash. Send a fresh invite privately for each browser profile. Revocation can stop new key requests. It cannot recall an independent key or end a session that already received one.

### Troubleshooting

| What you see | What to do |
| --- | --- |
| No VEIL action after a restart | Reload the temporary XPI in the same Firefox profile. Reopen VEIL and unlock the vault. |
| Website access needed | Open the toolbar. Check what will change and approve the browser prompt if you want VEIL to detect videos on all websites. Declining keeps your saved access. Reopen VEIL to try again. |
| Only blocks or a badge | Check the key or grant and exact HTTPS site. A badge shows detection only. Confirm that website access is granted and detection is running. Reload the page. Website access cannot expand a grant. |
| Waiting for intact packets or incomplete groups | Keep one video playing in the foreground from the start. Try a stable higher-quality rendition if available. Transcoding, dropped frames or a jump over unread data can prevent recovery. |
| The browser refused canvas access | Stop there. Ask for an authorized compatible copy or a [Watch link](Watch.md). |
| Access denied or issuer unreachable | Check the issuer with the owner. Used, expired or revoked access may require a new grant or invitation. |
| Quiet playback or a failed seek | Check that the original has audio, unmute the player and press **Play video** if prompted. Allow recovery to finish before a long seek. Replay from the start if needed. |

[Compatibility](Compatibility.md) · [Other playback issues](Troubleshooting.md) · [Keep keys private](Security.md)
