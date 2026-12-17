[VEIL](README.md)  /  **Library**  /  6.1.0

## Connect Sonarr after an episode import

**Tested with Sonarr 4.0.20.3014** · Use this when Sonarr owns the final episode path. Do not also enable a downloader hook for the same workflow.

### Install and scope

1. Prepare [Queue and worker](Queue.md) and [Hook setup](Hook-setup.md). Give the submitter the bundle, a read-only configuration, metadata access to the selected series root and write access to the inbox. Keep the owner key directory out of the service.
2. In **Admin → Integrations → Sonarr**, set the final series root and allowed tags. The [example](../../integrations/hooks/library.json) uses `/media/series` and `odrm`. Keep the same absolute root in the worker. Save the rule and export the resulting `queue.json`.
3. Assign the tag `odrm` to a disposable series in Sonarr. In **Settings → Connect → Custom Script** select `/opt/odrm-hooks/sonarr.sh`. Enable **On Import** and **On Upgrade** only. Use the executable directly, with no arguments. Save the connection.
4. The hook needs no Sonarr API key. If an owner wants a live Admin check, enter the exact trusted origin and a dedicated test instance’s API key. Admin reads `/api/v3/system/status`. Leave both blank for local checks only.

### Test without an import

In the shell from [Hook setup](Hook-setup.md), run the two synthetic notifications below. They only validate the parser and file metadata.

```sh
Sonarr_EventType=Download Sonarr_Series_Tags='local|odrm' \
  Sonarr_EpisodeFile_Path="$q/library/series/Orbit.mp4" \
  "$ODRM_BIN" queue hook sonarr --dry-run
Sonarr_EventType=Test "$ODRM_BIN" queue hook sonarr --dry-run
```

Expect `dryRun` for the first and `skipped` for the second. The built-in Sonarr connection test also creates no job. To check the entire path, import one authorized synthetic episode into the disposable tagged series, run `odrm queue work`, then check `odrm queue status` and restore the output. Process the first job before testing an upgrade with different bytes.

### What passed in Sonarr

On 4.0.20.3014 the native Custom Script test created no job. Admin read the server status with HTTP 200. A tagged **Manual Import** in copy mode then invoked the real hook, and a second import replaced the same episode. The current episode file ID changed. Both the staged copy and the worker restore matched the input after each import.

**Acceptance check** · Wait for the first job to finish before replacing that episode. Expect two completed jobs for different bytes. With a fresh store this creates two objects. A later event with identical bytes can safely reuse either. [Run the isolated checks](Hook-setup.md#verify-the-running-applications).

### If nothing arrives

Sonarr reports the accepted completion event as `Download`. Check the series tag, final `Sonarr_EpisodeFile_Path`, executable bit, service account environment and both mount paths. Tags match exactly. A grab, rename or deletion should leave the queue alone. A changing file requires a fresh successful import event. [Native event evidence](../hook-clients.md#verify-native-import-and-completion-events).

---

[← Hook setup](Hook-setup.md)  ·  [All guides](README.md)  ·  [Radarr →](Radarr.md)
