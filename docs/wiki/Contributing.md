[VEIL](README.md)  /  **Reference**  /  6.1.0

## Build a repeatable test environment

Record the exact version and source revision when reproducing an issue. Use disposable directories and generated media. Never use existing account bindings for a local test. Avoid copying private inputs, keys, signed links or provider responses into a checkout or test report.

### Developer setup

Prepare [the owner browser command](../../packaging/BUILD.md#desktop-from-a-source-checkout) for owner and portable tests. The standalone CLI and Watch builds remain independent.

Follow [the checkout and venv steps](CLI.md#install-from-source). The commands below use a POSIX shell, Python 3.12, npm, a C++17 compiler, FFmpeg with libx264 and ffprobe. Install Chrome or Chromium with H.264 support and set `CHROME_BIN` to the executable. The example path is for macOS. On Linux use the installed executable path.

```sh
export CHROME_BIN="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
export CHROMIUM="$CHROME_BIN"
python -m pip install '.[s3]' -r requirements.txt -r deploy/core.txt \
  -r deploy/providers.txt -r destinations/requirements.txt playwright
npm ci --ignore-scripts --no-audit --no-fund
python grid/build.py
python viewer/build.py build/watch-dev
```

### Local checks

These checks require no live service credentials. Use an unprivileged local user. Ensure the test host can bind loopback ports and has space for temporary videos.

```sh
python tests/identity.py
python tests/desktop_local.py
python tests/byte_checks.py
python tests/object_checks.py
python tests/provider_checks.py
python tests/queue_local.py
python tests/desktop_browser.py
python tests/byte_browser.py --chrome "$CHROME_BIN" \
  --cases included,recipient,late-loss,tampered,expired,missing,ignored-range,no-cors \
  --report build/check-browser.json
```

The desktop browser test follows the owner launcher through **Admin → Open Watch** in a clean browser. It checks signed media, key selection, restart and service shutdown. The last command checks successful and rejected reads in the static player. A command exits unsuccessfully if an assertion fails. Keep local test reports private until reviewed.

### Test a version transition

Prepare both source trees independently with `npm ci --ignore-scripts --no-audit --no-fund` and `python grid/build.py`. Use a trusted older release only. Install the test dependencies from the setup above. On a non-root POSIX account with Chromium and FFmpeg, run the following in the newer tree.

```sh
python tests/upgrade.py --previous /path/to/trusted-previous-source
```

The test starts temporary listeners on loopback. It uses isolated profiles, generated media and disposable keys. It checks saved and imported keys, both archive types, profile encryption, signed object links, captions, seeking, queue continuity and the reverse transition. On Linux a legacy listener can take about a minute to release its port.

### Choose checks for a change

| Area | Additional check |
| --- | --- |
| Desktop and release archive | [Build guide](../../packaging/BUILD.md) and `python tests/portable_smoke.py /path/to/extracted-app --require-playback --slow-discard` on the matching OS |
| Admin, credential handling and defaults | [Owner tests](../admin.md#run-the-checks), including `python tests/owner_routing.py` |
| Static player and mobile | [Range tests](../safari-ranges.md) and [simulator checks](../mobile-checks.md) |
| Storage | `python tests/rustfs_local.py` in a disposable Docker environment, then [a whole-file check](Encode-and-restore.md) |
| Docker and native packages | `python tests/compose_local.py` and [package verification](../deployment.md#verification) |
| Queue and native dispatch | `python tests/queue_container.py` and the [isolated service fixtures](../hook-clients.md#reproduce-native-checks) |
| Jellyfin | [Plugin checks](../library.md#verification) · [Two-version Web checks](../library.md#earlier-linux-x86-64-tests-and-two-server-releases) |
| Plex and Silo | [Direct HTML check](Companions.md#check-direct-file-opening-without-a-server-installation) · [Independent companion checks](../library.md#plex-and-silo-companion-qualification) |
| Video adapter | [Offline Grid recovery](Provider-CLI.md#offline-first) and [provider tests](../../tests/provider_checks.py) |

Several optional Docker harnesses use the local Unix socket at `/var/run/docker.sock`. Verify that it belongs to a disposable test engine before running them. Some integration tests build or pull images. Live provider scripts can create assets or incur charges. Use them only for a separately authorized, scoped test.

### Extend a destination

For byte-preserving storage, require private access, immutable writes, exact full-object integrity, expiry, signed partial reads and correct CORS. For a video service, implement the [adapter contract](../providers.md#adapter-contract-and-official-references) with `Destination.publish` and `Destination.fetch`. Persist a receipt without credentials. Check privacy and allowed hosts again during recovery.

Document the official retrieval path and permitted use. Test an incomplete upload, unavailable rendition, changed key, damaged segment, anonymous request and expired grant. Compare the entire authenticated original before claiming support. Report provider, rendition, carrier duration, actual delivered bytes and independent digest results with synthetic examples. Separate simulated and live results.

### Check the guide set

Use Python 3.10 or newer. Edit the Markdown and synthetic screenshots in `docs/wiki/`. Use relative page links and keep example domains reserved. From the checkout, export to a **new** directory to check the page graph and prepare the native GitHub Wiki layout.

```sh
python tests/wiki_export.py
python deploy/wiki.py build/wiki-export
```

The export maps the index to `Home.md`, retains the sidebar and footer, rewrites links for GitHub Wiki and copies the referenced PNGs. It runs locally and makes no remote changes. Review the generated files and compare them with the current Wiki checkout before publishing. Preserve unrelated pages and existing history.

### Share a useful change

Include reproduction steps, changed behavior, test versions, verification and limitations. Keep example origins reserved, redact sensitive values and review screenshots at full size. Link related guides from the [Wiki home](README.md), preserve older reader behavior and update [Compatibility](Compatibility.md) as evidence changes.

---

[← Files and formats](Formats.md)  ·  [All guides](README.md)
