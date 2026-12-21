"""Run the Admin download and invite through two independent stock libraries."""

import argparse
from collections import Counter
from contextlib import ExitStack
import hashlib
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile

from sharing_export import Owner, origin, port
from sharing_demo import HOST, listen
from grants.api import Service
from grants.store import Store
from odrm.files import save_private
from odrm.http import Server
from owner_media import LocalMedia
from paired_stock import exercise, libraries
from smoke import Storage, running
from stock_surface import prepare, synthetic_source


def verify_browser(name, root, packages):
    import server

    # The Admin controller binds its host allowlist when imported.
    admin_port = server.PORT
    issuer = origin(28912)
    media = origin(28911)
    watch = origin(28910)
    objects = root / "objects"
    objects.mkdir()
    signer = secrets.token_bytes(32)
    server.admin_console.media = LocalMedia(
        objects, signer, {"storage": media, "watch": watch}
    )
    save_private(root / "master", secrets.token_bytes(32))
    store = Store(root / "state", issuer, root / "master", initialize=True)
    token = secrets.token_urlsafe(32).encode()
    save_private(root / "admin.key", token)
    service = Service(store, hashlib.sha256(token).digest(), [watch])
    counts = Counter()

    async def counted(scope, receive, send):
        if scope.get("method") == "POST" and scope["path"].startswith("/v1/device/"):
            counts[scope["path"].split("/")[-1]] += 1
        await service(scope, receive, send)

    with ExitStack() as ctx:
        storage = Server((HOST, 28911), objects, signer, watch)
        storage.RequestHandlerClass = Storage
        storage.seeking = storage.large = False
        storage.reads = 0
        ctx.enter_context(running(storage))
        ctx.enter_context(listen(counted, 28912))
        ctx.enter_context(listen(server.app, admin_port))
        owner = Owner(root, Path(os.environ["VEIL_CHROME"]))
        ctx.callback(owner.d.quit)
        source = synthetic_source(root, 35)
        owner.prepare(
            origin(admin_port) + "/admin",
            issuer,
            root / "admin.key",
            source,
            objects,
            False,
            publisher=media,
        )
        presentation = root / "presentation.mp4"
        prepare(source, owner.download / ("VEIL-" + owner.ident + ".mp4"), presentation)
        print(
            "PASS Downloaded carrier packets preserved in timed presentation",
            flush=True,
        )
        stock, rows = libraries(root, ctx, packages, owner.ident, presentation)
        ids = [owner.pair(**row) for row in rows]
        assert len(set(ids)) == 2
        print("PASS Admin paired both independent items", flush=True)
        exercise(
            name,
            packages,
            root,
            stock,
            storage,
            counts,
            owner.ident,
            owner.invite(),
            lambda: owner.unpair(ids[0]),
            owner.revoke,
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--packages", type=Path, required=True)
    parser.add_argument("names", nargs="*", default=["chrome", "firefox"])
    args = parser.parse_args()
    packages = args.packages.resolve()
    os.umask(0o077)
    for variable in ("OWNER_ORIGIN", "CF_ACCOUNT_ID", "cf_key"):
        os.environ.pop(variable, None)

    def hashes():
        return {
            path.relative_to(packages): hashlib.sha256(path.read_bytes()).digest()
            for path in packages.rglob("*")
            if path.is_file()
        }

    original = hashes()
    assert original and (packages / "chrome" / "manifest.json").is_file()
    assert len(list(packages.glob("*.xpi"))) == 1
    if len(args.names) > 1:
        # The Admin backend keeps the owner session in process memory.
        # Start the complete deployment from scratch for each browser.
        for name in args.names:
            subprocess.run(
                [sys.executable, "-u", __file__, "--packages", packages, name],
                check=True,
            )
            assert hashes() == original
        return
    name = args.names[0]
    if name not in ("chrome", "firefox"):
        parser.error("Choose chrome or firefox.")
    os.environ["PORT"] = str(port())
    with tempfile.TemporaryDirectory(prefix="veil-admin-stock-") as tmp:
        verify_browser(name, Path(tmp).resolve(), packages)
    assert hashes() == original
    print(name, "PASS Admin through two stock servers with unchanged packages")


if __name__ == "__main__":
    main()
