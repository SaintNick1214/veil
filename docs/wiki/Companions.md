[VEIL](README.md)  /  **Library**  /  6.1.0

## Open Watch alongside Plex or Silo

The companion is a private HTML file with one **Open in Watch** link. It works independently of a media server. No server credentials, agents or playback plugins are installed. The original library and its permissions remain unchanged.

| Server | How to use the companion |
| --- | --- |
| Plex | [Plex ended plugin playback support](https://support.plex.tv/articles/201053748-overview/). Offer the private HTML file separately and open it in a browser. Plex’s Play button retains its existing behavior. |
| Silo Server | [Silo Server](https://github.com/Silo-Server/silo-server) describes a Jellyfin-compatible API. Native .NET plugin compatibility is unverified. Use the standalone HTML handoff. |
| Another library | Keep the handoff outside the served library and distribute it through a trusted channel. Only Watch and signed object access are required. |

### Choose the right starting point

**Plex Media Server** · Use the [ordinary Plex setup](https://support.plex.tv/articles/200264746-quick-start-step-by-step-guides/) for your own library. On the owner machine, pick one authorized local file and keep the Plex library mount read-only for this workflow. Do not put the companion HTML, object directory, signing secret or viewing key in a library folder. No VEIL plugin, Plex claim or Plex token is required to generate the companion.

**Silo Server** · In a new test instance, complete local onboarding. Add a **Movies** library pointing at the test media directory visible to Silo, scan it and check the expected title. Keep database and transcode storage separate. For a container, mount only the synthetic test media as read-only. The owner process must be able to read the original file, even if its absolute path differs from Silo's path. No Silo access token is needed by the owner CLI.

In both cases the original remains playable according to the media server's own permissions. The browser page provides an independent encrypted route. It cannot restrict existing access to the original.

### Create a private handoff

Complete [Encode and restore](Encode-and-restore.md) and the [Self-host Watch](HTTPS.md) signer setup. In **Admin → Integrations → Companion page** confirm the player and storage origins. This tests the signed-store configuration. The separate owner CLI generates the HTML file. Replace the two reserved origins below.

```sh
mkdir "$demo/links"
odrm library static/orbit.mp4 --store "$demo/objects" \
  --key "$demo/private/movie.odrk" --signing-key "$demo/private/https-signing" \
  --watch https://watch.example.org --storage https://media.example.org \
  --companion "$demo/links/orbit.html" --ttl 3600
```

Use dedicated, private output folders outside the input and object directories. The HTML file contains an expiring grant. It contains no movie key, script, API token, title or original path.

### Check as a recipient

Open the HTML file in a browser and select **Open in Watch**. Confirm the trusted HTTPS domain, choose the matching `.odrk` delivered separately, play and seek. Test a different key with a disposable sample. The wrong key must fail.

If the handoff has expired, reissue to a **new** filename. An original mismatch requires the right source and key, or an encode of the replacement. If the player opens but cannot fetch data, compare the two origins with the Watch allowlist and CORS settings. See [Troubleshooting](Troubleshooting.md).

### Check direct file opening without a server installation

The desktop browser must allow a local HTML file to open your trusted Watch origin. In this checkout with the [developer setup](Contributing.md), run this optional check as an unprivileged user. It needs a Chrome or Chromium build with H.264/AAC support. Set `CHROME_BIN` to its executable. No Plex, Silo or Docker installation is required.

```sh
python tests/companion_file.py
```

If browser policy blocks local HTML, run `python tests/companion_file.py --loopback`. This tests the same generated page on a temporary private loopback server. It cannot verify direct file opening or a deployed HTTPS server. Keep browser policy intact.

The test builds its own player, serves a generated 12-second movie over loopback and opens the actual HTML file in two clean browser contexts. It checks a wrong key before trying the right one. One context uses a file and the other uses text. It also compares full restores of the original and captions. These local checks passed in Chrome 152 on Apple Silicon. A managed browser may prohibit local HTML. Keep that policy intact and use approved private hosting for the companion.

### What passed in the running applications

| Service | Independent server check | Playback check |
| --- | --- | --- |
| Plex Media Server 1.43.6.11212 | Launched unclaimed, verified the local identity endpoint, received the bundled Web HTML and checked read access as the service UID. No signed-in library scan was tested. | The browser companion rejected a wrong key, opened with a separate key, displayed the caption, decoded audio and sought to four seconds. |
| Silo Server build 3532 | Initialized one offline instance through its native API, created a Movies library, requested a scan and found the expected movie in that library. | The same separate-key checks passed. |

Both tests used a generated six-second MP4 and restored the original exactly. The read-only input directory contained only the original afterward. The Linux test supplied the generated HTML through one in-memory browser route. Keep viewing keys separate from that page, wherever it is served.

[Reproduce both tests](../library.md#plex-and-silo-companion-qualification) · [Plex container](https://github.com/plexinc/pms-docker) · [Silo API guide](https://github.com/Silo-Server/silo-server/blob/5de016e815a186e8b0f0f626de83b60d53e1805a/docs/api-docs.md)

---

[← Jellyfin](Jellyfin.md)  ·  [All guides](README.md)
