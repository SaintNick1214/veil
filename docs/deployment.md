# Self-host the preview

The headless tools and Watch are development builds separate from the desktop downloads. They do not start a service on package installation, request a provider account, modify an existing installation or upload media automatically. The storage format and sharing options are in [the byte-storage guide](byte-watch.md).

## Compose on one computer

Use Docker with Compose v2. Run from this checkout, in a shell with Docker access. Choose a fresh path and a browser-compatible MP4. Keep the directory private and back up the **owner** directory separately from ciphertext. Replace the path on the copy command.

```sh
umask 077
export ODRM_HOME="$HOME/odrm-preview"
export ODRM_UID="$(id -u)" ODRM_GID="$(id -g)"
mkdir "$ODRM_HOME"
mkdir "$ODRM_HOME/input" "$ODRM_HOME/owner" "$ODRM_HOME/objects" "$ODRM_HOME/signing"
cp /path/to/video.mp4 "$ODRM_HOME/input/input.mp4"
docker compose --profile tools build
docker compose run --rm signer
docker compose run --rm encoder encode /input/input.mp4 --store /objects --key-out /owner/movie.odrk
docker compose run --rm encoder share --key /owner/movie.odrk --signing-key /signing/read.key \
    --watch http://127.0.0.1:8910 --storage http://127.0.0.1:8911 --out /owner/watch.link
docker compose up -d watch store
```

Visit **http://127.0.0.1:8910/**, paste the contents of `owner/watch.link`, then choose `owner/movie.odrk`. The link expires after one hour. Use a new filename to renew it. Adding `--include-key` gives anyone who gets the complete link the ability to play and keep the media. Revoking a grant or stopping the service cannot erase copies. To verify the whole original, substitute the ID printed by encode.

```sh
docker compose run --rm encoder restore /objects/OBJECT_ID.odrb --key /owner/movie.odrk --out /owner/check.mp4
cmp "$ODRM_HOME/input/input.mp4" "$ODRM_HOME/owner/check.mp4"
docker compose --profile tools down
```

- Watch runs unprivileged with a read-only filesystem and **no mounts**. Its content policy allows the configured byte store and the pre-existing Stream hosts. The nginx configuration suppresses access logging. Worker state and keys live in the browser.
- The signed origin has read-only access to encrypted objects and the HTTP signing secret. The signer only mounts its own directory. The offline encoder has no network, mounts input and signing material read-only and writes objects and private outputs separately. The image build uses an explicit source allowlist. Never put private media, configuration or keys in source directories.
- Keep loopback for development. For another device use dedicated HTTPS origins behind a hardened reverse proxy with logging of request URLs and query strings disabled. Set `WATCH_ORIGIN` and `STORE_ORIGIN` to those exact origins, rebuild Watch, recreate the store and use matching origins when sharing. Port overrides use `WATCH_PORT` and `STORE_PORT`. The supplied ports stay bound to loopback. Pass through single HTTP byte ranges, 206/416 statuses, CORS and OPTIONS unchanged. Do not cache, recompress or transform the ciphertext. The bundled HTTP origin is a reference implementation.
- Build just one target with `docker build --target encoder -t odrm-local .` or `docker build --target watch --build-arg STORAGE_ORIGIN=https://storage.example.org -t odrm-watch .`. Run the static image on port 8080. The larger optional `providers` image starts `python -m destinations` with FFmpeg and Grid. To use its S3 path, override the entry point with `--entrypoint python` and supply `-B -m odrm s3 ...`. Bind owner configuration privately at runtime. See [provider limits](providers.md).

## Debian and Fedora

Build from this checkout with BuildKit. Select `deb`, `rpm` or `packages` for both. The default Watch build uses same-origin storage. For separate hosts add `--build-arg STORAGE_ORIGIN=https://storage.example.org` before the final dot.

```sh
docker build --target packages --output type=local,dest=build/packages .
```

Each target runs clean install and removal tests in fresh images before exporting the local packages. On a compatible host choose either package or install both. Use only artifacts from a trusted build. These previews are unsigned and there is no public apt or dnf repository.

| System | Install from build/packages | Remove |
| --- | --- | --- |
| Debian 13 | `sudo apt install ./odrm-local_*.deb ./odrm-watch_*.deb` | `sudo apt remove odrm-local odrm-watch` |
| Fedora 43 | `sudo dnf install ./odrm-local-*.rpm ./odrm-watch-*.rpm` | `sudo dnf remove odrm-local odrm-watch` |

Run `odrm --help`. Follow [the first run](byte-watch.md#first-run) starting at the demo directories and use `--viewer /usr/share/odrm-watch`. The CLI needs system Python 3.10+ and python3-cryptography 42+. Static Watch has no runtime Python dependency. Use the provider image or Python extras for the optional SDKs. Keep owner files outside package directories.

## Homebrew on macOS

Create a machine-local tap from this checkout. It includes separate Watch and owner formulas. Use an installed Homebrew Python 3.12 and Node with npm. The build fetches pinned wheels for this interpreter and CPU. Keep Python installed at the same opt path, and regenerate after changing architectures. Local file URLs and SHA-256 values in the formulas point to the generated archives. Keep the directory at that path and do not publish this local tap.

```sh
npm ci --ignore-scripts --no-audit --no-fund
python3.12 deploy/homebrew.py build/brew --python "$(brew --prefix python@3.12)/bin/python3.12"
git -C build/brew/tap init
git -C build/brew/tap add Formula
git -C build/brew/tap commit -m "Stage local VEIL preview"
brew tap odrm/preview "file://$PWD/build/brew/tap"
brew install odrm/preview/odrm-watch odrm/preview/odrm-local
brew test odrm/preview/odrm-watch
brew test odrm/preview/odrm-local
```

Use `--viewer "$(brew --prefix)/share/odrm-watch"`, or use a separate static server with the same directory. To add a trusted storage origin to the built player, append `--storage-origin https://storage.example.org` to the generator command. Remove with `brew uninstall odrm/preview/odrm-local odrm/preview/odrm-watch` and `brew untap odrm/preview`.

## Verification

| Entry point | Evidence and boundaries |
| --- | --- |
| `python tests/compose_local.py` | Disposable Compose project, 5 s synthetic video, captions, signed origin, key import through the actual Watch page in Chromium, negative path checks for secrets and a byte-exact independent restore. |
| `sh tests/provider_image.sh` | Optional image, offline Grid creation, 30/30 rows recovered and 57,816 original bytes compared, S3 command help. |
| Docker targets `deb`, `rpm` | Debian 13 apt and Fedora 43 dnf on arm64. Installed the static package first, installed the CLI, encrypted and restored 333,057 bytes, made a private grant, removed each package independently, verified no owned key was removed. |
| `python tests/homebrew_local.py` | Apple Silicon macOS, separate temporary Homebrew prefix and Cellar. Loaded local tap, installed both formulas, ran both brew tests, verified CLI and static assets, removed both packages, checked owner retention and untapped. |

Use a development environment with FFmpeg, Playwright and httpx from [the combined checks](compatibility.md#reproduce-the-combined-checks), npm and Docker. Set `CHROME_BIN` to the browser executable if Playwright has no browser installed. No Intel Mac, RHEL, legacy yum, remote TLS proxy, signing service or public package repository was tested.

### Inspect the unmodified player on iOS

For a single-use loopback redirect to a two-minute synthetic included-key grant, set the following on a Mac with a **disposable**, booted iPhone simulator. Use a new screenshot filename, inspect it and shut down the test simulator after the run. The launcher never places the grant or key on the command line. The Compose test uses a 24-second fixture when capture is enabled. It also checks a separate-key recipient in Chromium. Screenshot creation alone does not verify playback. See [the inspected result](compatibility.md#evidence-from-the-final-compose-deployment) and the [instrumented simulator measurements](safari-ranges.md).

```sh
ODRM_SIMCTL="$(xcrun -f simctl)" ODRM_SIMULATOR="$DEVICE_ID" \
  ODRM_QA_SCREENSHOT="$PWD/safari-check.png" python tests/compose_local.py
```
