[VEIL](README.md)  /  **Library**  /  6.1.0

## Register the NZBGet post-processing extension

**Tested with NZBGet 26.3** · Use only for standalone completions. For a library managed by [Sonarr](Sonarr.md) or [Radarr](Radarr.md), attach the importer instead. This extension handles a completed local job and needs no upstream account.

### Configure a dedicated category

1. Prepare [Queue and worker](Queue.md) and [Hook setup](Hook-setup.md). Use a separate completed root, such as `/complete/nzbget`, with one subdirectory per finished job. Give the worker a read-only view. Keep the job until the worker has read it.
2. In **Admin → Integrations → NZBGet**, enable standalone mode and add the exact category `private-video` and completed root. Export `queue.json`. Check the [standalone example](../../integrations/hooks/standalone.json). The entry requires `"standalone": true`.
3. Keep the client at `/opt/odrm-hooks/odrm-submit`. Copy **both** `manifest.json` and executable `odrm.sh` from its `nzbget/` subdirectory into a dedicated folder under the service’s writable **ScriptDir**, for example `/config/scripts/OdrmQueue/`. Protect the actual bundle from edits.
4. Configure `ODRM_BIN` and `ODRM_QUEUE_CONFIG` in the NZBGet service environment. Refresh the script list or restart the test instance if needed. Select **VEIL local queue** as a post-processing extension for the chosen category only. Keep it after earlier processing steps.
5. Leave the optional connection fields empty to test the rule locally. The optional service check uses the instance origin, username and password for a read-only `version` call to `/jsonrpc`. The launcher itself needs no server credentials.

### Verify success and skip handling

In the [Hook setup](Hook-setup.md) test shell, run the following. No job is written.

```sh
NZBPP_TOTALSTATUS=SUCCESS NZBPP_SCRIPTSTATUS=NONE NZBPP_CATEGORY=private-video \
  NZBPP_FINALDIR="$q/done/nzbget/sample" \
  "$ODRM_BIN" queue hook nzbget --dry-run
NZBPP_TOTALSTATUS=WARNING NZBPP_CATEGORY=private-video \
  NZBPP_DIRECTORY="$q/done/nzbget/sample" \
  "$ODRM_BIN" queue hook nzbget --dry-run
```

Expect `dryRun` then `skipped`. The actual extension returns **93** when queued, **95** when skipped and **94** on error. These are NZBGet-specific return codes. Check for a completion under the allowed root and verify the worker’s output using [Jobs and recovery](Jobs.md). The [native test](../../tests/import_dispatch.py) uses only generated input in isolated containers.

### What passed in NZBGet

On 26.3, `loadextensions` listed `OdrmQueue` as a post-processing extension. Admin's read-only version check returned HTTP 200. The real service completed the same generated input in two categories. The excluded category yielded script status `NONE` and an empty inbox. The allowed category yielded `SUCCESS` and one message. The completed folder stayed intact and the worker restore matched the source.

The test used the local functional fixture in an isolated network. The category labels were `local` and `ignore`. For a deployment use the same single category in both the queue allowlist and NZBGet. [Run the isolated checks](Hook-setup.md#verify-the-running-applications).

### Resolve missing events

`NZBPP_TOTALSTATUS` must be `SUCCESS` and prior script status must be `NONE` or `SUCCESS`. The parser uses `NZBPP_FINALDIR`, falling back to `NZBPP_DIRECTORY`. A shared root is rejected. Check the manifest, ScriptDir permissions and the service’s Python path if the extension does not appear. See [NZBGet’s extension guide](https://nzbget.com/documentation/extension-scripts/).

---

[← Radarr](Radarr.md)  ·  [All guides](README.md)  ·  [SABnzbd →](SABnzbd.md)
