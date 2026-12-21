[VEIL](README.md) / **Playback** / Extension 0.5.2 preview

## Watch a VEIL video on YouTube

**Source preview for desktop browsers.** In Firefox, a VEIL-encrypted Grid upload has played with sound and seeking in the original YouTube player area. The watch URL stays the same. You might see the silent block pattern first while VEIL reads the visible frames and checks the recovered video.

You need permission to view the upload, a **VEIL Grid carrier containing an ODRB v2 movie**, and its matching viewing key or a direct invitation from the owner. Use the normal HTTPS watch page. VEIL cannot unlock ordinary videos, read protected streams or grant access to a private page.

### Build and install

The VEIL 6.2.0 downloads do not include the extension. Use the [0.5.2 source ZIP](https://github.com/SaintNick1214/veil/archive/6937256dd9f95f7bf8d9f18de8b0b201b0d275c6d44700832c74f06e01e873af.zip) from [`feature/veil-youtube-0.5.2`](https://github.com/SaintNick1214/veil/tree/feature/veil-youtube-0.5.2). Extract it and open a terminal in the folder containing `package.json`. With Python 3.12+, Node.js 24 and npm, run these commands in a POSIX shell. Choose a fresh output directory each time.

```sh
npm ci --ignore-scripts --no-audit --no-fund
python3 integrations/browser-extension/build.py build/standard --standard
(cd build/standard && shasum -a 256 -c SHA256SUMS.txt)
```

Both packages should report `OK`. Use a separate test profile. These are unsigned review builds with no store installation or automatic updates.

| Desktop browser | Install the review build |
| --- | --- |
| **Firefox 142+** | Open `about:debugging#/runtime/this-firefox`, choose **Load Temporary Add-on** and select `build/standard/VEIL-0.5.2-firefox-review.xpi`. [Load it again after restarting Firefox](https://extensionworkshop.com/documentation/develop/temporary-installation-in-firefox/). Normal permanent installs require [Mozilla signing](https://extensionworkshop.com/documentation/publish/signing-and-distribution-overview/). |
| **Chrome** | At `chrome://extensions`, enable **Developer mode**, choose [Load unpacked](https://developer.chrome.com/docs/extensions/get-started/tutorial/hello-world) and select `build/standard/chrome/`, the folder containing `manifest.json`. The build also writes `VEIL-0.5.2-chrome-review.zip`. |

The Firefox observation covers one upload. Verify each rendition separately. Chrome playback on YouTube, live grant revocation there and hosted Plex need separate checks. This preview targets desktop Firefox and Chrome only.

### First playback check

1. Open the authorized YouTube watch page and pause at the start. Choose **VEIL** from the browser’s extensions menu. In **Device vault**, enter and confirm a local passphrase of at least 12 characters, then choose **Create vault**. For an existing vault, choose **Unlock vault**.
2. Paste **one** item into **Shared access → Grant link or viewing key** in the extension. Check the addresses below and approve the browser permission prompt only if they match.
3. Keep the vault tab open and unlocked. Return to the same watch page, reload it and play from the beginning. Keep the video visible. Choose **Play video** in the same area if prompted. When the picture appears, listen for the original audio and seek back a few seconds. Playback should resume in the same rectangle.

| What you have | What to check before saving |
| --- | --- |
| A viewing key | Paste the single line of `ODRK2` text from the matching `.odrk` file. Verify **Save key and enable** shows the watch site, normally `https://www.youtube.com`. This key works on enabled sites for this movie without a grant service. The owner cannot revoke it. |
| A one-use grant link | Verify the issuer with the owner and look for the exact watch origin under **Visible frames**. Choose **Trust and save**. Each new grant-based session needs the issuer. A new profile needs its own invitation. |

Keep keys and invitations out of the watch page, address bar, comments, screenshots and support logs. **Lock & close movie** stops playback. Use **Forget** for a saved key or **Forget device** for a local enrollment. Ask the owner to revoke an old device separately.

### For the owner

Use the same source version of Admin with Grid and a trusted HTTPS issuer. In **Sharing → Encrypt a video**, choose an MP4 you own, leave **Build an encrypted MP4** checked and select **Match the original duration** for a custom player. Choose **Encrypt and register**, then **Download encrypted MP4**. Preserve the original and your issuer backup. This form keeps the new key with the issuer and does not export an offline key file.

If you can publish the carrier under the host’s rules, check the resulting rendition before sharing. Create an individual video grant. In **Create invite**, select **Standard extension** and enter the exact HTTPS watch origin in **Direct video sites**, without paths or a trailing slash. Send a fresh invite privately for each browser profile. Revocation can stop new key requests. It cannot recall an independent key or end a session that already received one.

### Troubleshooting

| What you see | What to do |
| --- | --- |
| No VEIL action after a restart | Reload the temporary XPI in the same Firefox profile. Reopen VEIL and unlock the vault. |
| Only blocks or a badge | Check the key or grant and exact HTTPS site. A badge shows detection only. For a manual key, open VEIL from the page and choose **Enable detection including visible Grid frames**. If only ordinary detection is active, disable it first. A site switch cannot expand a grant. |
| Waiting for intact packets or incomplete groups | Keep one video playing in the foreground from the start. Try a stable higher-quality rendition if available. Transcoding, dropped frames or a jump over unread data can prevent recovery. |
| The browser refused canvas access | Stop there. Ask for an authorized compatible copy or a [Watch link](Watch.md). |
| Access denied or issuer unreachable | Check the issuer with the owner. Used, expired or revoked access may require a new grant or invitation. |
| Quiet playback or a failed seek | Check that the original has audio, unmute the player and press **Play video** if prompted. Allow recovery to finish before a long seek. Replay from the start if needed. |

[Compatibility](Compatibility.md) · [Other playback issues](Troubleshooting.md) · [Keep keys private](Security.md)
