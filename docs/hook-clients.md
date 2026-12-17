# Submission-only clients for media services

The [queue](queue.md) lives on the owner machine. It accepts small local event files and needs no web listener. The optional client bundle only submits events. It contains the same validation and inbox-writing code as the CLI, four POSIX launchers, an NZBGet manifest and a Python zip application. It has no encoder, decryptor, API client, database, provider settings or credentials. Its runtime dependencies are a POSIX shell and Python 3.10 or later.

## Install in a test environment

Build from this checkout. Use a new output directory. Copy the bundle into a private test service environment under `/opt/odrm-hooks`. Keep the files read-only. For container use, the sample Dockerfile layers the bundle on a chosen Alpine image and installs Python if missing. Choose the precise base image digest for your service from [the test harness](../tests/hook_apps.py) and review updates before use.

```sh
python3 deploy/hooks.py build/odrm-hooks
docker build --file deploy/hooks.Dockerfile --build-arg BASE="$SERVICE_IMAGE" \
    --tag odrm-service-preview build/odrm-hooks
```

The following settings belong on the service, using a dedicated input library. Use `/complete` and a scoped [standalone file](../integrations/hooks/standalone.json) instead of `/media` and the library file for a standalone downloader. Reserve the job directory until the worker has processed it. The owner worker uses the same absolute paths. Match numeric UIDs and filesystem identities across containers. Use only a trusted service account.

```yaml
environment:
  ODRM_BIN: /opt/odrm-hooks/odrm-submit
  ODRM_QUEUE_CONFIG: /etc/odrm.json
volumes:
  - ./library.json:/etc/odrm.json:ro
  - /srv/odrm/inbox:/srv/odrm/inbox
  - /srv/library:/media:ro
```

This illustrates the hook's minimum access. A media manager may separately require permission to write to its own library to perform imports. The O-DRM worker and standalone submit container need only read access to originals. Do not take write permissions away from an existing application without checking its requirements. The client never calls Docker or needs its socket. Never mount the owner's signing key, viewing keys, SQLite state or encrypted destination in the client.

## Where to attach

- **Sonarr and Radarr** use Settings → Connect → Custom Script. Point at `/opt/odrm-hooks/sonarr.sh` or `/opt/odrm-hooks/radarr.sh`. Enable imports and upgrades only, and assign the desired tag to the series or movie. A built-in test should succeed without creating a job.
- **SABnzbd** uses its configured script directory. Select `sabnzbd.sh` only for the chosen standalone category. A dedicated launcher directory containing just this script can keep the other choices out of the list.
- **NZBGet 26.3** expects a writable ScriptDir. Copy the contents of `/opt/odrm-hooks/nzbget/` into its own subdirectory, for example `/config/scripts/OdrmQueue/`. Preserve launcher execution permission. Keep the actual client at `/opt/odrm-hooks/odrm-submit`. The supplied manifest includes the empty scheduling and event fields required by [the loader](https://github.com/nzbgetcom/nzbget/blob/develop/daemon/extension/ManifestFile.cpp). Choose O-DRM local queue as a post-processing extension only for scoped, standalone categories. The client relies on the service environment, not arguments from job names.

There is no need to attach both an importer and its upstream downloader. Prefer the final importer. To detach, remove the relevant Custom Script or category association and stop the worker. Keep the private owner directory, objects and pending messages unless you have deliberately chosen a retention policy.

## Reproduce native checks

`python tests/hook_apps.py` uses Docker, FFmpeg and Python test dependencies. The first build retrieves pinned official NZBGet and LinuxServer service images and installs missing Python packages through Alpine. Each test server then runs with networking disabled, inside its own ephemeral namespace. The harness starts the packaged application binary with a fresh configuration and no host port. It registers no sources, external accounts, indexers or download clients. Newly generated local test settings disappear with the container.

| Package | Verified against the running application | Separately simulated |
| --- | --- | --- |
| Sonarr 4.0.20.3014 | Custom Script notification schema and Test API | Tagged successful episode import |
| Radarr 7.0.3.10918 | Custom Script notification schema and Test API | Tagged successful movie upgrade |
| NZBGet 26.3 | `loadextensions` reports OdrmQueue as a post-processing extension | Successful standalone completed directory |
| SABnzbd 5.2.0 | `get_scripts` lists the launcher | Successful standalone category and relative file list |

Native tests created zero jobs. The next step runs each launcher with synthetic success fields in its respective image. A separate owner container processed all four messages and verified one unique ciphertext, reusing it three times. The queue tests also exercise failures and upgrades. An actual remote download, an acquisition pipeline and operations on existing services were deliberately excluded. Image startup wrappers and user-specific service managers can change environment variables or filesystem ownership. Confirm those locally in a test library before relying on the hooks.

## Verify native import and completion events

Run `python tests/import_dispatch.py` as an unprivileged user with a local Docker engine and the same prerequisites as above. The test has no account configuration or input path options. It uses fresh temporary directories and two generated H.264/AAC test patterns. The application processes and worker run with only loopback enabled. No host port, host library or user service is attached.

| Service | Event generated by the application | Result after the worker ran |
| --- | --- | --- |
| Sonarr 4.0.20.3014 | Custom Script registered by API, then two copy-mode manual imports of the same tagged episode | One original and one replacement, both recovered exactly |
| Radarr 7.0.3.10918 | Same process for a tagged movie | Both imports reused the matching encrypted objects |
| NZBGet 26.3 | The native post-processing extension handled the local fixture in two categories | The excluded category returned a skip. The allowed directory produced one verified reuse |
| SABnzbd 5.2.0 | The local-file API completed both categories with the packaged script selected | The excluded category produced no message. The allowed event named the actual relative file and reused its encrypted object |

On Apple Silicon with Docker Desktop, six native events produced two encrypted objects, four verified reuses and six exact restores. The originals measured 870,647 and 1,319,846 bytes on this host. The two importers reported a different library file ID for the replacement and only one current file for each title. Each application ran the actual submit launcher with no access to the key directory. The test driver let a fresh network-disabled worker finish before starting the next upgrade. The launcher itself only submitted a message. Each worker mounted its input library read-only and used the same private state. Submitter and worker need consistent file identities and numeric UIDs across mounts.

To avoid external lookup, the test seeds one fictional title and tags in each newly created, stopped importer's empty database. Imports and callbacks then go through the running service. Quality labels trigger the test upgrade. Both clips are 720p. The standalone cases use [NZBGet's functional-test server](https://github.com/nzbgetcom/nzbget/blob/v26.3/tests/functional/conftest.py) inside a network-disabled Docker namespace, serving only the generated test pattern. There is no upstream service. These fixtures exercise supported completion events without installing anything into a user's library. Database schemas, service startup wrappers, filesystem mounts and production access controls vary across installations. The test cannot certify other versions or remote filesystems.

### Linux x86-64 repeat · 16 December 2026

The four pinned versions above also passed in network-isolated Linux containers. A fresh service was used for each registration test, each live event sequence and each read-only Admin check. The owner checked just the selected application. Startup scripts were invoked by the harness inside the images. No production service, provider account or external media feed was involved.

| Application | Registration and Admin | Native delivery observed |
| --- | --- | --- |
| Sonarr 4.0.20.3014 | Custom Script test, HTTP 200 system status | Tagged episode import and replacement. Two objects created and restored |
| Radarr 7.0.3.10918 | Custom Script test, HTTP 200 system status | Tagged movie import and replacement. Both encodes reused the matching verified objects |
| NZBGet 26.3 | POST-PROCESSING extension discovery, HTTP 200 version | Excluded category skipped. Allowed completed folder restored exactly |
| SABnzbd 5.2.0 | Script discovery, HTTP 200 script list | Excluded category skipped. Allowed relative file list restored exactly |

The **native** path used generated MP4 files of 872,267 and 1,321,693 bytes. Six messages yielded two distinct objects, four reuses and six byte-for-byte restores. The staged copies remained intact. The separate script-registration tests enqueued zero jobs. A second, explicitly simulated launcher test delivered four messages, one object and three reuses. Only the native checks establish that each application actually dispatched the event.

The container host used a copy-based filesystem. To reduce disk use, the lab combined image build steps into one layer, used the build environment's trusted certificate for dependency installation and kept the pinned application images, dependency versions, hook bundle, worker code and event fixtures unchanged. The standard Dockerfile path was exercised separately on Apple Silicon.
