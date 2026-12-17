[VEIL](README.md)  /  **Playback**  /  6.1.0

## Reach Watch from a second device

A local address such as `127.0.0.1` always points back to the device opening it. Changing a link’s hostname after signing can invalidate it. Deploy a trusted static player and a separate read-only media origin. Leave Admin, keys, worker state and the owner application off the network.

```mermaid
flowchart LR
  A["Owner CLI"] -->|"Encrypted object"| B["Read-only store"]
  A -->|"Private link and separate key"| D["Recipient browser"]
  C["Static Watch site"] -->|"Player files"| D
  D -->|"Signed request for a range"| B
  B -->|"206 with encrypted bytes"| D
```

The example uses reserved names `watch.example.org` and `media.example.org`. Replace both with HTTPS origins you operate. Both must resolve, have trusted certificates and be reachable from the recipient device. The examples assume the store and reverse proxy share one host.

### Build and serve

1. Complete the [Command line](CLI.md) setup including npm. Use the sample from [Encode and restore](Encode-and-restore.md) in the same terminal. Keep its `demo` variable. Create the signer once for this new deployment.
2. Build Watch with **only** the media origin it should trust. Serve the contents of `build/watch-https/` at the web root of the dedicated Watch origin.
3. Run the signed store on loopback behind the media origin. Keep inputs and signing keys outside both public directories.

```sh
python viewer/build.py build/watch-https --storage-origin https://media.example.org
odrm init-signer --out "$demo/private/https-signing"
odrm share --key "$demo/private/movie.odrk" --signing-key "$demo/private/https-signing" \
  --watch https://watch.example.org --storage https://media.example.org \
  --out "$demo/private/https.link"
odrm serve --store "$demo/objects" --signing-key "$demo/private/https-signing" \
  --port 18787 --watch https://watch.example.org
```

Stop any earlier demo on port 18787 first or choose another free backend port. The public HTTPS origins stay the same. To move the service, transfer only the required ciphertext and the signer to the signed store. The movie key stays with the owner and authorized recipients.

### Configure the two hosts

| Watch | Signed store |
| --- | --- |
| Publish only the generated static files. Serve JS and MJS as `text/javascript` and make `/playback-worker.js` available at the origin root. | Proxy the media origin to `127.0.0.1:18787`. Forward the signed query unchanged. Allow only the intended Watch origin for browser reads. |
| Preserve the built content policy. Set `Content-Security-Policy: frame-ancestors 'none'` and `Referrer-Policy: no-referrer`. Avoid injected scripts, analytics and HTML fallbacks. | Preserve GET, HEAD, OPTIONS, Range, 206, 416, Content-Length and Content-Range. Expose Content-Range through CORS. Disable redirects, transformations and shared caching. |
| Keep source, keys and the owner API outside the web root. | Suppress sensitive URL and query logging at every proxy. Apply connection limits and measure capacity before serving multiple clients. |

The [nginx player configuration](../../deploy/nginx.conf) and [two-origin TLS test](../../tests/tls_watch.py) illustrate these boundaries. The test uses ephemeral local certificates. Use valid trusted certificates for recipients.

### Example gateway with Caddy

This example uses a **dedicated Caddy 2.11.9 instance** with existing trusted certificates and a separate, loopback-only `odrm serve` process. Replace both reserved names and all four certificate paths. Give the gateway read access to the static files and TLS material only. Never publish the TLS keys. Arrange certificate renewal separately. Automatic HTTPS, the admin listener and configuration persistence are disabled in this example.

Copy only the contents of `build/watch-https/` to `/srv/odrm-watch/`. Keep the generated HTML policy intact. The media host forwards only object reads and range preflights to port 18787. Adjust the upstream if you chose a different port. Use this as a new `Caddyfile` in an isolated deployment. The global options apply to the entire instance.

```text
{
    admin off
    auto_https off
    persist_config off
    log default {
        output discard
    }
}

https://watch.example.org {
    tls /etc/odrm-tls/watch.pem /etc/odrm-tls/watch.key
    root * /srv/odrm-watch
    @js path *.js *.mjs
    header @js Content-Type text/javascript
    header Content-Security-Policy "frame-ancestors 'none'"
    header X-Content-Type-Options nosniff
    header Referrer-Policy no-referrer
    header Cache-Control no-store
    file_server
}

https://media.example.org {
    tls /etc/odrm-tls/media.pem /etc/odrm-tls/media.key
    @reads {
        path /objects/*
        method GET HEAD OPTIONS
    }
    handle @reads {
        reverse_proxy 127.0.0.1:18787
    }
    handle {
        respond 404
    }
}
```

Validate with `caddy validate --config Caddyfile` before starting the dedicated instance with `caddy run --config Caddyfile`. These hosts listen on HTTPS port 443. Limit reachability to your intended network. Keep access logs off for these URLs. The example discards diagnostic logs too. For ongoing operation, configure redacted diagnostics and limits without recording request URLs.

The local test substituted loopback addresses, temporary ports, paths and certificates. It verified HTTP/2 ranges and the full ciphertext, checked script types and headers, and rejected an untrusted origin, an unsigned URL, an expired grant and an invalid range. Public DNS, certificate renewal and remote clients depend on your deployment.

### Verify delivery

Open the new link on the second device and supply the matching key. Check startup, captions and a seek. The authenticated object response should be **206**, with a matching byte range. The signed HTTP origin denies an unsigned object request with **403**. CORS governs what a browser can read, while a valid signature controls access.

A **200** on a range request usually means a proxy stripped Range. A player trust error calls for checking `stores.js`, the build-time origins and the signed link together. A working desktop link that fails on a phone often contains a loopback URL somewhere in the chain. Rebuild and reissue after changing origins. [HTTPS playback evidence](../https-watch.md).

---

[← Local storage](Local-storage.md)  ·  [All guides](README.md)  ·  [Mobile and Safari →](Mobile.md)
