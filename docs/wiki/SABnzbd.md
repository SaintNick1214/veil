[VEIL](README.md)  /  **Library**  /  6.1.0

## Connect the SABnzbd completion script

**Tested with SABnzbd 5.2.0** · Use this only when the completed job stays in a standalone category. Let the final importer send the event if the same file later moves to Sonarr or Radarr.

### Configure post-processing

1. Follow [Queue and worker](Queue.md) and [Hook setup](Hook-setup.md). Choose a dedicated root such as `/complete/sabnzbd`. Each completed job needs its own stable subdirectory beneath it. Keep the originals readable by the worker until completion.
2. In **Admin → Integrations → SABnzbd**, enable standalone mode and allow only the chosen category, for example `private-video`. Save and export `queue.json`. Confirm the [standalone schema](../../integrations/hooks/standalone.json).
3. Put executable `sabnzbd.sh` in the configured **Scripts Folder** under SABnzbd’s folder settings. A dedicated folder keeps unrelated scripts out of the selector. Leave the complete bundle under `/opt/odrm-hooks` and set `ODRM_BIN` and `ODRM_QUEUE_CONFIG` on the service.
4. In **Categories** choose `sabnzbd.sh` in the script column for the intended standalone category. Save. Keep other categories unassociated.
5. The client needs no API key. For the optional Admin test, supply the exact test-server origin and API key. It reads the script list by POST and checks for `sabnzbd.sh`. Empty connection fields allow local rule validation without a network request.

### Verify a completed folder

In the test shell from [Hook setup](Hook-setup.md), validate one relative file list and one failed job.

```sh
SAB_PP_STATUS=0 SAB_CAT=private-video SAB_FILES='["Orbit.mp4"]' \
  SAB_COMPLETE_DIR="$q/done/sabnzbd/sample" \
  "$ODRM_BIN" queue hook sabnzbd --dry-run
SAB_PP_STATUS=1 SAB_CAT=private-video \
  SAB_COMPLETE_DIR="$q/done/sabnzbd/sample" \
  "$ODRM_BIN" queue hook sabnzbd --dry-run
```

Expect `dryRun` then `skipped`. The wrapper exits zero for both a successful submission and an intentional skip. Look for a real inbox record and completed worker output before marking a configuration tested. [Native completion test](../hook-clients.md#verify-native-import-and-completion-events).

### What passed in SABnzbd

On 5.2.0, native script discovery listed `sabnzbd.sh` and the Admin script-list request returned HTTP 200. The local-file API completed two jobs using an offline synthetic fixture. The excluded category yielded no queue message. The allowed category yielded one message with the actual relative filename. The owner restored it exactly and left the original in place.

For a safe check, inspect the completed job's **History** entry, category and script result before checking **Jobs**. A successful SABnzbd completion in an excluded category is still a correct skip. [Run the isolated checks](Hook-setup.md#verify-the-running-applications).

### Resolve missing files

Check `SAB_PP_STATUS=0`, the exact value of `SAB_CAT`, a non-failed `SAB_STATUS` and the final `SAB_COMPLETE_DIR`. If supplied, `SAB_FILES` must be a JSON list of relative paths within that job. Absolute paths and parent traversal are rejected. Without a list, the worker scans only the completed job directory. Check the service environment, executable bit and matching mounts. [SABnzbd script documentation](https://sabnzbd.org/wiki/configuration/5.2/scripts/post-processing-scripts).

---

[← NZBGet](NZBGet.md)  ·  [All guides](README.md)  ·  [Jellyfin →](Jellyfin.md)
