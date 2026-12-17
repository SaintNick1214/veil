[VEIL](README.md)  /  **Library**  /  6.1.0

## Connect Radarr after a movie import

**Tested with Radarr 7.0.3.10918** · Use the final movie library. Leave upstream downloader hooks off for the same content.

### Install and scope

1. Follow [Queue and worker](Queue.md) and [Hook setup](Hook-setup.md). The script needs the submission bundle, protected configuration, access to the final file’s metadata and a writable inbox. Keep all viewing keys and encrypted output on the owner side.
2. In **Admin → Integrations → Radarr**, select the final movie root and a narrow tag allowlist. The [sample configuration](../../integrations/hooks/library.json) uses `/media/movies` and `odrm`. Save and export `queue.json`. Match the absolute path inside the worker.
3. Add `odrm` to the test movie’s tags in Radarr. Open **Settings → Connect → Custom Script**. Set the executable to `/opt/odrm-hooks/radarr.sh` and enable **On Import** and **On Upgrade** only. Pass no arguments. Save.
4. The launcher needs no Radarr API access. The optional Admin origin and API key check reads `/api/v3/system/status` only. Use a disposable service or leave these fields empty for rule validation.

### Test the movie rule

Run this in the shell from [Hook setup](Hook-setup.md). The second notification deliberately uses an excluded tag.

```sh
Radarr_EventType=Download Radarr_Movie_Tags=odrm \
  Radarr_MovieFile_Path="$q/library/movies/Orbit.mp4" \
  "$ODRM_BIN" queue hook radarr --dry-run
Radarr_EventType=Download Radarr_Movie_Tags=excluded \
  Radarr_MovieFile_Path="$q/library/movies/Orbit.mp4" \
  "$ODRM_BIN" queue hook radarr --dry-run
```

Expect `dryRun` followed by `skipped`. Radarr’s own Test button should also leave the inbox empty. Complete a disposable copy-mode import of an authorized clip. Run `odrm queue work` and verify the result with an independent restore. Repeat with a changed replacement only after the first job finishes. Identical bytes can reuse an existing verified object.

### What passed in Radarr

On 7.0.3.10918 the native Custom Script test created no job. Admin read the server status with HTTP 200. The running application dispatched a tagged movie import and replacement in copy mode. The current movie file ID changed. Both source files were preserved and both restores were exact.

**Why no extra object?** In the combined test Sonarr had already submitted the same two byte sequences. Radarr correctly reused both encrypted objects. In a clean store the first copy creates a new object. Use **Jobs** and a restore to check delivery. Counting new files alone can miss a successful reuse. [Run the isolated checks](Hook-setup.md#verify-the-running-applications).

### If a replacement is missing

Check `Radarr_EventType=Download`, the movie tag and final `Radarr_MovieFile_Path`. Verify the launcher path in the service’s filesystem. A file replaced before the worker reads it invalidates the queued snapshot. Submit a new completion event for the current file. Previous ciphertext and keys remain available. [Native event evidence](../hook-clients.md#verify-native-import-and-completion-events).

---

[← Sonarr](Sonarr.md)  ·  [All guides](README.md)  ·  [NZBGet →](NZBGet.md)
