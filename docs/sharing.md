# Revocable access for VEIL videos

An owner can authorize a browser without sending a reusable movie key. The media host serves encrypted ODRB v2 bytes. A separate grant service checks access each time playback starts. Only the trusted Watch origin or private extension player receives a wrapped key and decrypts media.

**Revocation blocks new issuance.** A running session can finish. A recipient who already saved plaintext or a key can retain it. A signed media URL can also expire during playback. Revoke read links separately if your storage supports that. Anyone with the original ODRK2 key can still play or restore that object independently of this service.

## Standard extension

Use [the standard HTTPS package](standard-extension.md) for one package across independent self-hosted deployments. Admin issues a version 2 invitation that names the issuer, optional encrypted store and approved playback origins. For direct frame reading give an individual video grant the exact trusted HTTPS page origins in Admin. The older pinned examples below use different build options and the original version 1 link.

## Pinned one-link stock Web test

Use the [private paired build and owner guide](../integrations/browser-extension/README.md#owner-setup-for-stock-jellyfin-web) for the two-library experiment. The bundled development packages use `python tests/sharing_demo.py --isolated` on dedicated loopback ports. The instructions below retain the original generic publisher example on its own ports. Do not mix the deployments.

The paired package pins a single issuer and storage origin at build time. The owner can add independent Jellyfin Web libraries in Admin without rebuilding the extension. A recipient signs into the applicable libraries normally. In the extension, create or unlock the vault, paste one invitation, check the displayed issuer and library origins and choose **Accept and save**. Leave the vault tab open while watching. Chrome or Firefox may request site access. Start playback in the original host player. If autoplay is blocked, press Play in the same video area. After restarting the browser, unlock the vault again. A different profile needs another invitation. Never open a grant in a library page or enter owner credentials there.

## Try the workflow

Use a disposable browser profile. Leave loopback ports 8765, 8910, 8911 and 8912 free. In the source directory with Python 3.12, Node 24, npm, a C++17 compiler and FFmpeg installed, run the commands below. This demo uses a generated clip with a test tone, fresh credentials and temporary storage. It does not require the desktop codec kit.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
npm ci --ignore-scripts --no-audit --no-fund
python grid/build.py
python integrations/browser-extension/build.py build/extensions --storage-origin http://127.0.0.1:8911 --issuer http://127.0.0.1:8912 --surface http://127.0.0.1:8911 http://127.0.0.1:8911
python tests/sharing_demo.py
```

1. Start Admin at the address printed by the walkthrough. In **Sharing**, connect to the printed issuer with the contents of `admin.key` from the temporary owner folder. The owner credential belongs only in Admin.
2. Choose **Encrypt a video**, enter a label and select the printed synthetic MP4. You can instead choose a browser-playable H.264/AAC MP4 you own, subject to the [in-page playback limits](../integrations/browser-extension/README.md#authenticated-streaming-limits). Keep the carrier checkbox selected and click **Encrypt and register**. The desktop encrypts the original with a new random key, signs the media location and registers both with the issuer. Only encrypted material goes into the carrier. Preserve your original separately.
3. Select **Download encrypted MP4** under Videos. Open **Open encrypted carrier** and copy that local watch address. Without access the normal host controls play a pattern of encrypted data. Keep the page and the owner services open. Create a grant for the selected video, then choose **Create invite** and **Copy grant link**. Share this one-time value privately.
4. Use a separate recipient profile. [Install the test extension](../integrations/browser-extension/README.md) with in-place playback enabled. Open the same local watch address. Use the VEIL toolbar to enable automatic detection for this site and approve the browser permission if requested. In a new vault, enter and confirm a local passphrase of at least 12 characters. In **Shared access**, paste just the grant link. Verify the issuer on **Accept and save** and select that button once. The same action unlocks or creates the vault. Keep the extension tab unlocked for device authorization.
5. Return to the original watch page and reload it. The extension prepares the restored movie at the original video's location. Use the controls there if autoplay requires a gesture. The extension tab manages access. The grant supplies the signed storage location and a fresh wrapped content key. A site cannot supply the issuer. The built-in store and grant issuer must both remain reachable.
6. Select **Reload sharing** in Admin. Revoke the grant while the movie is playing. The current session may continue. Refresh the same URL to require fresh authorization. The ordinary encrypted video should remain available and the extension should report denial. A different enrollment needs a new invite.
7. Stop the walkthrough with Control+C. The temporary issuer, device registrations, links and objects disappear. A downloaded MP4 has no recovery key inside it. **Do not use this temporary setup to keep the only copy of a video.**

To try Watch with the **same video**, create a fresh invite under the same grant. At `http://127.0.0.1:8910/` paste that invite into **Shared access**, verify the issuer and select **Accept and save**. Choose **Play shared video**. This enrolls Watch independently of the extension. Send one invite per player and keep the original grant active until both have enrolled.

### Scope of in-page playback

The [standard extension](standard-extension.md) reads approved, browser-readable Grid frames before considering a library pairing. Owner-supplied site approval and a matching individual grant are needed for automatic direct playback. A media page cannot supply the issuer. Start an eligible visible carrier from the beginning. The viewer may need to press Play over the same video. The extension closes the private view if it loses the source or cannot preserve its rectangle.

The pinned walkthrough uses first-party VEIL response metadata and authenticated ODRB reads from a signed store. Additional first-party publishers in that build require `--surface PAGE_ORIGIN MEDIA_ORIGIN` and the documented response contract. Existing manual entry points remain available.

The [carrier format](sharing-api.md#encrypted-mp4-carrier-for-odrb) includes the public object ID and protected records. A local remux, transcode or browser test cannot establish preservation or platform permission on another service. Check both recipient and nonrecipient playback on the actual hosted upload before relying on it. The standard extension can check the visible video on an enabled HTTPS origin. For local libraries, see the [stock Direct Play guide](../integrations/browser-extension/README.md#owner-setup-for-stock-jellyfin-web) and [local Plex fallback](../integrations/browser-extension/README.md#local-plex-web-fallback). Only an authorized in-place result on the original URL qualifies.

## Prepare a local installation

Use a fresh private directory outside the repository, Watch root and object store. The examples use Python 3.12, Node 24, npm, FFmpeg, and three distinct loopback origins. Run commands from the source root. A loopback test works only on this computer. Replace origins consistently with dedicated HTTPS hosts for other devices.

```sh
umask 077
export GRANT_HOME="$HOME/veil-issuer"
export VEIL_ISSUER=http://127.0.0.1:8912
export WATCH_ORIGIN=http://127.0.0.1:8910
export STORE_ORIGIN=http://127.0.0.1:8911
mkdir -m 700 "$GRANT_HOME"
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
npm ci --ignore-scripts --no-audit --no-fund
python -m grants init --issuer "$VEIL_ISSUER" --data "$GRANT_HOME/data" --master "$GRANT_HOME/master.key"
python -m grants token --out "$GRANT_HOME/admin.key" --verifier "$GRANT_HOME/owner.verifier"
python viewer/build.py build/watch --storage-origin "$STORE_ORIGIN" --issuer "$VEIL_ISSUER"
python integrations/browser-extension/build.py build/extensions --storage-origin "$STORE_ORIGIN" --issuer "$VEIL_ISSUER" --surface "$STORE_ORIGIN" "$STORE_ORIGIN"
```

Run only `python -m pip install -r deploy/core.txt -r deploy/grants.txt` on a dedicated issuer host. It needs the `grants` and `odrm` packages from this tree and the applicable notices. The owner token is random and written only to the named output. Move it to the owner’s password manager. The issuer requires only its verifier, master key and database. For an auditor, generate another token with different paths and pass its verifier to `serve --reader`. The reader can view status and activity but cannot change access. Keep verifiers private too. The service checks private file permissions on POSIX. Restrict ACLs on other systems.

For a standalone Admin without the comparison encoder, run `PORT=8765 python -m uvicorn server:app --host 127.0.0.1 --port 8765 --no-access-log --no-proxy-headers` from this tree and open `http://127.0.0.1:8765/admin`. Never expose this listener.

Start the issuer in its own terminal, with the variables above set.

```sh
.venv/bin/python -m grants serve --issuer "$VEIL_ISSUER" --watch "$WATCH_ORIGIN" \
  --data "$GRANT_HOME/data" --master "$GRANT_HOME/master.key" --owner "$GRANT_HOME/owner.verifier"
```

The listener defaults to 127.0.0.1 on port 8912. Check `GET /v1/info` for API version 1 and the exact issuer. This checks process reachability only. **Validate and connect** in Admin checks authenticated access as well.

### Containers

Initialize the files above first. Use a local filesystem with working SQLite locks. Keep the runtime UID and GID aligned with the private files. Do not make them world-readable for a container.

```sh
export ODRM_UID="$(id -u)" ODRM_GID="$(id -g)"
docker compose -f compose.grants.yaml config -q
docker compose -f compose.grants.yaml up --build -d
```

This standalone service has no media volume, read signer, browser token, Docker socket or access to the owner application. It publishes only on loopback. Keep a fixed hostname, issuer scheme and port. With the existing [storage deployment](deployment.md) prepared, export `VEIL_ISSUER` when building Watch and run `docker compose -f compose.yaml -f compose.grants.yaml up --build -d store watch grants`. You can also build targets `grants` and `watch` separately. The Watch build arguments are `STORAGE_ORIGIN` and `VEIL_ISSUER`. Rebuild static files and extensions when allowed origins change. Omit the issuer to retain manual-only playback. Multiple exact issuers can be supplied by repeating `--issuer` on the player builds. Keep stores and issuers separate.

### Connect the local Admin portal to Compose over HTTPS

Use a dedicated owner computer with Docker Compose v2 or later and a private filesystem. Admin runs directly on the owner’s loopback interface. It writes encrypted objects into the same directory the store mounts read-only. The grant service, storage and Watch run in separate containers. Only the local Admin process has both the local read signer and access to the owner management session.

Use separate, trusted TLS origins. For the loopback example provision a certificate with an IP subject alternative name of `127.0.0.1`, its private key readable only by the owner, and the issuing CA certificate. Trust this CA only in the intended test profiles. Do not ignore browser certificate warnings. For other computers use dedicated HTTPS DNS names and certificates for Watch, storage and the issuer. Localhost on a recipient machine points to that recipient’s computer. Keep Admin and the sample preview local.

With the dependencies from **Prepare a local installation** installed, start a new private installation. Set `TLS_DIR` to the private certificate directory. Choose new paths and preserve them across upgrades.

```sh
umask 077
export ODRM_HOME="$HOME/veil-media"
export GRANT_HOME="$HOME/veil-authority"
export ODRM_UID="$(id -u)" ODRM_GID="$(id -g)"
export TLS_DIR="$HOME/veil-tls"
export WATCH_ORIGIN=https://127.0.0.1:19440
export STORE_ORIGIN=https://127.0.0.1:19441
export VEIL_ISSUER=https://127.0.0.1:19443
mkdir "$ODRM_HOME" "$GRANT_HOME"
mkdir "$ODRM_HOME/signing" "$ODRM_HOME/objects"
python grid/build.py
python -m grants init --data "$GRANT_HOME/data" --master "$GRANT_HOME/master.key" --issuer "$VEIL_ISSUER"
python -m grants token --out "$GRANT_HOME/admin.key" --verifier "$GRANT_HOME/owner.verifier"
docker compose -f compose.yaml -f compose.grants.yaml build watch grants store signer
docker compose -f compose.yaml -f compose.grants.yaml run --rm --no-deps signer
docker compose -f compose.yaml -f compose.grants.yaml up --no-build -d watch grants store
```

Terminate TLS on loopback. Adapt [the grant proxy](../deploy/grants-nginx.conf) by changing the listener to `127.0.0.1:19443 ssl`, both hostname checks to `127.0.0.1`, the upstream Host header to `127.0.0.1:19443` and the two certificate paths. Keep its upstream on port 8912. For Watch and storage, use two separate server blocks based on the following nginx example. For storage replace 19440 with 19441 and 8910 with 8911. Use absolute certificate paths and validate with `nginx -t` before starting your proxy.

```nginx
server {
    listen 127.0.0.1:19440 ssl;
    server_name 127.0.0.1;
    ssl_certificate /absolute/private/fullchain.pem;
    ssl_certificate_key /absolute/private/privkey.pem;
    ssl_protocols TLSv1.2 TLSv1.3;
    access_log off;
    error_log /dev/null;
    if ($http_host != 127.0.0.1:19440) { return 403; }
    location / {
        proxy_cache off;
        proxy_buffering off;
        proxy_set_header Host $http_host;
        proxy_pass http://127.0.0.1:8910;
    }
}
```

Start Admin on the same computer as the mounted object directory. Use `--issuer-ca` only with a dedicated private CA. When using a public issuer certificate, omit that option. The issuer is fixed at startup. A pasted different issuer will be rejected before Admin sends a credential.

```sh
curl --cacert "$TLS_DIR/ca.crt" --fail "$VEIL_ISSUER/v1/info"
python -m owner_deployment --home "$ODRM_HOME" --watch "$WATCH_ORIGIN" \
  --storage "$STORE_ORIGIN" --issuer "$VEIL_ISSUER" --issuer-ca "$TLS_DIR/ca.crt" \
  --cert "$TLS_DIR/fullchain.pem" --key "$TLS_DIR/privkey.pem"
```

Open `https://127.0.0.1:8765/admin#sharing`. Validate the issuer, encrypt a video and make a grant. The preview uses `https://127.0.0.1:8766` and serves only explicitly exported carriers from this session. It is independent of storage at port 19441. To exercise this publisher with the development build, supply that preview origin twice to `--surface`. Recipient Watch runs at `https://127.0.0.1:19440/`. Each browser or extension enrollment needs its own one-time invite. Closing Admin stops the preview. Watch can continue using the deployed services.

Use `docker compose -f compose.yaml -f compose.grants.yaml stop grants` before issuer maintenance. Restart the service with `up -d --force-recreate grants` using the same Compose files, especially after swapping a mounted key, verifier or data directory. Never run `init` or `signer` again for an existing installation. Wait for each service to become reachable before testing playback. Check Watch at its root, the issuer at `/v1/info` and the signed store with a valid read link. The store root intentionally returns 404. A proxy 502 indicates an unavailable upstream.

### Start the owner app and media services

Follow [desktop setup](../packaging/BUILD.md#desktop-from-a-source-checkout) for the matching browser codec kit. Launch `python portable.py` from the activated environment with `VEIL_ISSUER` set, or run `./Start VEIL.command` on macOS. The built-in Watch and store start at 8910 and 8911. Check the actual addresses in Admin. If a port changes, rebuild the corresponding origin settings and update the Watch allowlist on the issuer. For externally hosted Watch and storage, run `python portable.py --no-local-services`. Keep Admin local. Never put the owner app behind the public proxy.

For desktop encryption use **Admin → Sharing → Encrypt a video** as above. The desktop accepts MP4 up to 2 GiB. The optional Grid or Classic carrier is a separate encrypted MP4, with no clear audio. Use `python grid/build.py` to build Grid. Classic uses FFmpeg when Grid is unavailable. Creating carriers can require several times the original size in disk space. The local preview address and download entry exist only in the current desktop session. The encrypted MP4 remains in the private playback folder after exit. Keep the `VEIL-*.receipt` files with that folder for local media renewal. They identify the registered asset and issuer and contain no key. **Renew local access** generates a new 30-day signed location without extending the grant.

The Admin upload streams directly into encrypted records. It does not save an independent ODRK2 key file. Back up the original, object, signing secret, issuer state and master key. When separate offline recovery is required, first use [the byte encoder instructions](byte-watch.md), keep the key offline and import it as described below. The encoder creates a random 256-bit key and a random 128-bit public ID per object. The ID travels in the authenticated ODRB header, signed link and ODRK2 file. An existing matching object and key can be registered unchanged. For an existing desktop store, substitute its private folder for `MEDIA_HOME` and a fresh filename for each new output.

```sh
export MEDIA_HOME="/absolute/path/to/the/private/playback/folder"
python -m odrm encode example.mp4 --store "$MEDIA_HOME/objects" --key-out "$MEDIA_HOME/video.odrk"
python -m odrm share --key "$MEDIA_HOME/video.odrk" --signing-key "$MEDIA_HOME/signing.key" \
  --watch "$WATCH_ORIGIN" --storage "$STORE_ORIGIN" --ttl 7200 --out "$MEDIA_HOME/video.link"
```

Skip encode for an existing ODRB video. Never use `--include-key` for a revocable share. The service rejects attached links containing a key or mismatched ID. Preserve the owner key in offline encrypted storage after registration. Registering does not delete a plaintext original. Existing Grid, Classic and comparison archives retain their own playback paths. To use device sharing for those, encode an authorized original or verified recovery as ODRB. Re-encode with a new key to supersede an already disclosed key, then disable the old asset.

## Grant and revoke

1. Open **Admin → Sharing**. Verify the exact issuer with the operator before entering the owner token. Select **Validate and connect**. The local process keeps this session until cleared or restarted. Keep labels generic because labels are visible to other authorized administrators.
2. For an existing video, register the ODRK2 file. For automatic playback from encrypted storage, attach the contents of a separate-key `.link` file. A direct Grid invitation to an approved HTTPS site can work without this link. The service encrypts it at rest. **Renew link** replaces the storage URL for future requests. Clear the field and apply to remove it. Storage credentials and signing keys stay with the owner or store.
3. Create a grant for one video or a collection. A snapshot fixes current membership, including after later removals. Explicitly enable future additions for a live grant that tracks both additions and removals. The optional expiry uses the owner browser’s local time and the server enforces UTC timestamps. Keep clocks synchronized.
4. Create a one-time invite for that grant. It expires after 60 minutes by default, between one minute and seven days, capped by the grant expiry. Copy it while the dialog is open and send it privately. For Watch on an older build, an unlinked video or a collection grant, supply a separate-key Watch link for each intended video. For the standard extension, follow [direct invitation setup](standard-extension.md#owner). Never post invites in a URL, webpage, support log or media metadata. Clear clipboard history where appropriate.
5. Open **Reload sharing** to see enrollment, last issue, invite state and recent actions. Match shortened IDs against the recipient’s selected device and grant. **Cancel invite** invalidates an unused code. **Revoke device** invalidates one enrollment. **Revoke grant** also invalidates outstanding invites and blocks every enrollment under it. **Disable** permanently blocks new keys for the asset across all grants.
6. Each invite creates one enrollment with independent device credentials. A browser can have several enrollments. Revoke each applicable enrollment or the whole grant when a browser is lost. A new grant or fresh invite is required after revocation. Never assume a deleted local profile revoked anything at the issuer.

## Recipient playback

**Watch** — Open only a trusted, dedicated deployment. Verify the issuer displayed under **Shared access**, paste the invite there and select **Accept and save**. For a direct video with an attached media link at enrollment, select **Play shared video**. Watch saves the public video ID and asks for fresh authorization and a current link at each play. For collections, older enrollments or videos without an attached link, open a separate-key link and choose **Play with device**. Select a different enrolled grant if necessary. Manual keys remain available in the original form.

**Standard Chrome and Firefox extension** — Follow [installation and one-link enrollment](standard-extension.md#recipient). Check the issuer and sites shown in the extension, choose **Trust and save**, and approve the browser prompt. Keep the vault tab unlocked and play the original video on an approved site. For an individual direct grant, VEIL can identify the same Grid carrier on several sites and authorize it without an extra store link, item ID or toolbar setup. The browser may ask you to press Play in the original video rectangle.

**Pinned extension and signed storage** — Follow [development installation](../integrations/browser-extension/README.md#install-in-a-dedicated-test-profile). Unlock the private vault and enroll a separate invite in that player. For explicit playback, paste the separate-key link and choose **Play with device**. Saving an online entry persists the encrypted link and device reference. Every play still requires a fresh authorized issue. An independent saved manual key remains usable without the issuer.

In the pinned walkthrough, pin the extension for detection notices. Open its toolbar on the intended site, explicitly enable that site, then leave the player tab unlocked and idle. For recognized visible media, the private player checks a matching saved entry or enrolled grants at the selected issuer. The owner must attach a current signed link for first playback by ID. No manual video ID or key entry is needed. The site cannot choose the issuer. For an in-page build, press Play in the original video location if the browser requires a gesture. A badge can appear without a grant or while locked. A grant check can disclose the public video ID to the selected issuer. Disable detection to stop checks on that site.

The pinned publisher path uses browser-visible response metadata from the configured media origin. The signed store checks the ODRB prefix before returning `Server-Timing: veil;desc="odrb2.OBJECT_ID"`. A first-party publisher may attach the same metric to a preview with an authoritative mapping. Use exact `Timing-Allow-Origin` for an approved cross-origin page if required. A DOM label alone cannot trigger automatic playback. A hidden, ambiguous, unsupported, opaque or DRM-managed source cannot be assumed to identify a VEIL video. This path uses only declared metadata to identify media. Direct frame detection on approved sites in the standard extension instead checks the VEIL Grid packet format. Neither path captures the screen or accesses third-party protected video. Signed-storage in-page builds verify the entire track through 32 MiB and authenticate larger supported progressive MP4s record by record in both browsers. Standalone manual playback supports up to 64 MiB in Firefox. Standalone Chrome uses authenticated ranges with a 32 MiB memory fallback. Choose an appropriate playback copy or use Watch for larger tracks.

Each profile stores non-exportable device signing and unwrapping keys using origin-isolated IndexedDB. Browser profile security and the installed player code are trusted. Protect the local profile even when device keys are non-exportable. The extension additionally requires its vault to be unlocked to request keys. Watch uses its dedicated origin and browser profile. Do not host unrelated scripts, upload endpoints or third-party assets there. Clearing storage, losing the extension ID or changing profiles can require a new invite. Use **Forget device**, then ask the owner to revoke the old enrollment.

If the issuer is unreachable, each new device play fails. Check the issuer origin and certificate, proxy and container health. Restore access to the issuer or use an independently held manual key. If Admin loses the connection during a change, select **Reload sharing** before retrying. The change may have completed. The signed store must also be reachable for remote encrypted ranges. For disconnected recovery, use [local restore](byte-watch.md#first-run) with the encrypted file and owner key. A used, cancelled or expired invite cannot be retrieved. If enrollment failed after the request reached the issuer, check Devices and revoke any orphan before reissuing.

## Operate the service

Use one issuer process per private database. Bind directly only on loopback, or use the isolated container port mapping. Terminate TLS at a trusted proxy. Start with [the nginx example](../deploy/grants-nginx.conf), replace the host, certificates and management allowlist, validate the configuration and limit direct access to the upstream. Serve only HTTPS outside loopback. Keep `/v1/admin/` on a private network or restricted management VPN. Preserve the exact external Host header and Origin, disable caching, redirects, request and response capture, body tracing, query logging and header logging throughout the chain. Do not enable wildcard CORS or add credentials. The grant API sets no cookies. Apply equivalent logging discipline to signed storage and Watch.

Set an upstream request budget and a per-client proxy rate limit. The service caps JSON at 16 KiB, limits concurrency and outstanding challenges and enforces per-peer request budgets. A proxy shares its service-side budget across clients. Monitor error counts, storage capacity, certificate validity, system time and database health without recording request bodies. The service retains up to 10,000 activity rows. Admin shows the latest 100 with operation, time, outcome and relevant public IDs. Labels, invites, links, proofs and keys are excluded. A database administrator can alter history. Treat the database and backups as confidential.

### Backup, migration and rotation

Stop writes before maintenance. Replace the paths below with the protected, locally mounted files. Never leave backup copies under a served directory.

- Stop the issuer cleanly. Copy the **entire** private state directory to encrypted offline storage and back up the matching master key separately. Preserve private permissions and the exact issuer. Back up the verifier and owner credentials separately or issue new ones. Also back up original ODRK2 files, encrypted objects and read signer. Keep dated pairs through rotations.
- On upgrade, retain the previous executable and backup. Run `check` on a copy before switching. Migration applies ordered SQLite `user_version` changes inside one transaction. Schema 1 holds grants, schema 2 adds device activity and indexes, schema 3 adds sealed media links and schema 4 adds owner-managed library items. Unknown future schemas, mismatched issuers, missing files and incorrect master keys stop startup. Roll back using a matching program and database pair.
- **Restoring an older backup can resurrect revoked access.** Keep it offline. Restore to a new directory with mode 0700, files 0600. Run `check` and then `quarantine` on the restored copy. This revokes prior grants, devices and codes and clears pending proofs, stale media links and library pairings. Replace credentials, attach fresh links, pair the approved library items again, review eligibility and only then reissue invites. Test denial using an old device before reopening public traffic.
- Rotate the master offline with `rotate`. It creates a new file and reseals the catalog in a single transaction. Keep the old file until verification and a new backup succeed. If interrupted, check the database against the two files before retrying. Change the mount to the matching file before restarting. A suspected master compromise requires fresh content keys and re-encoding. Rotating the wrapper alone cannot invalidate stolen copies.
- Rotate the Admin token with `token` using **new** output paths, update the verifier mount, restart the issuer and reconnect Admin. The previous token loses access. Rotate the optional reader independently.

```sh
python -m grants check --data "$GRANT_HOME/data" --master "$GRANT_HOME/master.key" --issuer "$VEIL_ISSUER"
python -m grants rotate --data "$GRANT_HOME/data" --master "$GRANT_HOME/master.key" --issuer "$VEIL_ISSUER" --new-master "$GRANT_HOME/next.key"
python -m grants check --data "$GRANT_HOME/data" --master "$GRANT_HOME/next.key" --issuer "$VEIL_ISSUER"
```

For a restored copy only, run `python -m grants quarantine --data "$RESTORED_DATA" --master "$RESTORED_MASTER" --issuer "$VEIL_ISSUER"` before enabling network access.

See the [versioned API and validation guide](sharing-api.md) for request fields and reproducible checks.
