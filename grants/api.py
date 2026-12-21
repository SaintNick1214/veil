"""Small JSON-only ASGI interface. No cookies, request logging or redirects."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import re
import time
from collections import Counter
from urllib.parse import urlsplit

from .policy import OWNER, PUBLIC, Refused, execute, require
from .store import canonical

LIMIT = 16384
EXTENSION = re.compile(r"chrome-extension://[a-p]{32}|moz-extension://[a-f0-9-]{36}")


class Service:
    def __init__(self, store, owner_hash, watches, reader_hash=None):
        self.store = store
        self.host = urlsplit(store.issuer).netloc
        self.owner = owner_hash
        self.reader = reader_hash
        self.watches = {canonical(origin) for origin in watches}
        self.window = None
        self.requests = Counter()

    def limit(self, peer, admin):
        # Single process, bounded cardinality. Under a proxy the proxy's own
        # limit must also run per source. Never infer a peer from forwarded headers.
        window = int(time.monotonic()) // 60
        if self.window != window:
            self.window = window
            self.requests.clear()
        bucket = (peer, admin)
        require(bucket in self.requests or len(self.requests) < 4096, "busy", 429)
        self.requests[bucket] += 1
        require(self.requests[bucket] <= (300 if admin else 180), "busy", 429)

    def authorize(self, op, auth):
        require(re.fullmatch(rb"Bearer [A-Za-z0-9_-]{43}", auth), "auth", 401)
        digest = hashlib.sha256(auth[7:]).digest()
        manage = hmac.compare_digest(digest, self.owner)
        require(
            manage
            or (
                op == "status"
                and self.reader
                and hmac.compare_digest(digest, self.reader)
            ),
            "auth",
            403,
        )

        return manage

    async def route(self, scope, receive, response):
        headers = dict(scope["headers"])
        require(headers.get(b"host") == self.host.encode(), "issuer", 403)
        require(not scope["query_string"] and b"cookie" not in headers)
        path = scope["path"]
        if path == "/v1/info" and scope["method"] == "GET":
            return {"v": 1, "issuer": self.store.issuer}
        origin = headers.get(b"origin")
        public = path.startswith("/v1/device/")
        prefix = "/v1/device/" if public else "/v1/admin/"
        op = path.removeprefix(prefix)
        require(
            path.startswith(prefix) and op in (PUBLIC if public else OWNER),
            "missing",
            404,
        )
        if public:
            require(b"authorization" not in headers)
            if origin:
                value = origin.decode("ascii")
                require(
                    value in self.watches or EXTENSION.fullmatch(value), "origin", 403
                )
                response.append((b"access-control-allow-origin", origin))
            if scope["method"] == "OPTIONS":
                require(
                    origin and headers.get(b"access-control-request-method") == b"POST"
                )
                response.extend(
                    [
                        (b"access-control-allow-methods", b"POST"),
                        (b"access-control-allow-headers", b"Content-Type"),
                    ]
                )
                return {}
        else:
            require(not origin, "origin", 403)
        self.limit(scope["client"][0], not public)
        if not public:
            manage = self.authorize(op, headers.get(b"authorization", b""))
        require(
            scope["method"] == "POST"
            and headers.get(b"content-type") == b"application/json"
        )
        require(b"content-encoding" not in headers)
        body = bytearray()
        while True:
            event = await asyncio.wait_for(receive(), timeout=5)
            require(event["type"] == "http.request")
            body.extend(event["body"])
            require(len(body) <= LIMIT, "size", 413)
            if not event["more_body"]:
                break
        result = await asyncio.to_thread(execute, self.store, op, json.loads(body))
        if not public and op == "status":
            result["canManage"] = manage
        return result

    async def __call__(self, scope, receive, send):
        headers = [
            (b"cache-control", b"no-store"),
            (b"referrer-policy", b"no-referrer"),
            (b"x-content-type-options", b"nosniff"),
            (b"vary", b"Origin"),
            (b"content-type", b"application/json"),
            (b"content-security-policy", b"default-src 'none'; frame-ancestors 'none'"),
        ]
        try:
            data = await asyncio.wait_for(
                self.route(scope, receive, headers), timeout=12
            )
            code = 200
        except Refused as exc:
            data, code = {"error": exc.code}, exc.status
        except (ValueError, RecursionError):
            data, code = {"error": "invalid"}, 400
        except Exception:  # noqa: BLE001 - suppress potentially sensitive diagnostics
            data, code = {"error": "unavailable"}, 503
        await send({"type": "http.response.start", "status": code, "headers": headers})
        await send(
            {
                "type": "http.response.body",
                "body": json.dumps(data, separators=(",", ":")).encode(),
            }
        )
