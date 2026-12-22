[VEIL](README.md)  /  **Deploy**  /  6.2.0

## Install the owner CLI and static player separately

For Chrome or Firefox, use the [browser extension download and installation guide](Browser-extension.md#download-and-install). The packages below serve the owner CLI and standalone Watch.

These are **local preview packages** built from this checkout. The packages are separate from the [desktop downloads](Desktop.md). Choose `odrm-local` for the owner CLI, `odrm-watch` for the static player, or both. You start the services explicitly. Keep objects, keys and worker state outside package directories.

Use the [source checkout](CLI.md#install-from-source) and run from its root. These builds do not require an activated Python environment. Use a clean shell for package checks so `command -v odrm` points to the installation you want to test.

### Homebrew on Apple Silicon

Install Homebrew, its `python@3.12`, Git and Node with npm. This creates a **machine-local tap**. The generated formulas refer to local files by path and SHA-256. Keep this directory in place, use the same Python and CPU architecture, and keep this tap private. For a separate storage host, add `--storage-origin https://media.example.org` to the generator command with your real origin.

```sh
npm ci --ignore-scripts --no-audit --no-fund
python3.12 deploy/homebrew.py build/brew --python "$(brew --prefix python@3.12)/bin/python3.12"
git -C build/brew/tap init
git -C build/brew/tap add Formula
git -C build/brew/tap commit -m "Build the local VEIL tap"
brew tap odrm/preview "file://$PWD/build/brew/tap"
brew install odrm/preview/odrm-watch odrm/preview/odrm-local
brew test odrm/preview/odrm-watch
brew test odrm/preview/odrm-local
```

Check `odrm --help`. Follow [Encode and restore](Encode-and-restore.md) and [the standalone demo](Local-storage.md#standalone-demo), replacing `--viewer build/watch` with `--viewer "$(brew --prefix)/share/odrm-watch"`. Verify the original and a seek.

To remove these two local packages after stopping the test services, use the following.

```sh
brew uninstall odrm/preview/odrm-local odrm/preview/odrm-watch
brew untap odrm/preview
```

### Debian 13 and Fedora 43

Build with Docker BuildKit for the target architecture. The combined target tests installation and removal in clean images. Use `deb` or `rpm` in place of `packages` for a single family. For an independent storage host, add `--build-arg STORAGE_ORIGIN=https://media.example.org` before the final dot with your real origin.

```sh
docker build --target packages --output type=local,dest=build/packages .
```

Inspect the outputs before installing. These are unsigned local previews. There is no hosted apt or dnf repository. Run the appropriate command **from the output directory containing the files** on a trusted test machine. Use a directory with only one build of each package.

| System | Install | Remove after testing |
| --- | --- | --- |
| Debian 13 | `sudo apt install ./odrm-local_*.deb ./odrm-watch_*.deb` | `sudo apt remove odrm-local odrm-watch` |
| Fedora 43 | `sudo dnf install ./odrm-local-*.rpm ./odrm-watch-*.rpm` | `sudo dnf remove odrm-local odrm-watch` |

The owner CLI needs system Python 3.10+ and `python3-cryptography` 42+. Static Watch has no Python runtime dependency. Check `odrm --help` and `test -f /usr/share/odrm-watch/index.html`. Return to the checkout for the demo, using `--viewer /usr/share/odrm-watch`.

### If installation fails

- **Homebrew cannot open a file** · Restore the generated archives to the exact path in the tap, or rebuild a fresh tap on this machine. Check Python’s opt path.
- **Missing or incompatible system package** · Check architecture and distribution. Use [Docker Compose](Docker.md) or a [local Python environment](CLI.md) if the OS lacks the dependency.
- **An optional provider SDK is missing** · Use the CLI extras or the provider image. The basic CLI and static package cover local playback.

After removal confirm your private data is still present. [Build and uninstall checks](../deployment.md#verification) · [Compatibility](Compatibility.md)

---

[← Docker Compose](Docker.md)  ·  [All guides](README.md)  ·  [Jobs and recovery →](Jobs.md)
