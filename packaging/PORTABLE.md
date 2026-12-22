# VEIL · Portable desktop

**Video Encryption for Independent Libraries**  ·  6.2.0

This package runs a local comparison app, Admin, a Watch player and a signed store on the same computer. The local example uses the included encoders and your system runtime. The command-line encoder, job worker, import hooks and Jellyfin extension are separate tools.

Read the [launch and backup instructions](START.txt) before running a test. Keep the whole extracted folder together. Every build should come from a trusted source. VEIL was built by Nicholas Geil. Saint Nick LLC offers the original VEIL portions under the source-available [Personal Use License](LICENSE). See [commercial licensing](COMMERCIAL.md).

Windows users need the [Visual C++ v14 x64 Redistributable from Microsoft](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist). The launcher automatically checks the installed runtime. Linux needs a current glibc desktop with libstdc++ and libgcc, such as Debian 13 with libstdc++6 and libgcc-s1. The Apple Silicon build has no Developer ID signature or Apple notarization.

## Components and media rights

Use a short clip you have permission to process and share. The bundled Orbit demo needs no account. The desktop includes both FFmpeg commands and their matching source. Open **How it works → Software and source** for an offline download or find `codecs-source.zip` in `_internal/codec/` (Windows `app/codec/`). See the [component notices](NOTICES.md) for licenses and build instructions. The separately distributed Jellyfin plugin, CLI, worker and import hooks are not installed by this archive.

## Start with a short movie

1. Open the launcher for your system. The normal owner address is `http://127.0.0.1:8765/`. Keep its terminal open. In **Admin → Destinations → Local storage**, confirm **Verified** and choose **Open Watch** to check the recipient screen.
2. Back up a movie key in **Settings → Movie keys** before encrypting something you need to keep. Temporary keys work only for a comparison. No one can restore a lost key or passphrase.
3. Select a short H.264/AAC MP4 you have permission to use. Leave **Whole video**, **Original**, size reduction **Off**, audio **Encrypt** and subtitles **Encrypt** selected to preserve the original bytes.
4. Choose **Preview** for the estimated size. Then choose **Run local test** and wait for every block to authenticate. Choose **Show encrypted video** to inspect the carrier. This step needs no provider account. A local transcode cannot guarantee recovery from a provider.
5. **Encrypt to file** creates the direct archive. **Save encrypted movie** stores a previously recovered comparison result. Check that the matching key can reopen a saved archive in a clean browser before relying on any single copy.

A Watch link with a key included permits anyone holding the complete link to view and keep the movie. Send an independent viewing key by another channel when appropriate. A signed player URL alone shows the encrypted video. Audio left clear is audible to anyone able to retrieve that rendition.

## Moving from O-DRM

Quit the previous instance after finishing active work. Preserve the existing storage folder, signer and browser profile. A changed host or port can make saved browser keys appear missing. On Linux an old listener may take about a minute to release the port. Use the old owner address again after shutdown. Restore a backup instead of resetting the browser. Retain your previous installation until a known archive plays.

The new folder contains the legacy launcher name for existing local scripts. Shortcuts pointing to an older folder must still be updated. No existing email address, account, cloud token, library or private key is bundled. The Watch and storage addresses are loopback-only. Other devices require trusted HTTPS deployments.

## Reference

See [component notices](NOTICES.md), the [FFmpeg GPL text](licenses/ffmpeg-license.txt) and the accompanying license files. Full setup, integration and build guides live in the matching source tree under `docs/wiki/`. The project name does not change previously granted or third-party rights.
