# Local import queue

Encrypt files you are authorized to copy after a successful library import. No acquisition, remote upload, player link, permission change, move or deletion of media is part of this workflow. It creates an independent ODRB object of the exact original. Native codec support still determines whether Watch can play that original. Use [the manual encoder](byte-watch.md) with `--playback` for an additional browser-compatible copy.

For a service with no installed owner CLI, use the [submission-only bundle and package checks](hook-clients.md).

## Choose one trigger

Use the **final library importer** when one is present. Enable a downloader extension only for categories that end in a standalone completed directory. The queue never waits for media processing inside a notification. A hook reads environment fields, checks path metadata and atomically writes a local inbox file. A service still waits for that short command to finish. Slow or unavailable network filesystems can delay a stat. Keep the inbox and SQLite state on local POSIX storage.

| Hook | Register | Accepted | Skipped |
| --- | --- | --- | --- |
| [Sonarr](../integrations/hooks/sonarr.sh) | Settings → Connect → Custom Script, On Import and On Upgrade | `Sonarr_EventType=Download`, allowed pipe-separated series tag, final `Sonarr_EpisodeFile_Path` | Test, grab, rename, delete, untagged |
| [Radarr](../integrations/hooks/radarr.sh) | Same triggers, use the Radarr script | `Radarr_EventType=Download`, allowed movie tag, final `Radarr_MovieFile_Path` | Other events, untagged |
| [NZBGet](../integrations/hooks/nzbget) | Place the extension folder with its manifest in a writable ScriptDir. Select it for a standalone category. | `NZBPP_TOTALSTATUS=SUCCESS`, no failed prior script, allowed category, final directory or completed job directory | Warning, failure, deletion or other categories. Returns 93 on submission, 94 on error and 95 on skip |
| [SABnzbd](../integrations/hooks/sabnzbd.sh) | Select the post-processing script for a standalone category | `SAB_PP_STATUS=0`, allowed category, completed directory. Uses the relative JSON file list when available | Failed jobs and other categories. Zero on success or intentional skip |

Variable names are case-insensitive. Labels match the configured values exactly. Only completed local video files with [recognized extensions](../odrm/imports.py) are considered. A downloader job must have a dedicated subdirectory beneath its root. The worker scans that job only when the service omits a file list. Do not point a hook at a shared job root. Do not trigger on a working directory or a file still being written.

Official references include [Sonarr](https://github.com/Sonarr/Sonarr/blob/develop/src/NzbDrone.Core/Notifications/CustomScript/CustomScript.cs), [Radarr](https://github.com/Radarr/Radarr/blob/develop/src/NzbDrone.Core/Notifications/CustomScript/CustomScript.cs), [NZBGet extensions](https://nzbget.com/documentation/extension-scripts/), [NZBGet return codes](https://nzbget.com/documentation/post-processing-scripts/) and [SABnzbd](https://sabnzbd.org/wiki/configuration/5.2/scripts/post-processing-scripts).

## Local CLI

Use the [installed preview CLI](deployment.md) on macOS or Linux. Copy either [library.json](../integrations/hooks/library.json) or [standalone.json](../integrations/hooks/standalone.json) to a private configuration location. Edit the physical paths, tags and categories for a disposable test library. Keep only the desired sources. Downloader entries require `"standalone": true`. Protect the config from service edits. The examples contain paths and allowlists only. Do not put any keys or account settings in these files.

1. Use disjoint directories for inputs, inbox, owner state and ciphertext. Avoid symlinked roots. Create the owner directory with mode 0700. Back up **owner/keys**, the private index and the database separately from ciphertext. The same UID can run a hook and a worker in separate containers with disjoint mounts. Each inbox file is 0600. Keep the same paths and filesystem identity visible to both sides.
2. Set `ODRM_QUEUE_CONFIG` to the absolute JSON path and `ODRM_BIN` to the absolute installed CLI path in the hook service environment. Use the script as an executable, with no interpolated filenames or job arguments. The hook process needs only the configuration, selected library paths and a writable inbox. Never mount the owner directory or Docker socket in a hook container.
3. Test without a service first. These paths assume the library sample and a locally available file. A dry run creates no state or output. The manual entry must be enabled for this smoke test.

```sh
export ODRM_QUEUE_CONFIG=/private/config/library.json
odrm queue enqueue "/media/movies/Example (2025).mp4" --dry-run
odrm queue enqueue "/media/movies/Example (2025).mp4"
odrm queue work
odrm queue status
odrm queue index --out /srv/odrm/owner/first.odrmindex
```

4. Run `odrm queue work --follow --interval 5` in an owner-controlled foreground process to poll for future events and retries. SIGTERM requests shutdown after the current drain. No background service or startup item is installed.
5. Status reports pending inbox count, job IDs, attempts, next eligible Unix time, outputs and a redacted error category. The private index associates each completed input path with the object filename and owner-relative key filename. It is mode 0600 and refuses overwrite. Its history includes replaced paths. Check the key against the actual source before publishing a [library handoff](library.md). To independently verify an original, use `odrm restore OBJECT --key KEY --out NEW_FILE` and compare it to the input.

## Compose worker

Create fresh private subdirectories `inbox`, `owner` and `objects` under `ODRM_HOME`. The example mounts a dedicated input library read-only at `/media`. The submit container sees neither keys nor ciphertext. The worker has no network. Use the project root for all commands.

```sh
umask 077
export ODRM_HOME="$HOME/odrm-queue-test"
export ODRM_MEDIA="/path/to/disposable/library"
export ODRM_UID="$(id -u)" ODRM_GID="$(id -g)"
mkdir -p "$ODRM_HOME/inbox" "$ODRM_HOME/owner" "$ODRM_HOME/objects"
docker compose -f compose.queue.yaml build
docker compose -f compose.queue.yaml run --rm submit queue enqueue "/media/movies/Example (2025).mp4"
docker compose -f compose.queue.yaml run --rm worker
docker compose -f compose.queue.yaml run --rm worker queue status
docker compose -f compose.queue.yaml run --rm worker queue index --out /srv/odrm/owner/first.odrmindex
docker compose -f compose.queue.yaml down
```

To keep a worker running, use `docker compose -f compose.queue.yaml run --rm worker queue work --follow`. For a standalone configuration set `ODRM_QUEUE_FILE` to the adjusted absolute JSON path and `ODRM_INPUT_MOUNT=/complete`. Keep services isolated and use direct script invocation inside the service environment. The submit container above illustrates the boundary. An import hook should never start Docker itself.

## Deduplication, upgrades and recovery

- A repeated event with identical source, scope, path, file list and stat snapshot has one job ID. A single worker holds a local lock while draining. New jobs compare SHA-256 over original bytes. Hard links and copies reuse a matching object after a full authenticated read. The worker still spends I/O hashing duplicates. A changed file gets a fresh key and object. Different names for identical content under one owner share a viewing key. Use separate queues for different security domains.
- The worker opens inputs read-only beneath the configured root with no symlink traversal. It checks that the completed item has not changed. No rename, chmod, media cleanup, seeding operation or write to an input is performed. A replacement while pending requires a new successful import notification. Keep job directories stable until processed.
- Owner state uses SQLite, stores sensitive path history and has one private random key filename per object. A reserved key slot lets the worker adopt a completed ciphertext after interruption. Orphaned keys and temporary files from a hard kill can remain. A replacement never deletes older encrypted copies. Plan retention and backups explicitly.
- Failed work retries on later drains with exponential delays. Defaults are five attempts, starting after 30 seconds. `odrm queue retry JOB_ID` requeues one failed or waiting job after correcting the cause. Repeated notifications never discard previous failure state. Missing or corrupted previously committed outputs require a verified backup or a separate new archive. A new data directory is a different queue.
- Inbox writers are trusted to request jobs within their scope. Events are revalidated by the worker. Event IDs identify duplicate messages and do not authenticate a sender. Unexpected inbox records remain for owner review. Use isolated accounts, mount boundaries and filesystem permissions for untrusted writers. The read-only inputs, hard links, file locks, path matching and atomic publication were tested on local POSIX filesystems. Windows native hooks and distributed workers are outside this preview.

## Reproduce

Install this branch in a virtual environment with `python -m pip install .`, add the [test dependencies](byte-watch.md#verification) and FFmpeg, then run `python tests/queue_local.py` and `python tests/queue_container.py`. The first test invokes the installed CLI and the actual hook scripts with synthetic event fields. It covers six concurrent calls, hard links, copies, deliberate failure, retries, recovery after interrupted publication, scope checks, dry run, symlink rejection, an upgrade, private index creation, automatic retry and corrupted ciphertext. The second runs the two Compose roles on a three-second synthetic file. It checked the mount boundary and restored all 1,319,846 bytes.
