"""Private synthetic Grid test. No external listener and no object-serving route."""

import argparse
import hashlib
import json
import os
import re
import secrets
import shutil
import socket
import sqlite3
import subprocess
import tempfile
import time
from contextlib import ExitStack, closing
from pathlib import Path

import httpx
from sharing_demo import HOST, listen
from smoke import running

from grants.api import Service
from grants.store import Store
from odrm.files import regular, save_private
from odrm.http import Handler, Server
from owner_media import LocalMedia

PUBLIC = f"http://{HOST}:31911"
ISSUER = f"http://{HOST}:31912"
WATCH = f"http://{HOST}:31910"


def digest(path):
    regular(path)
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def setup(working, signer, previous=None):
    """Create a fresh issuer or use a quarantined copy of our private test issuer."""
    working.mkdir(mode=0o700, parents=True, exist_ok=True)
    storage = working / "objects"
    storage.mkdir(mode=0o700)
    local = LocalMedia(storage, signer, {"storage": PUBLIC, "watch": WATCH})
    if previous is None:
        save_private(working / "master", secrets.token_bytes(32))
        store = Store(working / "state", ISSUER, working / "master", initialize=True)
        return store, local, None

    # Accept only a local, completed synthetic test on these pinned loopback
    # origins. Never reuse a previous grant, locator, credential or session.
    previous = previous.resolve(strict=True)
    if previous == working.resolve() or previous.stat().st_mode & 0o077:
        raise ValueError("Use a private original test directory.")
    evidence = json.loads((previous / "proof.json").read_text())
    ident = evidence["asset"]
    if (
        not re.fullmatch(r"[0-9a-f]{32}", ident)
        or evidence.get("fixture") != "local-grid-v1"
        or evidence["requests"].get("objects", 0) != 0
        or not evidence["browsers"]
        or set(evidence["browsers"]) - {"chrome", "firefox"}
    ):
        raise ValueError("Missing local frame test evidence.")
    original = LocalMedia(previous / "objects", signer, local.profile)
    path = previous / f"VEIL-{ident}.mp4"
    encrypted = previous / "objects" / f"{ident}.odrb"
    if (
        not original.owns(ISSUER, ident)
        or digest(path) != evidence["carrierSha256"]
        or digest(encrypted) != evidence["odrbSha256"]
    ):
        raise ValueError("The previous synthetic test has changed.")
    db = previous / "state" / "grants.sqlite3"
    regular(db)
    dest = working / "state"
    dest.mkdir(mode=0o700)
    dbcopy = dest / db.name
    dbcopy.touch(mode=0o600, exist_ok=False)
    with (
        closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as source,
        closing(sqlite3.connect(dbcopy)) as target,
    ):
        if source.execute("SELECT id FROM assets").fetchall() != [(ident,)]:
            raise ValueError("This is not a single-asset fixture.")
        source.backup(target)
    store = Store(dest, ISSUER, previous / "master")
    store.quarantine()
    # The local Admin owns this temporary catalog. It has no store server.
    carrier = working / path.name
    shutil.copyfile(path, carrier)
    shutil.copyfile(encrypted, storage / encrypted.name)
    save_private(*local.receipt(ISSUER, ident))
    local.exports[ident] = (ISSUER, carrier)
    local.previews[secrets.token_hex(16)] = (ident, carrier, carrier.lstat())
    return store, local, evidence


def compact_signal(work, seconds=13.6):
    """A moving white marker crosses two stripes, with a continuous 440 Hz tone."""
    path = work / "moving-marker.mp4"
    source = (
        f"color=0x133043:size=1280x720:rate=5:duration={seconds},"
        "drawbox=x=0:y=180:w=1280:h=90:color=0x46b2a3:t=fill,"
        "drawbox=x=0:y=270:w=1280:h=90:color=0xefac62:t=fill[base];"
        f"color=white:size=48x72:rate=5:duration={seconds}[mark];"
        f"[base][mark]overlay=x='16*round(77*t/{seconds})':y=456:shortest=1"
    )
    for crf in (32, 34, 36, 38):
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-nostdin",
                "-y",
                "-f",
                "lavfi",
                "-i",
                source,
                "-f",
                "lavfi",
                "-i",
                f"sine=frequency=440:sample_rate=8000:duration={seconds}",
                "-c:v",
                "libx264",
                "-threads",
                "3",
                "-preset",
                "slow",
                "-pix_fmt",
                "yuv420p",
                "-g",
                "70",
                "-crf",
                str(crf),
                "-c:a",
                "aac",
                "-b:a",
                "6k",
                "-movflags",
                "+faststart",
                "-shortest",
                path,
            ],
            check=True,
        )
        budget = 2 if seconds == 13.6 else 4
        if 10512 < path.stat().st_size + 584 <= budget * 10512:
            print("Moving marker and tone", path.stat().st_size, "bytes", flush=True)
            return path
    raise RuntimeError("The test signal did not fit its Grid group budget.")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--resume",
        type=Path,
        help="Original private directory from a completed local synthetic frame test.",
    )
    p.add_argument("--check", action="store_true")
    args = p.parse_args()
    os.umask(0o077)
    for name in ("OWNER_ORIGIN", "CF_ACCOUNT_ID", "cf_key"):
        os.environ.pop(name, None)
    os.environ["PORT"] = "31765"
    import server

    if server.PORT != 31765:
        raise RuntimeError("Private test needs its own Admin port.")
    with (
        tempfile.TemporaryDirectory(prefix="veil-frames-local-") as temp,
        ExitStack() as stack,
    ):
        # The QA package also pins these ports for the two temporary
        # Jellyfin libraries. Reserve them without listening during a
        # standalone demo, so no unrelated local site can claim them.
        for number in (31913, 31914):
            guard = stack.enter_context(socket.socket())
            guard.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                guard.bind((HOST, number))
            except OSError:
                raise SystemExit(
                    f"Test port {number} is in use. Leave its owner alone."
                ) from None
        work = Path(temp).resolve()
        signer = secrets.token_bytes(32)
        store, local, receipt = setup(work, signer, args.resume)
        server.admin_console.media = local
        token = secrets.token_urlsafe(32).encode()
        save_private(work / "admin.key", token)
        app = Service(store, hashlib.sha256(token).digest(), [WATCH])

        class Preview(Handler):
            def do_GET(self):
                if self.headers.get("Host") != f"{HOST}:31911":
                    return self.empty(403)
                if not local.serve(self, identify=False):
                    return self.empty(404)

        preview = Server((HOST, 31911), work / "empty", signer, WATCH)
        preview.RequestHandlerClass = Preview
        stack.enter_context(running(preview))
        stack.enter_context(listen(app, 31912))
        stack.enter_context(listen(server.app, server.PORT))
        admin = f"http://{HOST}:{server.PORT}/admin"
        with httpx.Client(trust_env=False) as client:
            client.get(admin).raise_for_status()
            client.get(ISSUER + "/v1/info").raise_for_status()
            assert client.get(PUBLIC + "/objects/sample").status_code == 404
            if receipt:
                url = local.available(ISSUER)[receipt["asset"]]
                page = client.get(url)
                page.raise_for_status()
                assert receipt["asset"] not in page.text
                response = client.get(url.replace("/view/", "/preview/"))
                assert "server-timing" not in response.headers
                assert (
                    hashlib.sha256(response.content).hexdigest()
                    == receipt["carrierSha256"]
                )
            else:
                source = compact_signal(work)
        if args.check:
            print("PASS disposable local Admin, preview and issuer. No object route.")
            return
        print("Local Admin", admin + "#sharing")
        print("Issuer", ISSUER)
        print("Admin token file", work / "admin.key")
        if receipt:
            print(
                "Use Renew local access for the one synthetic video before issuing a fresh test grant."
            )
            print("Encrypted preview", url)
        else:
            print("Synthetic input", source)
            print("Select the second Grid layer in Admin before encryption.")
        print(
            "Keep this private terminal open. Press Control+C to end the test and discard its changes.",
            flush=True,
        )
        try:
            while True:
                time.sleep(30)
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions.")
    main()
