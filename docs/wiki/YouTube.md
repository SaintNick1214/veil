[VEIL](README.md) / [Browser extension](Browser-extension.md) / **YouTube**

## Watch a VEIL video on YouTube

**[VEIL Browser Extension 0.5.6](https://github.com/SaintNick1214/veil/releases/tag/browser-extension-v0.5.6)** can restore an authorized VEIL Grid upload in the original YouTube player. The watch URL stays the same. The video may show the silent block pattern briefly while VEIL reads and verifies the frames.

### Build and install

[Download and install the Chrome ZIP or Firefox XPI](Browser-extension.md#download-and-install). The packages are unsigned. To build them yourself, follow the [0.5.6 source instructions](https://github.com/SaintNick1214/veil/blob/browser-extension-v0.5.6/integrations/browser-extension/README.md#build-from-this-checkout). No YouTube account credentials belong in the extension.

In the [0.5.6.2 toolbar preview](Browser-extension.md#toolbar-preview) from `main`, create or unlock the vault in the popup. Choose **Add access** and review the key or invitation before saving it. Close the popup, reload the watch page and play from the beginning.

### First playback check

For the **0.5.6 download**, follow these steps.

1. Open the authorized video on its normal YouTube watch page. Pause at the start and open **VEIL** from the toolbar.
2. Create or unlock **Device vault**. In **Shared access**, save the matching `ODRK2` key or verify and accept a direct invitation. For a grant, check that the **Visible frames** list includes the exact page origin, normally `https://www.youtube.com`.
3. Leave the 0.5.6 vault tab open and unlocked. Reload the watch page and play from the beginning. Select **Play video** if asked. Check for the original picture and sound in the same area, then seek back a few seconds.

### Troubleshooting

- **Still seeing blocks?** Check [website permissions and detection](Browser-extension.md#troubleshooting). Keep one visible video playing in the foreground from the beginning.
- **Only one quality setting works?** YouTube can re-encode each rendition differently. Try a stable higher quality through the normal player controls. A successful check on one upload does not guarantee every rendition.
- **The browser cannot read the video?** Ask the owner for a compatible copy or a [Watch link](Watch.md).

### For the owner

Follow the [Grid export and sharing steps](Browser-extension.md#for-the-owner). Test the processed upload before issuing an invitation. Use the page origin in **Direct video sites**, without the watch path or query string. Keep keys and invitations out of video descriptions and comments.

VEIL supplies no YouTube upload or download adapter. Use only content you are authorized to publish and view.

[Plex Web](Browser-extension.md#plex-web) · [Other players](Browser-extension.md#try-another-player) · [Compatibility](Compatibility.md)
