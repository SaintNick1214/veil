# VEIL Watch for Jellyfin

A standalone Jellyfin external URL provider. It adds **Open in Watch** to a mapped local movie. It does not replace Jellyfin playback, decrypt media, retrieve keys, download movies or require the VEIL desktop app in the server process.

## License and boundaries

This directory, including its build and documentation files, is licensed under the GNU General Public License, version 3 only (`GPL-3.0-only`). See [LICENSE](LICENSE) in the source directory. The license allows commercial use and redistribution under its terms. The personal-use conditions on the separate VEIL application do not apply to this plugin. There is no warranty to the extent permitted by law. Jellyfin is an independent project.

The separate ZIP contains the plugin, the complete plugin source and its build instructions. Keep these together when distributing it. The server, server API assemblies, .NET SDK, Watch site, owner CLI and desktop application are not included. The plugin reads local map files and constructs a standard HTTPS link, with loopback HTTP allowed for testing. Its stable ID is `5934825c-d83b-446a-b5bd-cf1902a7dbe1`. The assembly remains `Jellyfin.Plugin.OdrmWatch`.

## Build

Run in this directory, or the ZIP’s `source/` directory. Use Python 3.10+ and the .NET 9 SDK. The reference build uses SDK 9.0.321. The default command restores the pinned Jellyfin API packages from NuGet. The second command builds offline with previously extracted 10.11.5 Linux x64 API assemblies. Each output directory must be new.

```sh
python3 build.py build/nuget
python3 build.py build/local --api /path/to/jellyfin-10.11.5
```

The offline build checks three hashes before compiling. The official [10.11.5 source](https://github.com/jellyfin/jellyfin/tree/v10.11.5) and the pinned server image in the Dockerfile identify the API. To extract those reference files without starting a server, use a disposable container created from the pinned image on a machine with Docker.

```sh
mkdir -p build/api
server=$(awk '/^FROM jellyfin\// {print $2}' Dockerfile)
id=$(docker create --platform linux/amd64 "$server")
for component in Common Controller Model ; do
  docker cp "$id:/jellyfin/MediaBrowser.$component.dll" build/api/
done
docker rm -v "$id"
python3 build.py build/offline --api build/api
```

An alternative Docker build exports the DLL, license and complete source. It requires Docker BuildKit. Distribute all exported files together.

```sh
docker build --output type=local,dest=build/container .
```

## Install and test

1. Stop a disposable Jellyfin server. Keep any prior version of this plugin outside the plugin search directory while testing. Copy the ZIP’s `OdrmWatch_0.1.1.0/` directory into the server’s plugins directory. For the Docker output place the DLL and license there. Do not install the source directory as a plugin.
2. Mount the item maps read-only, for example at `/maps`. Set `ODRM_MAP_DIR=/maps`, `ODRM_WATCH_ORIGIN=https://watch.example.org` and `ODRM_STORAGE_ORIGIN=https://media.example.org` using the actual trusted origins. Do not mount keys, signer state or provider credentials.
3. Have the library owner use `odrm library` or `veil-media library` to publish a short-lived map for an authorized synthetic movie. Use the exact POSIX path the server sees. Keep the viewer key separate. Restart Jellyfin and confirm **VEIL Watch** is active.
4. Open the mapped movie, follow **Open in Watch** and enter the key in the recipient player. An unmapped item should have no link. Remove the test map and reload to verify withdrawal.
5. Withdraw a mapping before replacing a movie. The server checks size and modification time, not the full media digest. A replacement with identical metadata can otherwise keep a stale link. Withdrawal stops advertising the URL. Previously issued access lasts until expiry or denial by the storage service.

To roll back, stop the server, remove this plugin folder, restore the old plugin if desired and restart. Preserve originals and keys. Never publish live map files or working grant URLs.
