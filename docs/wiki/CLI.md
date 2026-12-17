[VEIL](README.md)  /  **Start here**  /  6.1.0

## Install the command-line tools

The [encoder wheel](https://github.com/SaintNick1214/veil/releases/download/v6.1.0/odrm_local-6.1.0-py3-none-any.whl) installs the CLI including the queue worker and the library mapping commands. Use the [first-video guide](../QUICKSTART.md) for setup in a virtual environment. The [prebuilt player](https://github.com/SaintNick1214/veil/releases/download/v6.1.0/VEIL-Watch-6.1.0.zip) needs no Node installation. Use the full source download for hook scripts, a custom player or optional adapters.

The desktop archive starts Watch and storage. To create `.odrb` objects, manage a queue or generate library links, install the owner CLI from the same source tree. The examples use a POSIX shell on macOS or Linux. For a container-only workflow, see [Docker Compose](Docker.md).

### Install from source

From the source root, use Python 3.12 with venv and pip, and Node with npm for the static player. The base CLI supports Python 3.10 and later. Run these commands in one terminal. A fresh destination prevents accidental overwrites.

```sh
umask 077
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install .
veil-media --version
odrm --help
odrm queue --help
```

`veil-media` and `odrm` use the same entry point. The help output should include `encode`, `restore`, `share`, `serve` and `queue`. In a new shell, return to the checkout and reactivate `.venv`. For unattended use, supply the absolute path to the installed executable.

### Choose what to add

| Need | From the checkout with the environment active |
| --- | --- |
| Encode files, sign links or run a local worker | The base installation above is sufficient. Start at [Encode and restore](Encode-and-restore.md). |
| Static Watch | Run the two commands below. The desktop already includes a player. |
| An S3-compatible bucket | Install `python -m pip install '.[s3]'`. Continue to [S3 and RustFS](S3.md). For [Cloudflare R2](R2.md), follow the dedicated privacy checks in that guide. |
| Stream, Mux or PeerTube with Grid | Use [Grid provider CLI](Provider-CLI.md). This needs additional Python dependencies, FFmpeg and a C++17 compiler. |
| Submission-only clients | Follow [Hook setup](Hook-setup.md). Those clients need no owner keys. |
| Local packages | See [Homebrew, apt and dnf](Packages.md) for Homebrew, Debian and Fedora. |

```sh
npm ci --ignore-scripts --no-audit --no-fund
python viewer/build.py build/watch
```

Serve only the generated directory. Private files belong outside it. Use [a local server](Local-storage.md) or [a dedicated HTTPS deployment](HTTPS.md).

### Desktop from source

Use the [desktop build guide](../../packaging/BUILD.md#desktop-from-a-source-checkout) to prepare `codec/` at the checkout root. A matching portable release already has this folder under `_internal/` or Windows `app/`. Install FFmpeg with libx264 and the setts bitstream filter, ffprobe and a C++17 compiler. On a Mac the Apple Command Line Tools provide the compiler. From the checkout, with the venv active, run the following. Close other instances using the owner port first.

```sh
python -m pip install -r requirements.txt
npm ci --ignore-scripts --no-audit --no-fund
python grid/build.py
python portable.py
```

On macOS you can subsequently open **Start VEIL.command**. Use the printed owner address. `python server.py` runs the separate comparison server and does not start the desktop playback pair. For a failed launch, verify `python --version`, `command -v odrm`, `ffmpeg -version` and the presence of `node_modules`. See [build instructions](../../packaging/BUILD.md).

---

[← Quality and size](Quality-and-size.md)  ·  [All guides](README.md)  ·  [Encode and restore →](Encode-and-restore.md)
