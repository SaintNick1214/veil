# Browser verification matrix

## Standard extension

Starting with 0.5.4, VEIL requests website access at installation. Run the [all-websites check](../../docs/standard-extension.md#all-websites-test) with the same unmodified package on both loopback hostnames. Confirm a single offline key works on both without a site prompt, including after restart and unlock. Check that pause and Forget restore the native experience.

Run the [direct-frame matrix](../../docs/standard-extension.md#direct-frame-matrix) with disposable HTTPS origins and synthetic, unprotected motion, tone and WebVTT. Keep the same browser packages across owners. Use the separate [profile upgrade and paired tests](../../docs/standard-extension.md#reproduce) to exercise existing devices and fallback.

| Scenario | Required observation |
| --- | --- |
| Single invitation | Native HTML video, a local HLS player and two stock Jellyfin Direct Play libraries use one grant in each recipient profile. No marker, item publication or signed media read is required for direct playback. |
| Placement | Compare the normal carrier with the restored view at the same URL and rectangle. Sample the final composite, motion, decoded audio and captions. Seek in both directions. |
| Isolation | The page cannot read the extension document, shadow root or clear track. Its messages, network requests and DOM contain no grant, key or clear media. |
| Timing | Measure preparation, first composited picture, full encrypted payload recovery and verification separately. Compare the sustained picture with completion of HLS delivery and the actual silent carrier. |
| Scope | No unapproved origin or unrelated item triggers issuance. A denied direct grant cannot trigger a paired retry. Without a usable grant, the native video stays playable. |
| Lifecycle | Check a locked and restarted profile, issuer outage and restart, live revocation, new-session denial and device removal without changing the installation permission. |

### 0.5.6 development checks

| Test | Observed result |
| --- | --- |
| Running Firefox 162 update | Updates from 0.5.2 and 0.5.3 retained earlier permissions. The vault offered one all-websites request. Declining preserved native playback. After approval and reload the saved key worked. Removing access closed the restored view. Approving again preserved Pause. The same check passed from 0.5.5 with access withheld. |
| Chrome for Testing 149 on bundled Plex Web | On an isolated, unclaimed Plex Media Server 1.43.6 test instance, two fresh profiles used the same synthetic upload, identical URL and 1360 × 797 rectangle. The nonrecipient saw the native carrier. The recipient needed one extra Play, then restored the 1280 × 720 movie with unmuted audio. The original and encrypted hashes matched. Forward and backward clicks on the Plex seek bar kept both clocks within 0.03 s. This used an offline viewing key and visible frames, with no item pairing, issuer or separate media store. |
| Headless Firefox 162 on the isolated Plex server | The stock page stayed on its splash screen before playback, including without the extension. The separate owner checks below used regular browser windows. |

### 0.5.5 development checks

| Test | Observed result |
| --- | --- |
| Chrome for Testing 149 and Firefox 162, two independent profiles | Both browsers restored the same synthetic upload when the player and the separate media origin opted into CORS. The encrypted and restored digests matched. Forward and reverse seeks, decoded audio and resizing worked. Chrome needed a second Play in one custom-player run. Without CORS or without the key, the native carrier remained. |
| Firefox 162, saved access after an update | Offline keys from 0.5.2, 0.5.3 and 0.5.4 worked after restart and unlock on another permitted host. Two library grants saved under 0.4.0 also survived the upgrade without another invitation. |
| Firefox 162, one grant on four HTTPS origins | Native MP4, HLS and two stock Jellyfin Web 12.4.0 instances restored an unmarked Admin export at the original URL and video rectangle. Sound, captions and seeking worked without an extra Play. The issuer denied all four new sessions after revocation. No signed storage reads occurred in this test. |
| Firefox 162, two independent owner-paired libraries | With the initial header deliberately skipped, a clean profile saw the replay notice without contacting an issuer. Authorized playback used the exact library association. The six-minute file supported a seek past 32 MiB and a backward seek with audio and captions. Two subsequent attempts per revoked device retained the carrier and made no new media reads. |

The owner separately confirmed playback of the same synthetic carrier in Chrome and Firefox on both the local Plex Web page and hosted app.plex.tv on the same Mac. The first local Firefox attempt stayed encrypted until the missing website permission was granted. These checks used a viewing key. They do not establish outside-network routing, a revocable Plex grant, every transcoded rendition or signed installations.

### 0.5.4 development checks

| Environment | Result |
| --- | --- |
| Chrome for Testing 149 and Firefox 162, fresh desktop profiles | A key saved once restored the same synthetic Grid movie on two loopback hostnames. The protected view matched the original 640 × 360 rectangle and both file digests. Caption, seek, restart, unlock and custom-control checks passed. Ordinary, unreadable cross-origin, missing-key, incorrect-key, paused, locked and forgotten cases retained native playback. |
| Firefox 162, one revocable invitation | A fresh recipient enrolled once and restarted. Native MP4, HLS and two isolated stock Jellyfin Web 12.4.0 libraries restored the same raw Admin carrier at the original URL and rectangle. Audio, captions, seeking and the ordinary-media controls passed. No extra Play gesture was needed in this run. New opens after revocation retained native playback. |
| Firefox 162, paired libraries | Independent HTTPS issuers authorized only their own registered items on two stock servers. Revocation denied new playback for each owner. |

These were unpacked or temporary installations. Repeat hosted playback on each target site and browser version. The 0.5.2 owner test below covers one YouTube upload.

## Pinned publisher and compatibility checks

Run the [extension checks](README.md#reproduce-from-source) and the [sharing lifecycle](../../docs/sharing-api.md) in disposable profiles with synthetic carriers. Test the unpacked Chrome directory and the matching unsigned Firefox XPI. The following checks apply to both browsers. Run `tests/sharing_export.py` for in-page checks. Use the standalone build for separate-tab compatibility tests. Only the former can demonstrate same-location playback.

| Scenario | Expected result |
| --- | --- |
| Admin picker to carrier | Choose an owned synthetic MP4, download the encrypted MP4, recover the exact ODRB payload before and after a local 1080p transcode |
| Same URL in clean and enrolled profiles | Normal carrier and controls without a key. After one-link enrollment, the authenticated movie occupies the same rectangle in an isolated extension frame with no host-readable plaintext |
| Revoke during play | Seek and decode audio in the existing frame. Reload and confirm denial and ordinary carrier playback |
| Plain visible video, no VEIL attribute, ID or title | Both a publisher-declared preview and raw ODRB response can identify a single asset |
| Site permission | No passive lookup before consent or after disabling. Enabling the correct site allows detection |
| Badge without access | Appears even with the player closed, vault locked, no entry or revoked grant |
| Manual key | Wrong passphrase or key rejected. Fresh lookup on unlock, automatic decode, Forget persists |
| Online grant without a saved movie | Fresh issuer check, authorized link resolved, private movie prepared without manual identification |
| Service unavailable | No new key, explicit recovery guidance, independent manual key still usable |
| Revoke device, then grant | Affected enrollments denied on next check before any new authorized stream |
| Restart | Vault locked. Unlock again in the same profile. Temporarily reinstall the Firefox XPI if needed |
| Ordinary playback and stale state | Ordinary video advances. Replacement clears the badge. No automatic restore after navigating away before unlock |
| Hidden, ambiguous or spoofed content | No automatic restoration. Multiple matching IDs produce an ambiguous badge |
| Separate origin | Untrusted media origin ignored. No cross-origin metric without permission. Explicit timing opt-in allows notification with saved-key isolation by origin |
| Large private MP4 in standalone mode | Chrome performs authenticated range seeks. Firefox verifies the full track under its 64 MiB limit. Check playback position, audio decoding and active caption |

The synthetic preview and the encrypted object have different URLs. A publisher declaration associates the preview with an asset ID. The raw object test uses an opaque path and no page marker. The player requires a user gesture for sound. Audio decoding checks sample the media pipeline and cannot confirm physical speaker output.

A repeated URL may lack a fresh Resource Timing entry, particularly in Firefox. Use distinct synthetic response URLs to test the detection path and verify that a missing metric fails closed. There is no fallback probe for cached, opaque, transcoded, embedded or protected media.

The older optional stock Jellyfin check covers ordinary playback and explicit manual lookup of a title hint. It does not establish automatic detection on stock Jellyfin, Plex, YouTube, mobile or television players. Keep third-party protected content outside this matrix.

## VEIL in the original video position

The acceptance unit is one real watch URL, one carrier and the original video rectangle in two clean recipient profiles. A viewer without access must retain the site's video, controls and playback. A viewer with access must get the authenticated original in those same coordinates. A vault may stay open for key management. Playback elsewhere fails this test.

### Pinned publisher path

The owner's local Admin creates a signed, encrypted ODRB v2 object and exports a playable MP4 carrying a framed copy of that object. The first-party preview route binds the video response to a public asset ID. The extension uses that ID to resolve an authorized locator and fetch the paired encrypted object from the configured store. It does **not** recover the original from the video pixels on the host. The issuer, store and enrollment must still be available for online access. Merely copying the MP4 to another host does not transfer the response declaration, grant or storage service.

The in-place build requires an explicit publisher agreement, an approved page and media origin pair, browser permission and per-origin opt-in. No per-video DOM edit, page-supplied key, receipt URL, browser credential or remote code is needed. The test build pins the loopback Admin preview. New publishers can use the same code when they can make that declaration and authorize placement.

#### Common adapter contract

The generic implementation lives in detect.js and placement.js. These are interface obligations for future integrations. There is no dynamically loaded adapter code or site-specific decoder.

| Operation | Inputs and result | Rule |
| --- | --- | --- |
| Identify | Configured origin pair and top-level document → no signal, ambiguous, or one public asset ID | Observe only visible, eligible native video. Use explicit browser-exposed VEIL response metadata or the private stock Direct Play catalog described below. No fetch of a player URL, network interception or frame sampling. An untrusted title, filename or data attribute may aid manual lookup only. |
| Locate | Expected origin and ID → one local video element or failure | Repeat the check against the live source after unlock and before placement. Never serialize the video, source URL or response to the service. Decline hidden, DRM, stream-object and ambiguous sources. |
| Stage | Tab, public ID, session tag → extension frame or failure | Only an authorized host with native video controls or a verified stock clock, a compatible layout and a frame policy allowing VEIL may participate. Stage hidden. Validate the extension sender, source tab, child frame and session. No playback secrets enter page messaging. |
| Commit | Same source and tag, verified video ready → true or false | Recheck opt-in and source. Match the frame to the existing viewport within 0.5 CSS pixel for x, y, width and height. Roll back on mismatch. For generic placement pause the host after successful placement and allow native Play if blocked. Stock Web uses the host clock, pauses for an in-place Play gesture if required and returns to the carrier on failure. |
| Dispose | Close, lock, disable, source change, navigation, resize or failed session → remove the frame | Restore the original display rule, disconnect the private port and revoke object URLs. Never fall back to a different playback location. Reopening requires a new online check for a grant. |

A host-specific adapter must provide a documented signal and authorized same-slot placement for the same contract. It must never choose an issuer, pass a locator, get a key, authorize playback or implement decryption. If either part is unavailable, leave the host alone and classify it as unsupported. For approved library routes see [Jellyfin](README.md#owner-setup-for-stock-jellyfin-web) and [local Plex Web](README.md#local-plex-web-fallback).

Generic detection on a media response uses `Server-Timing: veil;desc="odrb2.<32 lowercase hex digits>"`. Cross-origin delivery also needs a browser-visible metric with explicit `Timing-Allow-Origin` for the approved page. This disclosure is independent of CORS permission to read pixels or media bytes. The publisher must be trusted to map each immutable response to the correct asset, avoid redirects and prevent stale or forged bindings. The ID is a declaration, never proof of entitlement. The grant and encrypted object must independently authenticate and match it. A missing timing entry prevents a generic match. Admin changes the preview resource's visit parameter to avoid stale timing while keeping the watch URL and carrier unchanged.

### Regression matrix

Chrome for Testing 149.0.7827.22 loaded unpacked. Firefox 162.0.1 loaded the unsigned XPI temporarily, including after restart. Both ran headless with default media settings for the in-place checks. These are desktop development results.

| Surface | Chrome | Firefox | Classification and remaining evidence |
| --- | --- | --- | --- |
| Local Admin preview, unmarked native video | Pass | Pass | Generic. Same watch URL and MP4 in two clean recipient profiles per browser. Carrier 1920 × 1080. Authenticated original 640 × 360 in the same 800 × 450 box. One-action enrollment, unmuted start, decoded audio after seek and denied next open after revocation. |
| Approved page and separate permitted media origin | Pass | Pass | Generic. Two different loopback ports in a dedicated test build, timing opt-in and a 480 × 270 rectangle. A production CDN and public HTTPS remain untested. |
| Missing cross-origin timing permission | Untouched | Untouched | Unsupported. No issuer or private read after navigation. No fallback probing. |
| Ordinary MP4 without VEIL metadata | Plays | Plays | Generic negative. Original controls and advancing playback, no new private access. |
| Saved key, same host | Pass | Pass | Generic. A separate captioned synthetic ODRB fixture exercises wrong key, encrypted-only vault, lock teardown, browser restart, unlock, automatic in-place playback, active WebVTT cue and Forget. Admin's MP4 picker has no external caption input. |
| Stock Jellyfin Web 12.4.0, same-origin Direct Play | Pass with catalog | Pass with catalog | Adapter. Two clean recipient profiles per browser, same temporary Jellyfin login, same item, URL and rectangle. No title edits, DOM markers, server hooks or modified client. Without access the carrier played with zero private reads. With a grant, restored media followed the stock clock. Lock restored the carrier. Revocation blocked the next unlock with zero additional reads. |
| Stock Web after restart | Pass | Pass with temporary reinstallation | A separate 18-second fixture, manual key stored with the extension UI. A fresh browser process in the same profile remained locked with no private reads until unlock. Returning to the same stock tab restored playback with audio and the second cue after seek. No issuer challenge. Leaving the source in the background during manual setup timed out in a Chrome trial. |
| Stock ordinary playback | Pass | Pass | Unrelated approved catalog and enrolled device. Original movie advanced without a grant challenge or private read. |
| Unmapped stock items, transcodes and HLS | Unsupported | Unsupported | No supported identification and placement path established. A bare uploaded carrier alone is insufficient. |
| Local and hosted Plex Web | Owner confirmed 0.5.5 | Owner confirmed 0.5.5 | The same Mac accessed the test library through both players. See the separate local two-profile test above. |
| Real youtube.com watch URL | Owner confirmed 0.5.2 | Owner confirmed 0.5.2 | Generic visible-frame path. Confirm the same owner-uploaded Grid MP4, exact rectangle, original controls, no-access carrier, verified object and movie digests, audio, forward and reverse seeking and default autoplay. Record the selected rendition. |

The generic two-profile comparisons use the Admin encryption path. A separate UI run picks a synthetic 1280 × 720 MP4, creates and downloads the encrypted MP4 locally, verifies byte-for-byte recovery of the ODRB object before and after a local 1080p transcode, issues an invite, and compares the two profiles. Current playback can continue after revocation. The issuer denies a subsequent open. No third-party hosted transcode or carrier recovery is inferred from this.

### Hosted watch-page checks

Run `tests/standard_packages.py` for deterministic transport tests including repeated, dropped, corrupted and duplicated observations. These tests run without any hosted video. For browser acceptance, repeat on a regular watch page in separate profiles. A successful upload and browser combination establishes evidence only for the rendition tested.

### YouTube gate

* [Supported formats](https://support.google.com/youtube/troubleshooter/2888402?hl=en) include MP4. A raw ODRB file has no playable streams in the local probe, even with an MP4 suffix. A VEIL Grid or Classic MP4 is a real video container. [YouTube re-encodes uploaded videos](https://support.google.com/youtube/answer/4603579?hl=en). Local transcode results cannot establish survival of an actual hosted rendition.
* The [IFrame Player API](https://developers.google.com/youtube/iframe_api_reference) controls embeds. Its video URL method returns a watch URL. The [Data API video resource](https://developers.google.com/youtube/v3/docs/videos) supplies metadata. Neither documents how an extension may bind a VEIL object to the native watch player, receive the original encrypted bytes or replace the presentation there. Ownership of the upload and an invite alone do not grant those interfaces.
* [YouTube terms](https://www.youtube.com/static?template=terms) and [API developer policies](https://developers.google.com/youtube/terms/developer-policies) constrain automated access, scraping, modification and interference with YouTube playback. The [embedded-player rules](https://developers.google.com/youtube/terms/required-minimum-functionality) also prohibit covering embeds. That specific embed rule is not presented as the watch-page API. An embed would not be the requested URL in any case.
* [Frame callbacks](https://developer.mozilla.org/en-US/docs/Web/API/HTMLVideoElement/requestVideoFrameCallback) provide timing. [Canvas origin rules](https://developer.mozilla.org/en-US/docs/Web/HTML/How_to/CORS_enabled_image) still apply. No assumption is made that every YouTube resource has identical CORS behavior. On an enabled HTTPS site the reader samples visible, unprotected video through the ordinary canvas interface. A denied read ends the attempt. No private stream, account credential, download or upload is involved.
* Test the same authorized watch URL in clean profiles. Compare the stock carrier to in-place restoration from its displayed frames. Record authenticated media checksums, the video rectangle, Play prompts, sound, forward and backward seek, isolation, route changes and revocation. A local preview or a separately hosted copy cannot pass this test.

### Independent library pairing in 0.3.4

The release remains on hold. The same local package for each browser was selected before either Jellyfin server existed. Each server had its own temporary database, account, library, public item ID and loopback origin. The owner paired two publications of the same silent Grid carrier with one video asset. Each recipient accepted its own single-use direct invite once using the same installed package as its corresponding nonrecipient. The fixture used a 35-second presentation with an independent caption file and a 640 × 360 H.264/AAC original.

| Check | Chrome for Testing 149.0.7827.22 | Firefox 162.0.1 |
| --- | --- | --- |
| Nonrecipient on both stock URLs | Advancing native carrier, no private reads | Advancing native carrier, no private reads |
| One enrollment in a fresh profile | Both origins approved together | Both origins approved together |
| Same URL and viewport | 1360 × 797 in both profiles | 1366 × 683 in both profiles |
| Start after normal stock Play | Library 1 started with sound. Library 2 needed in-place Play. | Both started with sound |
| Seek and isolation | Decoded audio and active second cue after 10-second seek. Page could not read frame. | Same |
| Restart while locked | Carrier with no private reads | Same after reloading temporary XPI |
| Unlock and revisit | Both publications available, no new invite | Same |
| Remove first pairing | First denied, second playable | Same |
| Revoke direct grant | Remaining paired open denied, zero private reads | Same |
| Forget device | Local mapping and last paired site removed | Same |
| Generic native HLS, independent fixture | Loopback HLS played in both profiles. In-place Play required for private video. | No native source selected on this desktop browser |
| Generic HTTPS, independent fixture | No macOS Chrome trust changes or TLS test | HTTPS publisher and separate timing-permitted HTTPS origin passed with a disposable Firefox CA |

The original stock Play button was clicked. The transport check used the stock HTML media clock. Where Chrome refused autoplay, the extension paused the silent host clock and exposed the real Play control of the existing frame in that same video rectangle. Only the control's hit area entered the browser top layer. The test clicked it normally. No window, second playback area, script-generated click, autoplay override or mute workaround was used. Browser policy may vary across sites. Play is an interaction with the movie and does not add a setup step.

The two profiles share the disposable server's synthetic login for each library. The test isolates VEIL entitlement, without testing access to another person's library account. Before enrollment a nonrecipient has no catalog for unmarked stock videos. After enrollment the extension can identify only approved stock items. A forged timing header, other host, wrong port, duration mismatch, stream suffix or DRM source cannot authorize a paired open. The issuer independently rejects a changed item or a removed binding even with a matching video ID.

The generic HLS case used an owner-generated playlist, standard native video selection and a publisher-declared identity. The extension did not fetch, inspect or decode host segments. It played authenticated MP4 from the separate VEIL store. This is neither arbitrary HLS recovery nor evidence for hosted YouTube. No real CDN, public TLS service or third-party library was contacted.

Both browsers also completed a separate six-minute, roughly 50.7 MB real-time synthetic MP4 run through the ended event. Audio was measured at regular intervals and old buffered samples were evicted. This endurance run used the previously verified in-place streaming implementation before the issuer pairing changes. The 0.3.4 stock checks exercised the one-grant flow on the shorter fixture. No six-minute stock, real-world WAN, normal signed install or public distribution claim follows.

### Stock Web and streaming evidence in 0.3.3

The local stock test packaged a synthetic captioned original with the project encoder. It used a silent, retimed Grid carrier whose encoded packet hash was unchanged. The adapter recognizes an owner-bound public Direct Play item ID and duration, then follows standard HTML media events in the existing player rectangle. Only the public origin, item ID, duration and VEIL asset ID go into the private catalog. No stream query or login data goes to the issuer. The authorized source is the paired encrypted store. Correct catalog publication is a trust assumption. Never reassign an existing mapping. See [owner setup and limits](README.md#stock-jellyfin-web-experiment).

Both browsers used the stock Play button. The automation then exercised pause, resume and seek on the actual HTML media element. It did not click every control in Jellyfin's on-screen display. Chrome's rectangle was 1360 × 797 and Firefox's was 1366 × 683. The six-minute original had 43,046,676 bytes. Before seeking Chrome had read 1,311,578 private bytes and Firefox 1,967,018. A seek to 321 seconds reached encrypted offset 39,195,864 in eight requests. Both decoded audio and the late cue, sought back to the first cue, played through 26 seconds and evicted earlier media. This run sampled the long track. The separate 85-second continuous test exercised the entire generic playback path through the ended event. On another open, a deliberate one-byte change to a later synthetic encrypted record stopped the private session and returned playable carrier controls in both browsers.

### Release and privacy gates

The 0.3.4 development build exposes only surface.html to HTTPS and the loopback test host. The user accepts the listed origins before automatic detection is enabled. Browser host match patterns do not restrict ports. The runtime checks exact origins, and the extension CSP pins the page as a permitted ancestor and the issuer and storage ports as network destinations. The site can observe a changed layout or the appearance of a wrapper. Page scripts could not read the extension frame's document or obtain the restored Blob URL in the tests. A closed shadow tree alone is not a security boundary. A compromised browser, malicious extension or screen capture is outside this model.

The unlocked vault stores encrypted manual entries locally using Web Crypto. Device keys are non-exportable and retained separately in extension IndexedDB. The opted-in issuer may see a public asset ID, persistent device ID, public keys, proof and invite token. The store receives signed locators and range requests. Those requests can reveal viewing activity. The page cannot supply an issuer. The recipient may disable a site, lock or forget access. Revocation blocks future grant issuance, without invalidating downloaded data, independent keys or an already prepared movie.

Through 32 MiB the full track is verified before presentation. Larger supported progressive H.264/AAC MP4s use per-record authenticated ranges and Media Source Extensions. Captions have a separate 4 MiB ceiling. See the [streaming limits](README.md#authenticated-streaming-limits). The extension vault tab remains open for unlock and authorization. Only the original video location plays the restored movie. Resizing tears down the current view. Reopen the page to re-check it. No TV, mobile, live-stream or general player replacement is claimed.

Use a normal Chrome Web Store installation and an AMO-listed or Mozilla-signed self-distributed Firefox installation for release evidence. Verify signing, update identity, permissions, disclosure consent and withdrawal in each real distribution. Repeat the two-profile tests after restart and unlock without autoplay overrides. Retain the former Jellyfin clients, historical downloads and documentation until both desktop browser releases and stock marker-free Jellyfin playback meet the migration gate. No store listing, signing request, public demo, deprecation notice or production change is part of this proof.
