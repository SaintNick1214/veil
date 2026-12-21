# VEIL Private Player

## Standard extension 0.5.5

Install one [standard package](../../docs/standard-extension.md#recipient) for desktop Chrome or Firefox. It asks for access to HTTP and HTTPS websites at installation. Save an offline key once to play a matching readable Grid video across sites. An online invitation authorizes the specific video and sites approved by its issuer. VEIL checks visible video locally, leaves ordinary playback in place and can pause detection on every site from the vault. See [carrier and clock limits](../../docs/standard-extension.md#frame-playback-limits).

The pinned examples below apply to separate test builds.

## Pinned local test 0.3.4

**Private desktop preview for Chrome and Firefox.** The 0.3.4 private package expects the owner's encrypted store at `http://127.0.0.1:28911` and the grant issuer at `http://127.0.0.1:28912` on this computer. It does not start those services. Only a configured publisher can identify an asset through public response metadata. A site cannot supply a key, a media grant or an issuer. You can still paste a separate-key Watch link and use an independently held ODRK2 key in the extension without the issuer.

## Install in a dedicated test profile

Extract the outer ZIP first. On macOS, run `shasum -a 256 -c SHA256SUMS.txt` in that folder. Keep older installations and key backups separate. A different profile or unpacked path may see an empty vault.

- **Chrome** — Extract `VEIL-0.3.4-chrome-dev.zip` to a stable directory. Visit `chrome://extensions`, enable Developer mode, select **Load unpacked** and choose the directory containing `manifest.json`. Pin VEIL in the extensions menu. [Chrome instructions](https://developer.chrome.com/docs/extensions/get-started/tutorial/hello-world)
- **Firefox** — Visit `about:debugging#/runtime/this-firefox`, choose **Load Temporary Add-on** and select `VEIL-0.3.4-firefox-dev.xpi`. The player opens on installation. Pin VEIL. On restart you must temporarily reload this unsigned XPI in the same profile. The vault survived that procedure in the test. Permanent installation on normal Firefox requires Mozilla signing. No signing preference change is needed. [Firefox temporary add-ons](https://extensionworkshop.com/documentation/develop/temporary-installation-in-firefox/) · [Signing and distribution](https://extensionworkshop.com/documentation/publish/signing-and-distribution-overview/)

## Accept one grant

In the extension, create or unlock the local vault. Paste one direct-video invite into **Shared access**. Check the issuer and listed sites. Choose **Accept and save** once and approve a browser site-permission prompt if one appears. Visit the normal watch page on either approved server and use its usual Play button. No separate viewing key, issuer address, library setup or title marker is required. Leave the vault tab open. Reopen and unlock it after restart.

The browser can require another Play gesture in the video rectangle. The extension keeps audio enabled and respects that decision. When the watch page stays in the background, playback can pause or time out. Return to the visible video. Disabling a site or forgetting the device is available in the extension. A fresh link is required for a fresh profile. An unpaired site cannot obtain playback simply by naming an asset.

The one-link package is pinned to one deployment's issuer and encrypted store. All approved libraries in that deployment use the same extension package. For an invite with no library publications, the package proposes the owner's configured local preview. On sites without a trusted signal the carrier remains the only view. The toolbar can recognize generic publisher metadata without an eligible key on an enabled site. A nonrecipient has no item catalog for an otherwise unmarked stock library.

## Recognize and play a video

1. Open a trusted page in a top-level tab. Click the VEIL toolbar icon. Verify the site shown in the separate player, choose **Enable automatic detection** and accept the browser's permission prompt if shown. Return to the page. A normal video remains in the site player.
2. On a supported visible video, **VEIL** appears on the toolbar icon even with the vault locked, no eligible key, or the player closed. Open the toolbar to see the item. If several IDs are visible, bring just one into view. A heading, an attribute or a filename alone gets an **Unverified page hint** on a manual lookup. A hint alone cannot trigger in-page restoration.
3. Enter a local passphrase of at least 12 characters, and confirm it for a new vault. For a grant, paste the grant link and verify the issuer shown on **Accept and save**. That one action opens the vault and saves the enrollment. For manual access, unlock the vault first. Never enter an invite, viewing key or storage link into the video site.
4. Keep one player tab open, unlocked and idle. Return to the enabled site or reload it to get a fresh response. Matching access starts authentication and restoration automatically. On a supported page the verified movie replaces the original video at exactly the same position in a cross-origin extension frame. If necessary, press Play there. Without access, the normal carrier and host controls remain available. Close the movie to allow a new automatic match.
5. **Lock & close movie** clears this tab's in-memory vault state and stops playback. Closing the tab locks it too. **Forget** removes a saved entry. **Forget device** removes the local enrollment. Ask the owner to revoke the enrollment on the issuer as well. Turn off sites under **Enabled sites**.

### Shared device

The owner registers the asset with a current separate-key media link and creates a grant and one-time invite. In **Shared access**, verify the configured issuer with the owner before confirming enrollment. Select the enrolled device. With no saved movie, an eligible grant can supply the encrypted movie's location and a wrapped key on the first detected open. The extension can try other enrollments at the selected issuer. It never broadcasts the ID to every issuer.

Each new online open needs current authorization. Missing links require the owner to attach or renew a link, or you can paste a valid separate-key Watch link and select **Play with device**. Saving an online entry retains only its encrypted link and device reference in the vault. A revoked grant blocks new issuance. Existing playback may finish. A separately held manual key remains independent.

### Manual key

Check the source and ID, paste the separate-key Watch link and matching ODRK2 key in the extension, check **Save the link with a manual key or selected online device**, and choose **Open movie**. The vault saves after authentication. Automatic reuse requires the same site origin, including its port. An expired storage link still needs renewal even with a valid key. To update a saved manual entry, paste the new link, leave the key blank, check Save and open it. Keep original keys and the vault passphrase backed up securely.

## Requirements for a publisher

For generic detection the browser must expose the response of a visible top-level video from the exact configured media origin. The page must be a secure context such as HTTPS or loopback. An ordinary video tag can use an opaque path.

```html
<video controls src="/featured"></video>
```

For an owner-controlled preview mapped to a VEIL object, the **media response** can declare the public ID with this HTTP header. Replace the example with 32 lowercase hexadecimal digits from the owner’s catalog.

```http
Server-Timing: veil;desc="odrb2.0123456789abcdef0123456789abcdef"
```

Serve only authoritative bindings from a dedicated, non-redirecting store. Keep the public preview and the private playback grant separate. The preview itself can be inert. Never place the signed Watch link, a key or an invite on the page. The revised signed ODRB store emits this metric for successful object responses with matching v2 prefix and file ID. A browser cannot play raw ODRB ciphertext as ordinary video.

For a separate approved website origin the publisher must intentionally expose the metric to that exact origin via `Timing-Allow-Origin` where required. This is a metadata permission only. Other access restrictions still apply. The extension checks browser Resource Timing in its isolated world. It never probes arbitrary video URLs or reads page media bodies. The signal is a publisher declaration. The extension independently checks the approved storage origin, object identity and authenticated media before restoration.

This pinned metadata path requires a fresh metric. Examples include a cached response without a new timing entry, an opaque player, a blob URL, hidden video, stripped metadata after transcoding and a restricted cross-origin resource. Only the standard build or an explicit loopback frame test can read approved visible Grid frames. No build bypasses DRM, browser security or platform permissions. The standard reader uses the same visible-frame test on all enabled HTTPS sites. Stock Jellyfin Web and Plex do not supply this metadata merely because a video is visible. See the [test matrix](TEST-MATRIX.md) for validation steps.

## Security and limits

The vault uses Web Crypto PBKDF2-HMAC-SHA-256 with 600,000 iterations and a random 16-byte salt, plus AES-256-GCM with a fresh 12-byte IV on each write. Sealed entries and site preferences stay in extension-local storage. Preferences are readable in the profile. Enrollment uses non-exportable signing and unwrapping keys in the extension's IndexedDB. A device check sends the public ID to the selected issuer. Recovered bytes and keys stay in the extension. Only the dedicated surface document is web-accessible. See Privacy and deployment for the embedding scope. A closed shadow root contains its cross-origin frame. The installed extension verifies the issuing tab, extension identity, frame and a one-use random reference before sending authenticated media over an extension-only port. The host can remove or obscure the frame. Never enter credentials into that page.

A compromised profile, unlocked computer or replacement extension can expose secrets. Browser data removal or a lost passphrase can make entries inaccessible. Forgetting an entry cannot erase backups. In signed-storage mode the in-page builds verify the complete track before display through 32 MiB. Larger supported MP4s use authenticated ranges. Optional WebVTT captions must fit in 4 MiB. An unsupported slot has no fallback to a different playback location. The standalone build without `--surface` retains separate manual playback with streaming in Chrome and a 64 MiB track limit in Firefox. No native TV, mobile or Safari replacement is provided.

## Reproduce from source

Follow the [one-link walkthrough](../../docs/sharing.md#try-the-workflow) to build the test players, including the Grid encoder. Use the [validation guide](../../docs/sharing-api.md#validation) for browser versions, prerequisites and test commands. Install matching browser drivers on PATH. From the repository root, choose a new output directory. Leave loopback ports 28765 and 28910–28912 free for the isolated package. Use `python tests/sharing_demo.py --isolated` for the walkthrough. Stop it before running automated tests.

```sh
python integrations/browser-extension/build.py build/in-place --issuer-pairings --storage-origin http://127.0.0.1:28911 --issuer http://127.0.0.1:28912 --surface http://127.0.0.1:28911 http://127.0.0.1:28911
python tests/sharing_export.py --issuer-pairings --isolated --packages build/in-place --chrome "$CHROME" --firefox "$FIREFOX" --transcode
```

Each `--surface` pair pins an approved page origin and its media publisher. Configure the encrypted store and issuer separately. Use HTTPS off loopback and verify applicable publisher permissions. Test site access with a standard build and an owner-controlled upload. The paired build has no baked-in library hosts or item IDs. The development packages are unsigned.

## Owner setup for stock Jellyfin Web

1. Use a trusted, disposable library. Register your video, encrypted store link and silent Grid carrier with the same owner deployment. Select **Download encrypted MP4**. Keep the original and raw export separately. Only the owner needs a local copy of the original.
2. From this directory run `python publish_direct.py prepare original.mp4 carrier.mp4 presentation.mp4` with new output paths. The helper copies the carrier packets, aligns their timeline with the original and verifies packet equality. Record the displayed seconds multiplied by 1,000 and rounded to the nearest integer.
3. Put the timed presentation in each authorized test library through its normal publishing workflow. Choose immutable items with same-origin Direct Play. Get each public item ID from its details page. Never use a signed playback URL, a server token, a password or an API key.
4. In local Admin → **Sharing** → **Library fallback**, choose the registered video. Enter the exact server origin including any non-default port, the public item ID and the presentation duration in milliseconds. Choose **Pair item** for each publication. A declaration identifies an item and duration. The owner must ensure it is the right content. The extension cannot verify a replacement file with identical metadata.
5. Create a **direct video grant**, then one invite per recipient profile. Pairings are delivered during enrollment. Changed publications need a fresh invite. Collection membership remains private. A collection invite has no automatic Jellyfin catalog.
6. **Remove pairing** blocks new paired opens for that item. **Revoke grant** blocks new issuance for the whole grant. Neither operation retracts an independent key or an existing authenticated session. When changing a publication, retire outstanding invites and old device enrollments as needed.

No Jellyfin plugin, client changes or modified titles are needed. The browser uses the public item in the stock Direct Play route and standard HTML media timing. The private source remains the separately stored authenticated ODRB. No Jellyfin query string, login, hosted media bytes or pixels go to the issuer. Jellyfin HLS, transcodes, custom paths, native apps, fullscreen and casting are outside this proof.

### Local Plex Web fallback

The standard package can use an approved, same-origin MP4 in the local Plex Web application. Start with the [visible-frame flow](../../docs/standard-extension.md#owner). For a signed-store fallback use an immutable, silent, clock-matched Direct Play item. A library operator can calculate its public item handle offline from the public server identifier, numeric rating key and query-free MP4 part path issued by their own server.

```sh
python publish_plex.py "$MACHINE_ID" "$RATING_KEY" "$PART_PATH"
```

The path must have the form `/library/parts/4/1779270000/file.mp4`. Never enter a token, media URL, cookie or account information. In **Library fallback** enter the local HTTPS origin, printed handle and presentation duration. The same field accepts the normal Jellyfin item ID for Jellyfin. Keep private media URLs and query strings out of Admin. Pairing is optional. If direct reading is enabled on that site, a positive Grid match takes precedence and any grant denial is final.

This integration covers only the local details route with one compatible Direct Play source. Hosted Plex, transcodes through this adapter, and account or server setup are outside this flow. The adapter uses the same storage and grant checks as a stock Jellyfin pairing.

### Pinned build privacy and deployment

A complete recognized invite triggers a digest-only lookup to the pinned issuer to show the origins. The token itself is submitted on acceptance. The issuer can correlate that lookup with the invite. The extension stores nonsecret origin, item, asset and duration associations locally. Such associations reveal viewing interests to someone with profile access. They are neither shared with the webpage nor synchronized to a browser account. Device keys stay non-exportable in extension IndexedDB. The issuer receives the paired origin, item and duration alongside the normal device proof for a paired playback. The store receives signed byte ranges.

The build declares optional HTTPS access to accommodate new libraries. Only approved origins are enabled and requested. Browser permissions match hosts across ports. Runtime checks restrict exact scheme, host, port, route, item and duration. The only web-accessible extension resource is the frame shell, which cannot request a key or start playback independently. Its embedding rules cover HTTPS and the loopback test host. The port still requires a one-use random reference, the expected tab and the installed extension's own frame. The enrollment lookup and host-permission behavior need review in real signed installations.

### Reproduce the stock checks

Set VEIL_JELLY to the stock executable bundled with Jellyfin Web, VEIL_CHROME to Chrome for Testing and VEIL_FF to Firefox. Put matching WebDriver binaries on PATH. From the repository root run the following checks one at a time. They use temporary library data, separate browser profiles and synthetic video only. Allow the loopback ports to become available between runs.

```sh
EXT=integrations/browser-extension
python tests/sharing_stock_admin.py --packages build/in-place
python "$EXT/paired_stock.py" --isolated --packages build/in-place
python "$EXT/surface_browser.py" chrome --long
python "$EXT/surface_browser.py" firefox --long
python "$EXT/surface_browser.py" firefox --https --native-hls
python "$EXT/surface_browser.py" chrome --native-hls
python tests/sharing.py
```

The Admin test creates a fresh owner and issuer for each browser. It selects a synthetic MP4 in Admin, verifies the downloaded carrier, prepares the timed presentation, loads two independent libraries and enters both public items through the pairing form. A single invite from Admin enrolls the recipient. The test compares the same watch URLs and video rectangles in clean and enrolled profiles, checks the locked state after restart, removes one pairing, then revokes during active playback. The separate captioned fixture uses an imported ODRK2 asset. Both use the same prebuilt packages.

The HTTPS fixture needs OpenSSL and NSS certutil. It creates a one-day test CA only inside temporary Firefox profiles, with normal certificate validation. The stock harness selects two fresh loopback servers after choosing the packages. The older `stock_surface.py` and `--jellyfin-map` path remain for reproducing the earlier static experiment. Do not use them to substantiate one-link enrollment.

### Authenticated streaming limits

Above 32 MiB the in-page player requires Media Source Extensions and a supported indexed progressive MP4 with a single H.264 track and at most one AAC track. MP4Box.js parses the verified movie index and supplies the fragments. The extension checks each required ODRB record with the existing Web Crypto code before passing it to the isolated frame. Seeking starts at a sync sample. The player keeps a short forward window and trims old media. The index, fragment workspace and browser buffers still consume memory. This is not a fixed process memory guarantee. Limits include a 6 MiB movie index, 500,000 samples per track and 4 MiB sample bounds. Unsupported large tracks cannot fall back to a full download. An authentication failure stops the private session. Existing link expiry and grant limits still apply.
