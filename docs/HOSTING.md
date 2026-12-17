# Host Watch

[Home](../README.md) · [First video](QUICKSTART.md) · [Object storage](OBJECTS.md)

A loopback link works on the same device as the server. A different device needs an HTTPS address reachable by that device. Use a private network or authenticated gateway if appropriate. A public web page is unnecessary for a local trial.

## Same-origin private gateway

1. Extract the Watch ZIP into an empty directory named `watch`. Keep the signer, keys, configuration, link files and objects elsewhere.
2. Terminate TLS on a dedicated host such as `https://watch.example.org`. Proxy that origin's root and all paths to a loopback server on the same machine. Preserve the Range and Origin headers and upstream response codes. Disable request path, query and body logging, CDN transforms and compression of encrypted objects. Add connection limits and access controls as appropriate.
3. Run the following commands from the private workspace, substituting your exact HTTPS origin. Start with a successful [local encode](QUICKSTART.md).

```sh
veil-media share --watch https://watch.example.org --key private/movie.odrk --signing-key private/signing.key --out private/remote.link
veil-media serve --store objects --viewer watch --signing-key private/signing.key --watch https://watch.example.org
```

4. Open the saved link in a clean browser on another device. Supply the key there, start playback and seek toward the end. Check that the unsigned object path is refused. Keep any working grant out of diagnostics.
5. Stop the local service or withdraw the object to stop further reads. A read grant can expire during a long movie. Issue another link if needed.

The reference HTTP server is read-only. Keep it behind a TLS gateway. Do not expose a development server or an owner directory to the internet.

## Separate player and storage

Start from the VEIL 6.2.0 source root. Supply each trusted object origin separately. Never supply a full signed URL to the build.

```sh
npm ci --ignore-scripts --no-audit --no-fund
python3 viewer/build.py build/watch --storage-origin https://media.example.org
veil-media share --watch https://watch.example.org --storage https://media.example.org --signing-key private/signing.key --key private/movie.odrk --out private/separate.link
veil-media serve --store objects --watch https://watch.example.org --signing-key private/signing.key
```

Publish only `build/watch/` at the root of `https://watch.example.org`. Proxy the media origin to the loopback server. When using [private object storage](OBJECTS.md) instead, use the provider's S3 command to generate the link.

- Serve JS and MJS with a JavaScript MIME type. Serve `/playback-worker.js` from the player origin without redirects or long-lived caching. Keep the inline content security policy, add `Content-Security-Policy: frame-ancestors 'none'` as a response header and use `Referrer-Policy: no-referrer`.
- Allow the exact player origin, GET and HEAD, and the Range request header. Expose Content-Range, Accept-Ranges and Content-Length. Return 206 with an exact Content-Range and Content-Length. Disable content transformations. A 200 response to a partial request is rejected.
- Verify playback from a clean browser after deployment. Range streaming needs a service worker. Without one, Watch can authenticate a small playback track in memory up to 32 MiB. That fallback limit has no effect on CLI archive or restore sizes.
- The default package supports same-origin ODRB storage. For older carrier links, the player permits specific Cloudflare delivery hosts over HTTPS. The optional `--mux` build enables the separate signed highest-MP4 adapter for compatible legacy links. The encoder writes ODRB files for byte-preserving storage.

Every script and font is served by the Watch host. Review the build and secure its deployment. A malicious player host could change the JavaScript to steal a viewing key.
