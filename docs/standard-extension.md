# VEIL Browser Extension

**[Developer preview 0.6.0](https://github.com/SaintNick1214/veil/releases/tag/browser-extension-v0.6.0)** adds an object-only export and an optional [Panel Grid packager and reader](Panel-Grid.md) for sites that preserve the exact AV1 file. No new permission, vault migration or additional grant service is needed. A 0.5.7 browser still needs standard Grid or Watch. Use separate browser profiles for new installations and keep the existing profile and unpacked path for an upgrade.

For a short YouTube video, follow the separate [Transcode Grid guide](Transcode-Grid.md).
Both desktop browsers recovered two 54-second examples at fixed **1080p60**.
Select that quality and restart from zero. Auto and 720p failed in these checks.
Full-length YouTube playback remains unverified. Use only media you have the
right to share. The public pattern may flicker rapidly.

[Install and try the toolbar](wiki/Browser-extension.md#toolbar-preview) · [Build from this checkout](../integrations/browser-extension/README.md#build-from-this-checkout) · [What has been checked](../integrations/browser-extension/TEST-MATRIX.md)

The toolbar and grant instructions apply to [0.6.0](../integrations/browser-extension/README.md#install-in-a-dedicated-test-profile) and the [unsigned 0.5.7 download](https://github.com/SaintNick1214/veil/releases/tag/browser-extension-v0.5.7) for desktop Chrome and Firefox 142+. Use the toolbar to manage the vault, playback and settings. For offline sharing, [encrypt a local MP4 and export a password-protected access file](../integrations/browser-extension/LOCAL-TOOLS.md). The instructions below describe revocable sharing with a trusted HTTPS issuer.

VEIL restores authorized Grid movies in the original video area using visible frames. See the [YouTube](wiki/YouTube.md) and [Plex Web](wiki/Browser-extension.md#plex-web) checks. Other top-level HTML players can work when the browser can read the frames and enough data survives transcoding to authenticate the movie.

## Owner

1. Follow [HTTPS setup](sharing.md#connect-the-local-admin-portal-to-compose-over-https). Keep the authorization service separate from media hosting. Use valid certificates and keep request bodies, credentials, media queries and invitation values out of logs. Register the issuer in local Admin and verify it before entering credentials.
2. Under **Sharing**, choose an owned MP4, optional UTF-8 WebVTT file, and **Build an encrypted MP4**. For a library or custom player select **Match the original duration**. Choose the second Grid layer for small inputs where early recovery and additional repair frames are useful. Select **Encrypt and register**. Admin registers the new key with the issuer. It does not create an independent ODRK2 key file.
3. Use **Download encrypted MP4**. Keep the original and the issuer backup. Serve the carrier over HTTPS or publish it where authorized. A service that transcodes it can destroy the data. For a library, prefer Direct Play. For YouTube, test the finished rendition on its ordinary watch page. Use the same URL with and without access.
4. Create a grant for the video. In the invitation form select **Standard extension** and enter the exact HTTPS page origins under **Direct video sites**. For a watch page at `https://www.youtube.com/watch` enter `https://www.youtube.com`. Separate multiple origins with spaces. Leave out paths, player IDs, tokens, segment hosts and query strings. No item registration is needed for frame reading.
5. Set a short invitation lifetime and send the resulting link privately. Confirm the issuer and sites with the recipient. Use a fresh invite for each browser profile or change of sites. For a separate Watch enrollment, leave **Standard extension** clear and issue another invite.
6. **Revoke grant** stops future key issuance for all its devices. **Revoke device** stops one enrollment. A session that already received its key may finish. Revocation cannot recover downloaded keys or plaintext. Retire outstanding invitations when changing a deployment.

You can also import an existing ODRK2 file. Its existing manual key remains usable. An individual direct grant can cover a compatible Grid carrier even if the owner has no signed store locator. Watch, signed reads and library fallback need an independent, current locator. A collection invitation covers its authorized items on one store without disclosing the item list. Use an individual grant for direct recognition.

## Recipient

[Install the extension](../integrations/browser-extension/README.md#install-in-a-dedicated-test-profile) in a dedicated profile. Sign in to the media host normally.

VEIL requests access to HTTP and HTTPS websites at installation. Firefox can retain only the earlier site permissions when updating a running add-on. Starting with 0.5.6 the vault checks what the browser actually granted. If you see **Website access needed**, select **Allow access to all websites** and confirm the browser prompt. If the browser has disabled VEIL, review its extension settings first. Reload video pages that were already open and play from the beginning. No per-site VEIL setup is needed. Granting website access preserves your saved keys and pause setting.

Open **VEIL** in the browser toolbar. Create a unique local password of at least 8 characters, or unlock with your existing password. Keep independent backups of your keys. There is no password recovery. Select **Add access** and paste one item in **Grant link or viewing key**. You can review it before you save it.

| Input | Approval and scope |
| --- | --- |
| Matching ODRK2 text from a `.odrk` file | Choose **Save key to vault**. A saved key can open the matching readable carrier across websites. It works independently of the issuer and cannot be revoked. |
| Watch link containing a key, or separate-key link with the matching ODRK2 text | Choose **Save key to vault**. The field extracts the offline key. A separate-key link alone cannot authorize frame recovery. |
| Standard v2 invitation for one video | Verify the issuer, storage reference if present and each **Visible frames** site. Choose **Trust and save**. A new grant-based open requires a reachable issuer and current authorization. |
| Legacy v1 invitation or VEIL1 text | Open VEIL from the intended HTTPS page first. Check the proposed site. The issuer must return an individual video ID. Prefer a v2 invitation with the intended sites. |

A genuine `veil://` invitation click or **Add to VEIL** on a selected `ODRK2` key opens a [private review tab](../integrations/browser-extension/LOCAL-TOOLS.md#add-access-from-a-page). Unlock in the toolbar first. No access is saved until you confirm. Read the [privacy policy](../integrations/browser-extension/PRIVACY.md).

Pasting stays local. Approving an invite sends the one-use token and public device keys to the displayed issuer. Confirm the sender separately. Browser host permissions span ports. VEIL checks the exact scheme, hostname and port before using an online grant. Approving website access cannot change an issuer’s scope.

Close the popup and leave the vault unlocked. Reload the original page and play from the beginning. If prompted, press **Play video** in the original video area. Keep the carrier visible through verification. Confirm sound and seek back a few seconds. [Check permissions and incomplete frames](wiki/Browser-extension.md#troubleshooting) if the carrier stays visible.

Reopen the toolbar for playback status and **Playback details**. In **My vault**, filter by **Keys** or **Grants** and search by video ID, issuer or site. Select an entry to check its scope. **Forget device** removes the local enrollment. **Forget key** removes a saved key separately. Ask the owner to revoke an old device before moving profiles.

**Auto-lock** defaults to 15 minutes. In **My vault** or **Settings**, select 1, 5, 15, 30 or 60 minutes while unlocked. Using the vault or actively playing private video resets the timer. Merely having the popup open does not. **Lock** stops private playback immediately. Restarting the browser or losing its background process locks the vault. **Settings → Pause detection on all websites** stops automatic checks and ends restoration until you resume.

On the publisher’s HTTPS site, play the matching preview for a few seconds. Open VEIL and choose **Add access → Use a separate-key Watch link**. Check the site, enter the signed link and key, then select **Open in original video position**. To renew a link saved for this site, enter the new link, leave the key empty and select **Save this link and key for this site**. A key saved with a site-specific link stays scoped to that origin. Never paste private access into the website.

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

The extension keeps non-exportable device keys in the profile’s extension IndexedDB. The vault stores encrypted manual entries in local extension storage. Keep the entire profile secure. Locking stops private playback for this extension profile. No records are synced. VEIL does not keep a history of visited websites. Saved grants and public item mappings can reveal viewing interests to someone with profile access.

On websites where the browser grants access, VEIL checks visible top-level video locally in an isolated content script. It samples a small canvas and backs off after the initial check on ordinary videos. File URLs, browser pages, nested players, protected media and unreadable cross-origin frames are outside this path. Use HTTPS for online grants and library publications. An HTTP page can present a browser-readable Grid carrier for a saved offline key. The reader validates Grid packet headers and repair rows. A public video ID can select an existing enrollment, never an issuer. If more than one issuer matches the same frame scope, requests stop. A matching unlocked device sends its ID, proof and public asset ID to the owner. Direct issuance returns a wrapped key without a media URL. Signed fallback adds the approved library origin, item handle and duration. Its storage host sees encrypted object and range requests. These services can see normal network metadata.

The page can observe a change in presentation. A closed shadow root and cross-origin extension frame keep restored media and controls apart from page scripts. The frame shell alone is web-accessible. A one-use channel verifies the source tab and extension frame before playback data moves. The extension never provides page code with the invite, passphrase, private keys, decrypted bytes or restored captions. Media queries and library logins stay with the host.

## Toolbar checks

The 0.5.7 worker has a versioned filename. This version adds the `contextMenus` permission for selection imports. The HTTP and HTTPS host permissions, Firefox extension ID and encrypted vault format are unchanged. New device records include a local invitation receipt for duplicate detection. On Chrome keep the same unpacked path and profile. On Firefox load the new temporary XPI in the same test profile. Do not uninstall the previous extension or clear its data.

Use the prerequisites below. These checks exercise the real toolbar. WebDriver uses a passive bundled notices document to inspect the action panel. Only the older package opens its legacy configuration screen. Omit `--previous-packages` for a fresh profile alone. The optional `--check-idle` includes a full minute of inactivity.

```sh
python3 tests/toolbar_browser.py chrome --packages build/standard --previous-packages build/previous-056 --check-idle
python3 tests/toolbar_browser.py firefox --packages build/standard --previous-packages build/previous-056 --check-idle
python3 tests/watch_toolbar.py chrome --packages build/standard
python3 tests/watch_toolbar.py firefox --packages build/standard
```

The Watch checks use two loopback ports with a public preview and a signed encrypted object. Verify the original site can renew a saved link, the other port cannot reuse its key, and locking restores the native preview.

## Reproduce

From the source root use Node 24, npm and Python 3.12 or later. Use a new output directory.

```sh
npm ci --ignore-scripts --no-audit --no-fund
python3 integrations/browser-extension/build.py build/standard --standard
python3 tests/standard_packages.py
(cd build/standard && shasum -a 256 -c SHA256SUMS.txt)
```

For the isolated browser checks, install the [browser and TLS prerequisites](sharing-api.md#validation) and build Grid. Set `VEIL_CHROME` to Chrome for Testing for the Admin UI and `VEIL_FF` to Firefox. Put matching ChromeDriver and geckodriver binaries on PATH. Set `VEIL_JELLY` to a stock Jellyfin executable bundled with Jellyfin Web for the library cases. The [web-only test](#direct-frame-matrix) needs no Jellyfin server.

For a Chrome recipient, use a disposable Linux environment with Xvfb, xauth, xdotool and NSS utilities. Never run permission keystrokes on a personal display. The Firefox recipient uses browser UI automation inside a temporary profile. Both use a one-day CA restricted to test clients.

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

A highly compressed or late-starting rendition can still fail. Keep the tab visible, return to the beginning and use a higher quality available in the host player. If the browser denies canvas access, VEIL leaves the player alone. Once VEIL recognizes the format, check the vault for sampled dimensions and group counts. A read refusal before detection may leave no VEIL signal.

## All-websites test

Use the browser test dependencies above, a local Chrome for Testing or Firefox binary and its matching WebDriver. Build Grid with `python3 grid/build.py`. The following checks start their own temporary profiles and two loopback hostnames. They generate a new encrypted video, import an offline key once before visiting the page and test both hosts without a per-site approval. The checks cover ordinary video, missing and wrong keys, pause, restart, unlock, captions and Forget. Two pages use the same MP4 on a separate hostname. One opts into CORS and the other leaves the video opaque. The readable case verifies both media hashes, decoded audio, forward and reverse host seeks and alignment after resizing. The opaque video stays in its native player.

```sh
python3 tests/all_sites_browser.py chrome --packages build/standard
python3 tests/all_sites_browser.py firefox --packages build/standard
python3 tests/all_sites_browser.py firefox --packages build/standard --previous-packages build/previous-056 --running-update
```

To check an existing Firefox vault, add `--previous-packages build/previous` to the Firefox command above. Put a single trusted XPI from 0.5.2 through 0.5.6 in that directory. The test creates a separate temporary profile, saves its test key in the previous version, closes Firefox, loads the new XPI and unlocks the same vault. It verifies playback on a new origin without entering the key again. Only 0.5.2 prompts for an individual site in this flow.

Also run with both `--previous-packages build/previous` and `--running-update` to exercise a live Firefox update. The test retains the initial host list from 0.5.2 or 0.5.3. With 0.5.4 through 0.5.6 it first withdraws website access in the disposable profile. After declining the native prompt, the test closes and reopens the toolbar twice. It checks **Website access needed** and the existing saved key, with no false missing-key or revocation message. Native playback continues until a second explicit request succeeds. Reloading then restores playback with the original key. Removing permission ends restoration and granting access again preserves Pause.

## Direct-frame matrix

Add `--previous-packages build/previous-056` to a `sharing_frames.py` command below to enroll the test device once in an original 0.5.6 build. The same profile then unlocks, searches for the grant in the new toolbar and runs playback, scope and revocation checks without another invitation.

Install Pillow in the disposable environment. The synthetic HLS host uses a local copy of hls.js 1.7.5. The extension contains no HLS library and loads no remote code. Run the following from the same source root after the setup above.

```sh
python -m pip install Pillow==13.0.0
HLS=build/hls.light.min.js
npm pack hls.js@1.7.5 --ignore-scripts --pack-destination build
tar -xOf build/hls.js-1.7.5.tgz package/dist/hls.light.min.js > "$HLS"
echo "f7e2119b620b9e46b765e9fb85c4ef8a6295b07cf29b87907425103d76518a7f  $HLS" | shasum -a 256 -c -
python tests/sharing_frames.py --web-only --packages build/standard --hls-player "$HLS" firefox
python tests/sharing_frames.py --web-only --unlinked-import --packages build/standard --hls-player "$HLS" firefox
```

For the full library matrix with an isolated Compose issuer, run each browser in its supported environment.

```sh
for duration in "" "--sustained"; do
  python tests/sharing_frames.py --compose-issuer --packages build/standard --hls-player "$HLS" $duration firefox
  VEIL_DISPOSABLE_XVFB=1 xvfb-run -a -s '-screen 0 1440x1024x24' python tests/sharing_frames.py --compose-issuer --packages build/standard --hls-player "$HLS" $duration chrome
done
```

This test uses a fresh profile without a grant, then an independent profile that enrolls once and restarts. Both profiles have the same browser website permissions. Only disposable Chrome test profiles assign a temporary keyboard shortcut to test the actual extension action. No user shortcut is required. The fixture plays the raw Admin export on native HTML5, remuxed local HLS and two independent stock Jellyfin servers. The invitation contains only the approved site origins. The test compares the actual page URL and rectangle to the control, verifies synthetic color bands in the browser composite, seeks in both directions and checks motion, audio samples, cues, revocation, issuer outage and absence of signed store reads.

Use `--compose-issuer` to stop and recreate the real service for the outage check. The default runs the same service code in process and simulates unavailability with HTTP 503. Use `--web-only` to run the two generic pages without installing Jellyfin. The test also checks an unrelated carrier, an unapproved port and global pause and resume. Each approved player also serves a separate ordinary test card with its own 660 Hz tone and captions. The protected original and its clear captions are outside all host media routes.

Add `--unlinked-import` to exercise an existing ODRK2 asset through the Admin file picker with no storage link. This mode keeps the encrypted object off the signed store and tests the independent viewing key through the extension after grant revocation. It verifies playback without issuer or storage reads, lock behavior and an offline restore of the original and captions.

The first successful composite sample provides an upper bound on first visible picture. Times start just before Play. The `begin` mark records the first authorization and preparation step, `placed` the private surface commit, `received` the last required ciphertext group and `verified` full authentication. For a sustained native or HLS run, `carrierEndedMs` records the silent host's actual ended event before any manual seek. For sustained HLS, `hlsDelivery` also counts the completed media segments at the first picture and records the first response end for the last distinct segment. The browser can prefetch, and an authenticated movie can finish recovery well before the original carrier ends. No timing is a general performance guarantee.
