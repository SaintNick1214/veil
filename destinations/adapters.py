"""Owner-side adapters for transcoding providers. No movie keys cross this API."""

from __future__ import annotations

import base64
from dataclasses import dataclass, field
from datetime import datetime
import logging
from pathlib import Path
import re
import secrets
import time
from typing import Callable, Protocol
from urllib.parse import urlencode, urljoin, urlsplit

import httpx

from odrm.format import Invalid, output
from odrm.http import origin
from .grid import Carrier


@dataclass(frozen=True)
class Delivery:
    provider: str
    size: int
    transport: str
    expires: int = 0
    url: str = field(default="", repr=False)


class Destination(Protocol):
    """publish performs one explicit write. fetch never creates a second asset."""

    def publish(self, carrier: Carrier, issued: Callable[[str], None]) -> None: ...
    def fetch(self, reference: str, seconds: int, path: Path) -> Delivery: ...


def opaque(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,256}", value):
        raise Invalid("Unexpected provider reference.")
    return value


def same_host(base, value):
    if not isinstance(value, str) or not value or "\\" in value:
        raise Invalid("Missing provider URL.")
    full = urljoin(base, value)
    u = urlsplit(full)
    if u.username or u.password or u.fragment or u.scheme + "://" + u.netloc != base:
        raise Invalid("The provider returned a different origin.")
    return full


class API:
    def __init__(self, client=None, *, network_env=False):
        self.client = client or httpx.Client(
            follow_redirects=False,
            trust_env=network_env,
            timeout=httpx.Timeout(90, connect=15, write=300),
        )
        for name in ("httpx", "httpcore"):
            logging.getLogger(name).setLevel(logging.CRITICAL)

    def close(self):
        self.client.close()

    def request(self, method, url, allowed=(200, 201, 204), **kw):
        response = self.client.request(method, url, follow_redirects=False, **kw)
        if response.status_code not in allowed:
            raise Invalid(
                f"Provider {method} returned HTTP {response.status_code}. "
                "Check the same private asset before retrying."
            )
        return response

    def download(self, url, path):
        with self.client.stream(
            "GET", url, headers={"Accept-Encoding": "identity"}, follow_redirects=False
        ) as r:
            if r.status_code != 200:
                raise Invalid(
                    f"Private file returned HTTP {r.status_code}. Refresh the grant."
                )
            with output(path) as f:
                for data in r.iter_bytes(256 * 1024):
                    f.write(data)
                if (
                    not f.tell()
                    or "content-length" in r.headers
                    and f.tell() != int(r.headers["content-length"])
                ):
                    raise Invalid("Incomplete provider file.")
                return f.tell()


class PeerTube(API):
    def __init__(self, cfg, client=None):
        super().__init__(client)
        self.base = origin(cfg["endpoint"])
        self.channel = int(cfg["channel"])
        self.height = int(cfg.get("height", 0))
        if self.channel < 1 or not cfg["token"]:
            raise Invalid("Specify the channel and scoped PeerTube access token.")
        self.auth = {"Authorization": "Bearer " + cfg["token"]}

    def api(self, method, path, **kw):
        return self.request(
            method,
            self.base + "/api/v1/" + path,
            headers={**self.auth, **kw.pop("headers", {})},
            **kw,
        )

    def publish(self, carrier, issued):
        name = "odrm-" + secrets.token_hex(10)
        total = carrier.size
        init = self.api(
            "POST",
            "videos/upload-resumable",
            headers={
                "X-Upload-Content-Length": str(total),
                "X-Upload-Content-Type": "video/mp4",
            },
            json={
                "name": name,
                "channelId": self.channel,
                "filename": name + ".mp4",
                "privacy": 3,
                "waitTranscoding": True,
                "downloadEnabled": True,
                "generateTranscription": False,
                "commentsPolicy": 3,
            },
        )
        location = same_host(self.base, init.headers["location"])
        if urlsplit(location).path != "/api/v1/videos/upload-resumable":
            raise Invalid("Unexpected PeerTube upload path.")
        with carrier.path.open("rb") as f:
            while f.tell() < total:
                pos = f.tell()
                data = f.read(min(8 * 1024**2, total - pos))
                if not data:
                    raise Invalid("Carrier changed during the upload.")
                last = f.tell() == total
                result = self.request(
                    "PUT",
                    location,
                    allowed=(200, 201) if last else (308,),
                    headers={
                        **self.auth,
                        "Content-Type": "application/octet-stream",
                        "Content-Range": f"bytes {pos}-{f.tell() - 1}/{total}",
                    },
                    content=data,
                )
                if (
                    not last
                    and result.headers.get("Range") != f"bytes=0-{f.tell() - 1}"
                ):
                    raise Invalid("Unconfirmed upload offset.")
        ident = opaque(result.json()["video"]["uuid"])
        issued(ident)
        self.info(ident)

    def info(self, ref):
        data = self.api("GET", "videos/" + opaque(ref)).json()
        if data.get("uuid") != ref or data.get("privacy", {}).get("id") != 3:
            raise Invalid("PeerTube did not confirm a private asset.")
        return data

    def fetch(self, reference, seconds, path):
        data = self.info(reference)
        if data.get("state", {}).get("id") != 1:
            raise Invalid(
                "PeerTube is still processing this video. Check the same receipt later."
            )
        files = [x for x in data.get("files") or [] if x.get("fileUrl")]
        if self.height:
            files = [f for f in files if int(f["resolution"]["id"]) == self.height]
        if not files or data.get("downloadEnabled") is not True:
            raise Invalid(
                "Enable an authorized private Web Video rendition for this instance."
            )
        option = max(files, key=lambda f: int(f["resolution"]["id"]))
        src = same_host(self.base, option["fileUrl"])
        if (
            not re.fullmatch(
                r"/static/web-videos/private/[a-zA-Z0-9_.-]+\.mp4", urlsplit(src).path
            )
            or urlsplit(src).query
        ):
            raise Invalid("Only same-origin private Web Video MP4 is supported.")
        token = self.api("POST", "videos/" + opaque(reference) + "/token").json()[
            "files"
        ]
        expires = int(
            datetime.fromisoformat(token["expires"].replace("Z", "+00:00")).timestamp()
        )
        if expires <= time.time() or not token["token"]:
            raise Invalid("The private video grant expired.")
        url = src + "?" + urlencode({"videoFileToken": token["token"]})
        return Delivery("peertube", self.download(url, path), "mp4", expires, url)


class Mux(API):
    base = "https://api.mux.com/video/v1/"

    def __init__(self, cfg, client=None):
        from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey
        from cryptography.hazmat.primitives.serialization import load_pem_private_key

        self.kid = opaque(cfg["signing_id"])
        try:
            pem = cfg["signing_pem"].strip().replace("\\n", "\n").encode("ascii")
            if not pem.startswith(b"-----BEGIN "):
                # Mux supplies base64-encoded PEM at key creation.
                pem = base64.b64decode(b"".join(pem.split()), validate=True)
            self.pem = load_pem_private_key(pem, password=None)
            if not isinstance(self.pem, RSAPrivateKey) or self.pem.key_size < 2048:
                raise ValueError
        except (AttributeError, TypeError, ValueError):
            raise Invalid("Use the Mux RSA signing key as PEM or base64 PEM.") from None
        self.auth = httpx.BasicAuth(cfg["token_id"], cfg["token_secret"])
        super().__init__(client, network_env=cfg.get("network_env") is True)

    def api(self, method, path, **kw):
        return self.request(method, self.base + path, auth=self.auth, **kw).json()[
            "data"
        ]

    def publish(self, carrier, issued):
        data = self.api(
            "POST",
            "uploads",
            json={
                "new_asset_settings": {
                    "playback_policies": ["signed"],
                    "static_renditions": [{"resolution": "highest"}],
                    "video_quality": "plus",
                }
            },
        )
        issued(opaque(data["id"]))
        u = urlsplit(data["url"])
        if (
            u.scheme != "https"
            or u.username
            or u.password
            or u.port
            or u.fragment
            or not (
                u.hostname == "storage.googleapis.com"
                or (u.hostname or "").endswith(".mux.com")
            )
        ):
            raise Invalid("Unexpected Mux upload destination.")
        with carrier.path.open("rb") as f:
            self.request(
                "PUT",
                data["url"],
                headers={
                    "Content-Type": "video/mp4",
                    "Content-Length": str(carrier.size),
                },
                content=f,
            )

    def fetch(self, reference, seconds, path):
        import jwt

        upload = self.api("GET", "uploads/" + opaque(reference))
        if not upload.get("asset_id"):
            raise Invalid(
                "Mux has not produced an asset. Check the same receipt later."
            )
        asset = self.api("GET", "assets/" + opaque(upload["asset_id"]))
        ids = asset.get("playback_ids", [])
        if not ids or any(item.get("policy") != "signed" for item in ids):
            raise Invalid("Mux did not confirm signed-only playback.")
        files = (asset.get("static_renditions") or {}).get("files", [])
        if asset.get("status") != "ready" or not any(
            f.get("name") == "highest.mp4" and f.get("status") == "ready" for f in files
        ):
            raise Invalid(
                "The Mux highest static MP4 is not ready. Check the same receipt later."
            )
        playback = opaque(ids[0]["id"])
        expires = int(time.time()) + 3600
        token = jwt.encode(
            {"sub": playback, "aud": "v", "exp": expires, "kid": self.kid},
            self.pem,
            algorithm="RS256",
            headers={"kid": self.kid},
        )
        url = f"https://stream.mux.com/{playback}/highest.mp4?token={token}"
        return Delivery("mux", self.download(url, path), "mp4", expires, url)


class Cloudflare:
    """Use the desktop private reservation, HLS and signing client unchanged."""

    class Job:
        uid = direct_url = tus_url = None

        def __init__(self, n):
            self.n = n
            self.name = "odrm-test-" + secrets.token_hex(6)

        def update(self, **values):
            pass

    def __init__(self, cfg):
        import stream

        if not re.fullmatch("[0-9a-f]{32}", cfg["account"]) or not cfg["token"]:
            raise Invalid("Supply a Stream account and scoped token.")
        self.stream = stream
        self.credentials = (cfg["account"], cfg["token"])

    def publish(self, carrier, issued):
        job = self.Job(carrier.seconds)
        job.carrier = carrier.path
        self.stream.configure(self.credentials)
        try:
            self.stream.publish(job)
        finally:
            self.stream.configure(None)
            if job.uid:
                issued(opaque(job.uid))

    def fetch(self, reference, seconds, path):
        if not re.fullmatch("[a-f0-9]{32}", reference):
            raise Invalid("Invalid Stream reference.")
        job = self.Job(seconds)
        job.uid = reference
        self.stream.configure(self.credentials)
        try:
            self.stream.download(job, path, None, initial=True)
            grant = self.stream.share_link(reference)
        finally:
            self.stream.configure(None)
        return Delivery(
            "cloudflare", path.stat().st_size, "hls", grant["expires"], grant["url"]
        )
