[VEIL](README.md)  /  **Destinations**  /  6.1.0

## Test a private PeerTube instance

**Experimental · Owner recovery only.** A PeerTube instance can rewrite the video even at its original resolution. Keep the source, proof and receipt. The released Watch player cannot use a PeerTube Web Video file grant as a Stream link.

### Configure the instance

1. Use a disposable channel on an instance you control or have permission to test. Confirm private uploads, resumable API access, file tokens and same-origin Web Video MP4 delivery. Check storage, transcode and traffic quotas.
2. Use an account with permission to upload and read private videos on that channel. Record its numeric channel ID and endpoint origin. Obtain an access token through the instance’s authorized flow. Server administrator access is unnecessary for the adapter.
3. In **Admin → Destinations → PeerTube**, enter the origin, numeric channel and token. Choose **Test settings**. It checks the authenticated account’s channel IDs through `/api/v1/users/me`. Export an encrypted profile if using the interactive CLI.
4. Run the local [Grid check](Provider-CLI.md). A safe provider-independent check is `python tests/provider_checks.py` in the [development environment](Contributing.md). A separate [Docker harness](../../tests/peertube_local.py) can run against disposable PeerTube infrastructure.

### Recover a private upload

If authorized to store a new sample, follow the provider page’s **publish once** and **recover** steps with this profile. The adapter requests private visibility, checks it again, selects a Web Video MP4 and obtains an expiring file token. Compare recovered bytes with the input using `cmp`. A verified original can be re-encrypted with [Encode and restore](Encode-and-restore.md) for independent Watch playback.

For controlled rendition tests a private JSON settings file can specify `provider` as `peertube`, `endpoint`, numeric `channel`, `token` and optional numeric `height`. Use a different output filename for each recovery attempt. The default selects the highest available candidate.

### Interpret a failure

| Observation | Action |
| --- | --- |
| Channel rejected | Check the numeric ID belongs to the token’s account. |
| No Web Video MP4 or the file is on another origin | Check instance delivery settings. Use a supported private same-origin file, leaving redirects and public access disabled. |
| A high-resolution upload verifies but a lower rendition fails | Keep the verified original. The transcoder may have destroyed the data cells. |
| Expired file token | Use the existing receipt and authorized owner profile to recover again. |

In the [PeerTube 9.0.1 test](../providers.md#peertube-qualification), the retained 1080p H.264 bitstream preserved all 109 records. The larger 720p re-encode preserved none. Two encryptions showed the same result. File size alone is a poor predictor of success.

[PeerTube video API](https://docs.joinpeertube.org/api-rest-reference/api/video.html) · [Private video files](https://docs.joinpeertube.org/api-rest-reference/api/static-video-files.html)

---

[← Mux](Mux.md)  ·  [All guides](README.md)  ·  [Grid provider CLI →](Provider-CLI.md)
