# Admin for the local owner

Open **Admin** in the comparison app. Use **Back to comparison** to return to the same file, prepared job and temporary movie key. Admin is included in the desktop launcher.

This console is for one trusted computer. It shares the local app session across tabs. Use it on the loopback address the launcher prints. Keep the owner app off public networks and reverse proxies. Deploy [static Watch](byte-watch.md) and the optional [grant issuer](sharing.md) separately for recipients.

## Sharing

Open **Sharing** and connect the [self-hosted grant service](sharing.md). From the desktop, select an MP4 to encrypt and register, or import an existing ODRK2 video and attach a separate-key link. Create a video or collection grant. For [in-place playback](standard-extension.md#owner), choose an individual video grant, use an HTTPS issuer and include the exact page origin under **Standard extension → Direct video sites**. Copy the invitation privately. The [loopback walkthrough](sharing.md#try-the-workflow) uses Watch. Each browser enrollment needs its own one-time invite. New playback requires a reachable issuer. Revocation leaves existing playback, independently held keys and saved copies usable.

## Built-in local playback

Start the desktop app. In **Admin → Destinations → Local storage**, choose **Open Watch**. Watch accepts a signed link and a separate viewing key or an included-key link. There is no library scan. The comparison app’s `.odrm` files still open under **Settings → Movie keys**.

The owner app uses port 8765. It starts Watch on 8910 and the signed store on 8911, all on 127.0.0.1. If a playback port is occupied, O-DRM reserves a free port without contacting the occupant. Admin and Setup show the actual addresses. Links depend on both addresses. If either changes, issue a new link. Browser storage for the owner stays tied to the owner address. Keep that address and browser profile when upgrading.

**Verified** means the running player trusts the active storage address and the store accepts a browser range request from that player. This startup check reads the public player configuration and sends an OPTIONS request. It never uses a cloud connection or reads a movie. Signing, full recovery and playback are separate checks. A startup failure leaves local comparison available and shows the problem in Admin.

The desktop creates a private folder with `objects/` and a 32-byte `signing.key`. The key authorizes time-limited reads of ciphertext. It cannot decrypt media. Back up the signing key privately and protect movie keys separately. To use the commands in **Setup**, install the [CLI](byte-watch.md#first-run), work inside this folder, and substitute your input path and fresh output names. Keep keys and private links outside `objects/`.

| System | Default folder |
| --- | --- |
| Apple Silicon macOS | `~/Library/Application Support/O-DRM/Playback` |
| Windows | `%LOCALAPPDATA%\O-DRM\Playback` |
| Linux | `$XDG_DATA_HOME/o-drm/playback` or `~/.local/share/o-drm/playback` |

- Use `--local-dir /absolute/private/path` for a separate workspace. On POSIX the directory and objects folder must belong to the current user with no group or other access. Keep the signer private. If a store already contains objects, restore its original signer or select a new empty directory. Startup never replaces a damaged key.
- Choose **Edit settings** for an external profile. **Reset defaults** returns to the addresses selected at startup, including any alternate ports. Profile changes leave files and existing jobs alone. Start with `--no-local-services` to run only the comparison app with your own Watch and store, for example [Compose](deployment.md). Running the standalone CLI or serving a static Watch build never starts desktop services.
- Close the terminal app with Control+C to stop the three listeners. Closing a tab leaves them running. No login item or system service is installed. The app retains stored ciphertext and the signer after closing. For other devices, [deploy separate HTTPS services](deployment.md) with trusted origins and signed reads. A 127.0.0.1 link only works on this computer.

## Connect a destination

1. In **Destinations**, choose a service and enter its settings. Supply an exact HTTPS origin without a path, query, fragment or login. HTTP is allowed on localhost or 127.0.0.1. Check that you trust the destination before entering credentials.
2. **Test settings** checks the values in the form without changing the session or saving a copy. **Check connection** repeats the check on the active profile. A failed replacement leaves the previous connection intact. A failed recheck marks the active profile for attention.
3. Save to apply the settings to this session. Turn on **Save an encrypted copy in this browser** before saving to keep them after a restart. For local storage, saving validates syntax even if you have not deployed Watch yet. Use the connection check to test the two origins.
4. **Set as default** selects the profile for new delivery instructions in **Setup** in this browser. It never reroutes an upload. **Upload to Stream** always targets Cloudflare. **Settings** still manages movie keys and can also edit the same Cloudflare connection.
5. **Setup** generates commands for an installed CLI. Review them and run only the ones you want in a private working directory. Upload commands can incur charges. Copying a command runs nothing. [Install the CLI](byte-watch.md), [configure a provider](providers.md) or [deploy the player and signed store](deployment.md) separately.

| Destination | What the check reads | What remains to verify |
| --- | --- | --- |
| Local storage | Watch’s public `stores.js` and a Range preflight to the signed store. The launcher uses the available loopback ports and checks its own pair. | Signer, actual media access and complete file recovery. |
| Cloudflare Stream | Account-scoped [storage usage](https://developers.cloudflare.com/api/typescript/resources/stream/subresources/videos/methods/storage_usage/) to verify read access. | Edit permission and renditions. A read check reserves no asset. |
| S3 compatible | Policy absence, owner-only ACL and Watch CORS for GET, Range and exposed Content-Range. | Conditional upload, anonymous denial, signed ranges and exact digest. The CLI verifies these separately. |
| Mux | [Current token permissions](https://www.mux.com/docs/api-reference/system/utilities/get-whoami) and local parsing of the RSA signing key. Use base64 PEM for the one-line key field. | Key pairing, signed delivery, static rendition availability and cost. |
| PeerTube, experimental | The authenticated account’s own numeric channel IDs from `/api/v1/users/me`. | Private video processing and exact recovery depend on instance settings. In the [test instance](providers.md), the retained 1080p file passed and the 720p transcode failed. |

The [R2 CLI path](object-qualification.md#cloudflare-r2-standard) passed a hosted playback and restore test separately. R2 omits [bucket ACL and policy operations](https://developers.cloudflare.com/r2/api/s3/api/#unimplemented-bucket-level-operations). The S3 editor rejects known R2 endpoints. More account permissions cannot add these calls.

**Configured** means there are session settings. **Rule checked** means local validation succeeded. **Verified** applies only to the check in the table or the service check below. **Saved · Locked** means the browser has an encrypted backup without an active profile. **Needs attention** includes a specific next step. Use **Refresh** to read local status without contacting providers.

## Connect a library

- **Local queue** uses the same schema and separation rules as the [worker](queue.md). Enter absolute POSIX paths as the worker sees them. Keep owner state private with mode 0700. Keep the inbox, original libraries and encrypted objects separate. On another host, a valid configuration can be exported without those paths existing locally.
- **Sonarr and Radarr** accept matching tags on successful imports and upgrades. Use the import hook when either app manages the library. **NZBGet and SABnzbd** require explicit standalone mode and categories. A standalone completion folder must be separate from the importer’s library.
- Each hook check runs a synthetic success event through the existing parser without writing an inbox job. Leave the optional origin and credential fields empty for a rule check alone. With credentials, Sonarr and Radarr read system status, NZBGet calls the version method and SABnzbd lists scripts and checks for `sabnzbd.sh`. Credentials for the last two travel in a POST body or authorization header. Neither request submits a job.
- **Jellyfin** checks public server identity. Install the [Watch plugin and read-only map mount](library.md) separately.
- In **Setup**, download **queue.json**. It contains private directory names, retry settings, allowed tags or categories and enabled sources. It omits service URLs and credentials. Deliver the file privately, then follow the [hook deployment guide](queue.md). Changing the session does not rewrite an existing worker file or install a hook.

## What the default controls

The browser remembers a destination type. It opens that editor in Destinations and selects the profile for the next set of delivery instructions. A locked default needs to be unlocked again. Previously copied commands, a running process and the downloaded worker file do not change. Grid and S3 CLI operations use the settings explicitly passed to each command.

Queued imports, automatic retries and manual submissions all use the `store` in the worker’s own `queue.json`. The worker rereads it at process startup. Keep this file stable while jobs are outstanding. To change storage, drain the old queue and configure a separate inbox, owner directory and store. Jobs do not carry a separate copy of the path. Manually replacing the file or mounting another disk there is outside the protection of the browser default. A missing directory may be created at the configured path. Make sure external disks are mounted before starting the worker. A blocked path or a symlink stops the worker.

The comparison app checks the connection revision at confirmation and binds a Stream reservation to the account used to create it. Restore that account to retry a reserved upload. A changed or disconnected account cannot resume it. Comparison jobs are temporary and do not survive a server restart.

## Monitor jobs

**Jobs** reads current comparison jobs, the inbox count, state totals and up to 50 recent worker rows. The worker must run on this computer or expose its local POSIX paths to the owner process. Windows can prepare a worker configuration and use the CLI on the worker host. Admin never opens the worker’s normal database initializer. It skips the snapshot during a journaled write or if a file changes while being read. It never starts jobs or retries automatically.

Automatic refresh runs every five seconds only while Jobs is visible. Turn it off to inspect a snapshot. To retry a failed job, fix the cause and use the full job ID from the worker’s private status output. Diagnostics contain aggregate counts, check states and timestamps only. The UI shows short IDs and fixed failure messages. Input filenames, keys, endpoint URLs and raw worker or provider responses are excluded from diagnostics.

## Credentials and backups

- The app keeps active credentials in process memory. It masks secret inputs and never sends active tokens back to the browser. Re-enter the required secrets to replace a connection. **Clear session** leaves encrypted backups alone. Clearing a Stream override restores any environment binding. **Forget copy** removes only the browser backup.
- The optional encrypted copy uses Web Crypto, PBKDF2-HMAC-SHA256 with 600,000 iterations, a random 16-byte salt and AES-256-GCM with a fresh 12-byte IV. The authenticated type separates providers. Use a unique passphrase of at least 12 characters. Browser storage is specific to the browser profile, hostname and port. Download a backup before moving to a different origin.
- A downloaded `.odrmstream` is compatible with Settings. Other profiles use `.odrmprofile`. Import decrypts into the form for review before any provider request. Unlocking a saved copy rechecks the selected profile. An encrypted export requires the same passphrase to use it in an interactive CLI terminal. Plain JSON provider files still require private permissions on POSIX.
- The local server and browser handle decrypted credentials during use. Only the selected provider or service gets its own authorization. Movie keys and backup passphrases stay out of connection checks. Protect the owner computer and browser, including extensions, downloaded files and any local administrator accounts. Expiring a link or clearing a connection cannot recall already decrypted video.

## Run the checks

Use a disposable checkout with the desktop dependencies, the installed CLI, FFmpeg, Playwright, Chrome or Chromium, npm dependencies and the Grid helper. Set `CHROME_BIN` and `CHROMIUM` to the browser executable. The Mac test accepts a source or extracted Finder launcher. Omit the launcher flag to test the Python entry point.

```sh
python tests/desktop_local.py -v
python tests/desktop_browser.py --launcher "./Start VEIL.command"
python tests/owner_console.py -v
python tests/owner_stream.py
python tests/owner_routing.py --launcher "./Start VEIL.command"
python tests/stream_connection.py
python tests/owner_browser.py --launcher "./Start VEIL.command"
# Optional with a local Docker engine
python tests/owner_browser.py --launcher "./Start VEIL.command" --rustfs
python tests/owner_native.py
```

The browser check generates an H.264 clip with audio. It exercises a local comparison, separate-key Watch recipient, encrypted backup interchange, denial and retry, a narrow layout, a working CLI export, hard-link deduplication and exact recovery. The routing check changes the default while a retry and an inbox item are pending. It restarts the app and worker, rejects an inaccessible or redirected store, then restores both jobs and a new submission byte for byte from the configured store. The optional RustFS path uses a disposable bucket and interactive passphrase prompt. The native check relays only the selected status operation into network-isolated service containers and checks a private loopback PeerTube instance. The Cloudflare and Mux checks use simulated account responses. No test in this group requires a real cloud credential.
