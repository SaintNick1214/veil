# Build and test VEIL 6.2.0

[Home](../README.md) · [File format](FORMAT.md) · [Licensing](../LICENSE)

This guide covers the independent CLI and Watch builds. Use [the desktop build guide](../packaging/BUILD.md) for portable archives and [the plugin build guide](../integrations/jellyfin/README.md) for Jellyfin. The same source tree produces all of them.

**Browser extension 0.5.6** · [Download and install](wiki/Browser-extension.md#download-and-install) the separate Chrome ZIP or Firefox XPI. To reproduce the packages, use the [extension source tag](https://github.com/SaintNick1214/veil/archive/refs/tags/browser-extension-v0.5.6.zip) and [tagged build instructions](https://github.com/SaintNick1214/veil/blob/browser-extension-v0.5.6/integrations/browser-extension/README.md#build-from-this-checkout). The [current checkout](../integrations/browser-extension/README.md#build-from-this-checkout) builds the toolbar preview.

For the CLI and Watch, use the source archive or the public v6.2.0 tag. The desktop application and plugin are independent of the standalone encoder and static player. The following commands use a POSIX shell. Start in the source root. Use Python 3.10 or newer, Node 20.19 or newer and npm.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install build '.[s3]'
python -m build --wheel
npm ci --ignore-scripts --no-audit --no-fund
python viewer/build.py build/watch
python tests/byte_checks.py -v
python tests/object_checks.py -v
```

The wheel retains the package name `odrm-local` and installs the `veil-media` and `odrm` entry points. The static site build uses only the pinned JavaScript and font files in the allowlist. To publish it, keep every file under `build/watch/` together, including all notices. See [hosting](HOSTING.md) before changing the allowed origins.

## Optional browser checks

Only the automated fixture generator needs an external FFmpeg command with testsrc2, sine, libx264 and AAC. The encoder and player run without FFmpeg. Use an isolated account without live provider settings. Point `--chrome` to a local Chromium-compatible test browser with MP4 support.

```sh
python -m pip install playwright
python tests/byte_browser.py --chrome /usr/bin/chromium --pressure --cases included,recipient,expired,tampered,missing,ignored-range,no-cors,late-loss
python tests/byte_browser.py --chrome /usr/bin/chromium --no-worker --cases included,recipient
```

The browser tests create private synthetic objects and temporary services on two loopback origins. They check the correct and wrong keys, seeking, captions and failure behavior. The second command exercises the bounded memory fallback. Test data, instrumentation, owner credentials and private paths are excluded from the player build. A browser playback check does not replace a complete verified restore.

## Export the GitHub Wiki

Edit the Markdown under [docs/wiki](wiki/README.md). Run the exporter from the source root with a new destination directory. A plain export links to `main`. For a released version, use the matching tag to keep technical references stable.

```sh
python tests/wiki_export.py
python deploy/wiki.py --release v6.2.0 build/wiki-6.2.0
```

The exporter checks local paths and writes files only. Verify that the tag exists and that its linked sections match the guides. Compare the output with the [published Wiki](https://github.com/SaintNick1214/veil/wiki) before updating it. Preserve any independent edits.
