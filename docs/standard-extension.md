# Standard extension for self-hosted owners

One package serves independent HTTPS owners in desktop Chrome and Firefox 142+. A recipient can save a private invitation or a viewing key in a browser profile. That invitation can cover several approved sites for the same video. The extension has no built-in owner or library. Watch, the pinned builds and manual offline playback remain available.

## Owner

1. Follow [HTTPS setup](sharing.md#connect-the-local-admin-portal-to-compose-over-https). Keep the authorization service separate from media hosting. Use valid certificates and keep request bodies, credentials, media queries and invitation values out of logs. Register the issuer in local Admin and verify it before entering credentials.
2. Under **Sharing**, choose an owned MP4, optional UTF-8 WebVTT file, and **Build an encrypted MP4**. For a library or custom player select **Match the original duration**. Choose the second Grid layer for small inputs where early recovery and additional repair frames are useful. Select **Encrypt and register**. Save the encrypted MP4 from **Videos**. Retain the original, encrypted object and service backup privately.
3. Serve the encrypted MP4 unchanged over HTTPS. For a library, add the file normally and require Direct Play. Confirm the site uses a compatible player and preserves the carrier. Keep the original URL for both recipients and nonrecipients.
4. Create a grant for the video. In the invitation form select **Standard extension** and enter the exact HTTPS page origins under **Direct video sites**, separated by spaces. For example, enter `https://video.example https://library.example:8443`. Leave out paths, player IDs, tokens, segment hosts and query strings. No item registration is needed for frame reading.
5. Set a short invitation lifetime and send the resulting link privately. Confirm the owner and site addresses with the recipient. Use a separate invitation for each device, profile and Watch enrollment. Create a new invitation when addresses change. Keep **Standard extension** clear for a legacy client.
6. **Revoke grant** stops future key issuance for all its devices. **Revoke device** stops one enrollment. A session that already received its key may finish. Revocation cannot recover downloaded keys or plaintext. Retire outstanding invitations when changing a deployment.

You can also import an existing ODRK2 file. Its existing manual key remains usable. An individual direct grant can cover a compatible Grid carrier even if the owner has no signed store locator. Watch, signed reads and library fallback need an independent, current locator. A collection invitation covers its authorized items on one store without disclosing the item list. Use an individual grant for direct recognition.

## Recipient

Use the standard package for your browser. An unsigned package requires a dedicated test profile. For Chrome, extract the review ZIP, enable Developer mode at `chrome://extensions` and select **Load unpacked** on the folder containing `manifest.json`. In Firefox use **This Firefox → Load Temporary Add-on** at `about:debugging` and select the unsigned XPI. A temporary Firefox installation must be loaded again after restart. Keep the profile private.

VEIL requests access to HTTP and HTTPS websites at installation. Firefox can retain only the earlier site permissions when updating a running add-on. Starting with 0.5.6 the vault checks what the browser actually granted. If you see **Website access needed**, select **Allow access to all websites** and confirm the browser prompt. If the browser has disabled VEIL, review its extension settings first. Reload video pages that were already open and play from the beginning. No per-site VEIL setup is needed. Granting website access preserves your saved keys and pause setting.

Open VEIL and choose a local vault passphrase of at least 12 characters, or unlock your existing vault. Paste your access text into **Shared access**.

- **Viewing key.** Paste an ODRK2 key, a Watch link with an embedded key, or a separate-key Watch link together with the matching key. Choose **Save key to vault**. You can do this before visiting any site. An offline key can restore the matching readable carrier across websites and remains usable after issuer revocation.
- **Online invitation.** Verify the issuer and playback sites with the owner, then choose **Trust and save**. A v2 link lists the approved origins. For a legacy v1 link or VEIL1 code, open VEIL from the intended HTTPS video page first. Pasting alone contacts no service. Accepting sends the one-time code and public device keys to the displayed issuer. Never paste a key or invitation into a media page or address bar.

Keep the vault tab unlocked. Open the video site, sign in normally and play the video from the beginning. Keep the video visible until verification completes. If prompted, press **Play** again over the original video. Browser autoplay preferences still apply. The restored picture appears inside an extension frame at the same URL and player rectangle. The vault tab manages access. A locked vault, missing grant, unreachable issuer or denial leaves the host carrier visible.

**Pause detection on all websites** ends active restoration and stops automatic checks until you resume. Use the browser's extension settings to manage website access. An installation permission cannot expand the sites, items or devices covered by an online grant. VEIL still checks the exact scheme, hostname and port. **Forget device** removes the enrollment from this browser. Forget saved offline entries separately. Ask the owner to revoke an old device before moving profiles. A new profile or extension identity may require a new invitation.

## Frame playback limits

- The page must permit the extension frame. Keep the target visible, readable and unprotected. If several videos are moving, the reader selects a unique largest eligible video and verifies the recovered identity. Standard custom-player placement follows the exact video rectangle. A custom clock must match the original within 250 ms.
- A complete set of intact packets must survive transcoding and frame pacing. The progressive reader accepts finite Grid envelopes and allocates ciphertext groups as they arrive. Backward seeking retains those groups until playback closes, so memory use grows with the video. Large in-page MP4s need a front index, H.264 and compatible audio.
- Recovery requires intact rows. Resizing, frame drops, transcoding or switching streams can prevent recovery. Start from the beginning and avoid skipping unread sections. During recovery the silent carrier can run a few seconds ahead to buffer the original from its beginning. On full verification the extension can realign that carrier once. An explicit viewer seek takes priority. A custom player can seek within a recovered prefix. Seeking past it can require a replay. In single-layer files where bytes arrive close to their playback deadlines, the picture may lag or skip samples and the player can close at the end of the carrier. Prefer early recovery or signed storage for those files.
- Small movies verify in full before presentation. Progressive movies use individually authenticated records and close on failed verification. WebVTT follows the movie records. Cues become available when that track verifies. Seek back to replay an early cue. Completion of the recovered object can precede the end of the carrier or its network transfer.
- A same-origin MediaSource player may use its ordinary authorized HLS delivery. VEIL reads the visible video only. It never requests a playlist, captures the screen, modifies the host player code or bypasses browser access controls. The same origin-clean canvas check applies to permitted cross-origin media. For YouTube and hosted Plex, verify each original page in a clean profile with and without the right access. Hosted playback depends on the rendition, the browser and the delivery path.

## Library fallback and existing playback

An owner can also [pair an immutable Direct Play item](../integrations/browser-extension/README.md#owner-setup-for-stock-jellyfin-web) in Admin. Use the public Jellyfin item ID or the [local Plex Web handle](../integrations/browser-extension/README.md#local-plex-web-fallback), the exact library origin and presentation duration. An item declaration alone cannot detect a replacement with identical public metadata. Maintain the item carefully.

Include that same site in **Direct video sites** to try frames first. A matching Grid candidate takes precedence. Denial, damage after recognition and failed authentication never trigger a second authorization path. An eligible pairing can supply signed storage playback after a negative frame probe, or on a site approved only for the pairing. If playback skips the first group, later rows can identify the format but cannot identify the movie. A library-only grant can still use the owner's exact item and duration association. Otherwise, replay from the beginning. **Remove pairing** blocks new paired requests. Revoke the grant to stop direct access too. The owner may continue using the first-party VEIL response metadata contract on unpaired signed storage.

## Trust and privacy

The extension keeps private device keys in profile-local extension storage. Keep the entire profile secure. Locking stops automatic playback in that tab. No records are synced. VEIL does not store a list of visited sites. Saved grants and public library mappings can reveal viewing interests to someone with profile access.

On websites where the browser grants access, VEIL checks visible top-level video locally in an isolated content script. It samples a small canvas and backs off after the initial check on ordinary videos. File URLs, browser pages, nested players, protected media and unreadable cross-origin frames are outside this path. Use HTTPS for online grants and library publications. An HTTP page can present a browser-readable Grid carrier for a saved offline key. It validates Grid packet headers and repair rows. A public video ID can select an existing enrollment, never an issuer. If more than one issuer matches the same frame scope, requests stop. A matching unlocked device sends its ID, proof and public asset ID to the owner. Direct issuance returns a wrapped key without a media URL. Signed fallback adds the approved library origin, item handle and duration. Its storage host sees encrypted object and range requests. These services can see normal network metadata.

The page can observe a change in presentation. A closed shadow root and cross-origin extension frame keep restored media and controls apart from page scripts. The frame shell alone is web-accessible. A one-use channel verifies the source tab and extension frame before playback data moves. The extension never provides page code with the invite, passphrase, private keys, decrypted bytes or restored captions. Media queries and library logins stay with the host.

## Reproduce

From the source root use Node 24, npm and Python 3.12 or later. Use a new output directory.

```sh
npm ci --ignore-scripts --no-audit --no-fund
python3 integrations/browser-extension/build.py build/standard --standard
python3 tests/standard_packages.py
(cd build/standard && shasum -a 256 -c SHA256SUMS.txt)
```

For the isolated browser test install the [browser and TLS test prerequisites](sharing-api.md#validation), build Grid, and set `VEIL_CHROME`, `VEIL_FF` and `VEIL_JELLY` as described in the [stock checks](../integrations/browser-extension/README.md#reproduce-the-stock-checks). Use a stock Jellyfin Web installation supporting Direct Play and disposable data. The Chrome recipient needs Linux with Xvfb, xauth, xdotool, NSS utilities and Chrome for Testing in a disposable environment. Never run automated permission keystrokes on a personal display. The Firefox test uses its own temporary profile and browser UI automation. Both tests use a one-day test CA isolated to test clients. No machine trust settings change.

```sh
python tests/sharing_standard.py --compose-issuer --packages build/standard firefox
VEIL_DISPOSABLE_XVFB=1 xvfb-run -a -s '-screen 0 1440x1024x24' python tests/sharing_standard.py --compose-issuer --packages build/standard chrome
```

Use a local Docker engine with Compose and a shared project build directory. The optional `--compose-issuer` flag starts a separate, loopback-only issuer container for each owner. Omit it to use an in-process issuer. The fixture initializes two independent owner applications, issuer databases, signed stores and stock Web libraries. It checks URL and rectangle, permissions, seek, captions, decoded audio, owner separation and live revocation.

Add `--large` to either `sharing_standard.py` command to test authenticated range playback. The second stock library uses a six-minute captioned file larger than 40 MiB. The test measures initial reads, seeks to 321 seconds and back to 2 seconds with the stock clock, checks the cue and audio at both positions, and waits for the browser to discard older buffered media. This measures the owner-paired store path. The separate direct-frame matrix below exercises recovery from the displayed carrier.

Use `--late-start` with the same command to skip the header on both players. The clean viewer should see a replay notice and the original carrier. Only the paired viewer can use the registered library item. After revocation, both replays must trigger a new authorization check with no key issued or additional protected media reads.

For an unsigned profile upgrade, append `--previous-packages build/previous` to each `sharing_standard.py` command. Supply a trusted 0.4.0 standard build in that directory with an unpacked `chrome/` and one Firefox XPI. The test enrolls two grants under 0.4.0, closes the disposable browser, installs the current package with the same extension identity and verifies both devices without another invitation. A developer profile upgrade does not establish a signed store update path.

### Repeated frames

During visible playback the receiver can compare successive transmissions of the same Grid row. It uses transport parity to establish reliable columns, gives more weight to the copies that agree with them, and checks every recovered row against a transmitted checksum. The extension still requires normal VEIL authentication before displaying any media. Repeated callbacks for one displayed picture do not count as separate physical transmissions.

A highly compressed or late-starting rendition can still fail. Keep the tab visible, return to the beginning and use a higher quality available in the host player. If the browser denies canvas access, VEIL leaves the player alone. Check the status in the VEIL tab for the sampled dimensions, group counts or the browser’s refusal.

## All-websites test

Use the browser test dependencies above, a local Chrome for Testing or Firefox binary and its matching WebDriver. Build Grid with `python3 grid/build.py`. The following checks start their own temporary profiles and two loopback hostnames. They generate a new encrypted video, import an offline key once before visiting the page and test both hosts without a per-site approval. The checks cover ordinary video, missing and wrong keys, pause, restart, unlock, captions and Forget. Two pages use the same MP4 on a separate hostname. One opts into CORS and the other leaves the video opaque. The readable case verifies both media hashes, decoded audio, forward and reverse host seeks and alignment after resizing. The opaque video stays in its native player.

```sh
python3 tests/all_sites_browser.py chrome --packages build/standard
python3 tests/all_sites_browser.py firefox --packages build/standard
```

To check an existing Firefox vault, add `--previous-packages build/previous` to the Firefox command above. Put a single trusted XPI from 0.5.2 through 0.5.5 in that directory. The test creates a separate temporary profile, saves its test key in the previous version, closes Firefox, loads the new XPI and unlocks the same vault. It verifies playback on a new origin without entering the key again. Only 0.5.2 prompts for an individual site in this flow.

Also run with both `--previous-packages build/previous` and `--running-update` to exercise a live Firefox update. The test retains the initial host list from 0.5.2 or 0.5.3. With 0.5.4 or 0.5.5 it first withdraws website access in the disposable profile. It checks that declining leaves the native carrier alone, approving restores playback after reload with the saved key, removing access ends restoration, and granting access again respects Pause.

## Direct-frame matrix

Install Pillow in the disposable test environment. Place the unmodified `dist/hls.light.min.js` from hls.js 1.7.5 at the test path. SHA-256 must equal `f7e2119b620b9e46b765e9fb85c4ef8a6295b07cf29b87907425103d76518a7f`. The host fixture uses this local file. The browser extension includes no HLS library and loads no remote code.

```sh
python -m pip install Pillow==13.0.0
HLS=build/hls.light.min.js
for duration in "" "--sustained"; do
  python tests/sharing_frames.py --compose-issuer --packages build/standard --hls-player "$HLS" $duration firefox
  VEIL_DISPOSABLE_XVFB=1 xvfb-run -a -s '-screen 0 1440x1024x24' python tests/sharing_frames.py --compose-issuer --packages build/standard --hls-player "$HLS" $duration chrome
done
```

This test uses a fresh profile without access, then an independent profile that enrolls once and restarts. Both profiles use the same installation permissions. The fixture plays the raw Admin export on native HTML5, remuxed local HLS and two independent stock Jellyfin servers. The invitation contains only the approved site origins. The test compares the actual page URL and rectangle to the control, verifies synthetic color bands in the browser composite, seeks in both directions and checks motion, audio samples, cues, revocation, issuer outage and absence of signed store reads.

Use `--compose-issuer` to stop and recreate the real service for the outage check. The default runs the same service code in process and simulates unavailability with HTTP 503. Use `--web-only` to run the two generic pages without installing Jellyfin. The test also checks an unrelated carrier, an unapproved port and global pause and resume. Each approved player also serves a separate ordinary test card with its own 660 Hz tone and captions. The protected original and its clear captions are outside all host media routes.

Add `--unlinked-import` to exercise an existing ODRK2 asset through the Admin file picker with no storage link. This mode keeps the encrypted object off the signed store and verifies local recovery of the original and captions with the independent manual key after grant revocation.

The first successful composite sample provides an upper bound on first visible picture. Times start just before Play. The `begin` mark records the first authorization and preparation step, `placed` the private surface commit, `received` the last required ciphertext group and `verified` full authentication. For a sustained native or HLS run, `carrierEndedMs` records the silent host's actual ended event before any manual seek. For sustained HLS, `hlsDelivery` also counts the completed media segments at the first picture and records the first response end for the last distinct segment. The browser can prefetch, and an authenticated movie can finish recovery well before the original carrier ends. No timing is a general performance guarantee.
