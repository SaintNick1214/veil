[VEIL](README.md)  /  **Library**  /  6.1.0

## Encrypt after a successful import

The worker creates a separate encrypted copy of the exact original. It leaves files, hard links and seeding paths alone. It runs locally on POSIX and performs no media acquisition, automatic cloud upload or player-link creation. Installing the desktop app alone starts no worker.

```mermaid
flowchart TD
  A["Sonarr or Radarr import"] --> C["Small local inbox event"]
  B["Standalone completion only"] --> C
  C --> D["Owner worker"]
  E["Original file, read only"] --> D
  D --> F["Encrypted objects"]
  D --> G["Private database and keys"]
```

Choose **one final event per path**. If Sonarr or Radarr manages a file, use its import and upgrade events. Reserve downloader hooks for separate categories ending in standalone folders.

### Create a disposable library

Install the [Command line](CLI.md). In the release checkout with its environment active, use a local filesystem supporting hard links. This script prepares only test directories and copies the bundled sample. The two completion roots are separate from the importer roots.

```sh
umask 077
export q="$(mktemp -d "$HOME/odrm-queue.XXXXXXXX")"
export ODRM_QUEUE_CONFIG="$q/queue.json"
python - <<'PY'
import json, os, shutil
from pathlib import Path
q = Path(os.environ["q"]).resolve()
for part in ("owner", "objects", "inbox", "library/series", "library/movies",
             "done/nzbget/sample", "done/sabnzbd/sample"):
    (q / part).mkdir(parents=True, mode=0o700)
for sub in ("library/series", "library/movies", "done/nzbget/sample", "done/sabnzbd/sample"):
    shutil.copyfile("static/orbit.mp4", q / sub / "Orbit.mp4")
config = {k: str(q / v) for k, v in [
    ("owner", "owner"), ("inbox", "inbox"), ("store", "objects")]}
config["sources"] = {"manual": {"root": str(q / "library")}}
for service, folder in (("sonarr", "series"), ("radarr", "movies")):
    config["sources"][service] = {"root": str(q / "library" / folder), "tags": ["odrm"]}
for service in ("nzbget", "sabnzbd"):
    config["sources"][service] = {"root": str(q / "done" / service),
        "categories": ["private-video"], "standalone": True}
with (q / "queue.json").open("x") as f:
    json.dump(config, f, indent=2)
PY
export q="$(cd "$q" && pwd -P)"
export ODRM_QUEUE_CONFIG="$q/queue.json"
```

### Submit, process and verify

```sh
odrm queue enqueue "$q/library/movies/Orbit.mp4" --dry-run
odrm queue enqueue "$q/library/movies/Orbit.mp4"
odrm queue work
odrm queue status
odrm queue index --out "$q/owner/first.odrmindex"
```

Expect `dryRun` first, then `queued` and one completed job. The private index maps the original to its object and owner-relative key. Check the result without pasting paths or keys into a report.

```sh
python - <<'PY'
import json, os, subprocess
from pathlib import Path
q = Path(os.environ["q"])
row, = json.loads((q / "owner/first.odrmindex").read_text())["items"]
out = q / "owner/roundtrip.mp4"
subprocess.run(["odrm", "restore", q / "objects" / row["object"],
                "--key", q / "owner" / row["keyFile"], "--out", out], check=True)
assert out.read_bytes() == Path("static/orbit.mp4").read_bytes()
PY
```

Keep the same shell for [Hook setup](Hook-setup.md). If only testing one integration, remove unused sources from a new deployment configuration. The sample intentionally repeats the same bytes to exercise deduplication.

### Move to an owner-controlled service

In **Admin → Integrations**, configure **Local queue** and the desired sources. Use physical, absolute POSIX paths as seen by the worker. Under **Setup**, export `queue.json`. The [importer example](../../integrations/hooks/library.json) and [standalone example](../../integrations/hooks/standalone.json) show the schema. Never put provider credentials in this file.

Keep inbox, owner, inputs and objects separate. Make owner state mode 0700. Mount the inputs read-only for the worker. The submitter needs access to its selected input and inbox only. Configure `ODRM_QUEUE_CONFIG` in both environments. Run `odrm queue work --follow --interval 5` under the owner account. Use one worker per local state directory.

Watch playback requires browser-compatible media. For a separate compatible track, use [manual encoding](Encode-and-restore.md). For a mapped link, continue to [Jellyfin](Jellyfin.md) or [Plex and Silo](Companions.md).

---

[All guides](README.md)  ·  [Hook setup →](Hook-setup.md)
