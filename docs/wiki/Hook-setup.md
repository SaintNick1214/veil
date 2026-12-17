[VEIL](README.md)  /  **Library**  /  6.1.0

## Install a submission-only client

Use the **final importer** whenever one owns the library. [Sonarr](Sonarr.md) and [Radarr](Radarr.md) accept approved tags on imports and upgrades. [NZBGet](NZBGet.md) and [SABnzbd](SABnzbd.md) accept approved standalone completion categories. Each page has its own no-write check and skip case.

### Prepare the client

Complete [the disposable queue example](Queue.md) first. Keep that shell open so `q` and `ODRM_QUEUE_CONFIG` refer to the test directories. From the checkout, build a fresh hook bundle with Python 3.10 or newer.

```sh
python deploy/hooks.py build/wiki-hooks
export ODRM_BIN="$(pwd -P)/build/wiki-hooks/odrm-submit"
"$ODRM_BIN" queue hook --help
```

The bundle contains a Python zip application, shell launchers and the NZBGet manifest. It can submit inbox messages. It has no encoder, account client or owner database. Keep the whole folder together. `odrm-submit` requires a POSIX shell and `python3` on PATH.

### Choose the registration point

| Owner of the final file | Launcher under the installed bundle | Trigger |
| --- | --- | --- |
| [Sonarr](Sonarr.md) | `sonarr.sh` | Imported or upgraded episode with an approved series tag |
| [Radarr](Radarr.md) | `radarr.sh` | Imported or upgraded movie with an approved movie tag |
| [NZBGet](NZBGet.md) | `nzbget/odrm.sh` with `manifest.json` | Successful standalone completion |
| [SABnzbd](SABnzbd.md) | `sabnzbd.sh` | Successful standalone post-processing category |

### Deploy in a disposable service

Copy the built directory to `/opt/odrm-hooks` in the service environment and keep it read-only. Preserve executable bits. Set the following environment variables **on the service process**. An interactive shell export alone does not configure a service manager.

```yaml
environment:
  ODRM_BIN: /opt/odrm-hooks/odrm-submit
  ODRM_QUEUE_CONFIG: /etc/odrm.json
volumes:
  - ./library.json:/etc/odrm.json:ro
  - /srv/odrm/inbox:/srv/odrm/inbox
  - /srv/library:/media:ro
```

This is a mount example for the bundled [library configuration](../../integrations/hooks/library.json), with the client already installed. For standalone categories, supply [standalone.json](../../integrations/hooks/standalone.json) and a matching completed tree at `/complete`. Adapt mappings on **both** sides. A media manager may separately need normal write access to import files. Give the encryption worker only read access to originals.

Run the client and worker with matching numeric UIDs and a consistent view of each file’s path, device and inode. Inbox records are 0600. Allow only trusted submitters to write the inbox. Never mount the owner state, signing key, movie keys, ciphertext store or Docker socket in the client. Pass no filenames through shell interpolation.

### Verify the running applications

A service's own **Test** or discovery step should leave the inbox empty. A real successful, in-scope event should add a message. The owner worker performs encryption afterward. Keep a test file in place until its job reaches `completed`.

| Layer | What to verify |
| --- | --- |
| Connection | In Admin, use the service's exact origin with credentials for that isolated instance. A successful read-only check does not submit a job. |
| Registration | The launcher appears in the service, or the Custom Script test passes. Check access as the process UID. |
| Dispatch | Submit a disposable import or completed local test through the application. Expect one new message for an allowed event. A filtered event should produce none. |
| Recovery | Run the owner worker and restore the completed object's original to a fresh private path. Use `cmp` against the source. Reusing a verified object is a success. |

The pinned application tests below start fresh, network-isolated services with synthetic media. They use no existing library or paid provider. Follow [the development setup](Contributing.md), install FFmpeg and run Docker locally as an unprivileged user. Allow space for the pinned images. The build step can download images and dependencies.

```sh
python tests/hook_apps.py
python tests/import_dispatch.py
```

The first command checks registration and then simulates successful environment variables. The second creates **real events**. Sonarr and Radarr each import one generated title twice using copy mode. The test seeds one fictional record in each new, stopped database to avoid online lookups. Both files are 720p. Different quality labels trigger the upgrade. The standalone clients process a generated file using an offline fixture in the same isolated network namespace. Neither check needs a public download.

On Linux x86-64 and Apple Silicon the second command yielded **six messages, two encrypted objects, four verified reuses and six exact restores**. The Linux inputs were 872,267 and 1,321,693 bytes. The separate Admin checks read all four live applications successfully. Check mounts, ACLs and startup settings on each deployment. [Application versions and results](../hook-clients.md#verify-native-import-and-completion-events).

### Check and detach

In Admin you can check a rule with the optional connection fields blank. Service credentials are only needed for optional remote checks. A green rule check means the parser accepted a sample. Register the launcher separately and verify the real job through [Jobs and recovery](Jobs.md).

A service waits briefly for the script to inspect metadata and enqueue a message. The owner worker encrypts later. Slow mounts can still delay the script. To detach, remove the specific registration or category selection. Preserve pending work and keys. For service-image builds and version-specific results see [submission clients](../hook-clients.md).

---

[← Queue and worker](Queue.md)  ·  [All guides](README.md)  ·  [Sonarr →](Sonarr.md)
