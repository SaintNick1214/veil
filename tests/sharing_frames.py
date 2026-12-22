"""An Admin export and single portable HTTPS grant on four unmodified surfaces."""

import argparse
import base64
import json
import os
import secrets
import tempfile
from contextlib import ExitStack, contextmanager
from pathlib import Path

from sharing_standard import ROOT, Deployment, port, running, jellyfin, tls, wait
from rendered_browser import (
    probe,
    host_hls,
    sustained_signal,
    ordinary_files,
)
from rendered_local import compact_signal, digest
from odrm.http import Handler, Server
from odrm.files import save_private
from odrm.format import encode, restore
from owner_media import carrier as write_carrier


class FrameSites:
    def __init__(self, hls, sustained, stock=True, unlinked=False):
        self.unlinked = unlinked
        self.include_stock = stock
        self.hls = hls
        self.sustained = sustained
        self.unavailable = False
        self.leaks = 0

    def configure(self, owner, endpoint, library):
        self.web_port, self.cdn_port, second = port(), port(), port()
        self.web = endpoint("video.localhost", self.web_port)
        self.peer = endpoint("video.localhost", self.web_port)
        self.hls_site = endpoint("player.localhost", self.web_port)
        self.cdn = endpoint("segments.localhost", self.cdn_port)
        self.library = (
            [(owner.origin, library), (endpoint("library-b.localhost", second), second)]
            if self.include_stock
            else []
        )
        if not self.include_stock:
            owner.fronts.remove((owner.origin, library))
        self.sites = sorted(
            [self.web, self.hls_site, *[site for site, _ in self.library]]
        )

    def prepare(self, ctx, owner, ui, admin):
        root = owner.root
        token = root / "admin.key"
        save_private(token, owner.token.encode())
        video = (
            sustained_signal(root)
            if self.sustained
            else compact_signal(root, seconds=14.4)
        )
        captions = root / "captions.vtt"
        end = "00:01:07.900" if self.sustained else "00:00:14.300"
        captions.write_text(
            "WEBVTT\n\n00:00:00.050 --> 00:00:05.900\nMarker on the left\n\n"
            f"00:00:06.000 --> {end}\nMarker on the right\n"
        )
        if self.unlinked:
            # No server route for this object. Enroll it through the existing
            # ODRK2 file picker without adding a signed storage locator.
            key = root / "private" / "original.odrk"
            ident = encode(video, root / "offline", key, captions=captions)["id"]
            obj = root / "offline" / (ident + ".odrb")
            carrier = root / "presentation.mp4"
            write_carrier(
                obj,
                carrier,
                large_cells=True,
                playback_ms=68000 if self.sustained else 14400,
            )
            self.manual = obj, key, video, captions
            ui.d.get(admin)
            wait(ui.d, lambda: ui.el('a[href="#sharing"]').is_displayed())
            ui.el('a[href="#sharing"]').click()
            wait(ui.d, lambda: ui.el("#share-connect [name=issuer]").is_displayed())
            ui.el("#share-connect [name=issuer]").send_keys(owner.issuer)
            ui.el("#share-connect [name=token]").send_keys(owner.token)
            ui.submit("connect")
            ui.el("#share-asset [name=name]").send_keys("Offline import")
            ui.el("#share-asset [name=key]").send_keys(str(key))
            ui.submit("asset")
            assert ui.el("#shareTarget").get_property("value") == "asset:" + ident
            ui.el("#share-grant [name=name]").send_keys("Recipient")
            ui.submit("grant")
            ui.ident = ident
            print(
                "Admin imported an existing ODRK2 asset without a store link",
                flush=True,
            )
        else:
            ui.prepare(
                admin,
                owner.issuer,
                token,
                video,
                root / "objects",
                False,
                publisher=owner.store,
                large_cells=True,
                captions=captions,
                match_duration=True,
            )
            carrier = ui.download / ("VEIL-" + ui.ident + ".mp4")
            obj = root / "objects" / (ui.ident + ".odrb")
        owner.asset = ui.ident
        self.evidence = {
            "object": digest(obj),
            "original": digest(video),
            "carrier": digest(carrier),
            "bytes": obj.stat().st_size,
        }
        clock, source = probe(carrier), probe(video)
        assert len(clock["streams"]) == 1
        assert (
            abs(
                float(clock["format"]["duration"]) - float(source["format"]["duration"])
            )
            < 0.025
        )
        print(
            "Silent presentation clock matched",
            clock["format"]["duration"],
            "seconds",
            obj.stat().st_size,
            "ODRB bytes",
            flush=True,
        )
        # A genuine, unrelated Grid asset. No device has a grant for it.
        other = encode(video, root / "other", root / "private" / "other.odrk")["id"]
        write_carrier(
            root / "other" / (other + ".odrb"), root / "other.mp4", playback_ms=9000
        )
        self.other = other
        # Keep the original and its captions away from all public fixtures.
        # Ordinary video must be unrelated to the protected test movie.
        plain_root = root / "ordinary"
        plain_root.mkdir()
        plain, subs = ordinary_files(plain_root)
        assert digest(plain) != digest(video) and digest(subs) != digest(captions)
        files, segments = (
            {
                "/other.mp4": root / "other.mp4",
                "/movie.mp4": carrier,
                "/ordinary.mp4": plain,
                "/plain.vtt": subs,
            },
            {},
        )
        hls_code, details = host_hls(root, carrier, self.hls, files, segments, self.cdn)
        self.segments = details["segments"]
        print("Local HLS remux only", self.segments, "segments", flush=True)
        plain_segments = {}
        plain_hls, _ = host_hls(
            plain_root,
            plain,
            self.hls,
            files,
            plain_segments,
            self.cdn + "/plain",
            ordinary=True,
        )
        segments.update({"/plain" + k: v for k, v in plain_segments.items()})
        assert not {video, captions}.intersection([*files.values(), *segments.values()])
        intro = """<!doctype html><meta charset=utf-8><title>Film</title>
        <style>video{display:block;width:800px;height:450px;margin:24px auto}
        #stage{position:relative;width:800px;height:450px;margin:24px auto}
        #stage video{margin:0;position:absolute;inset:0}</style>
        <script>window.deliveries=0;addEventListener("message",()=>deliveries++)</script>"""
        pages = {
            "/movie": intro + '<video controls playsinline src="/movie.mp4"></video>',
            "/different": intro
            + '<video controls playsinline src="/other.mp4"></video>',
            "/ordinary": intro
            + '<video controls playsinline src="/ordinary.mp4"><track label="Subtitles" kind="subtitles" src="/plain.vtt" default></video>',
            # A single moving video beside a paused one is a valid target.
            # Start two equal-size carriers in the same gesture to test ambiguity.
            "/multiple": intro
            + "<style>video{width:560px;height:315px;margin:8px auto}</style>"
            + '<video controls playsinline src="/movie.mp4"></video>' * 2
            + """<button id="play">Play both</button><script>
            document.getElementById('play').onclick=()=>{
              for (const video of document.querySelectorAll('video')) video.play();
            };</script>""",
            "/adaptive": intro
            + """<div id="stage"><video playsinline></video></div>
            <button id="play">Play</button><script>
            const movie=document.querySelector('video');
            document.getElementById('play').onclick=()=>movie.paused ? movie.play() : movie.pause();
            </script>"""
            + hls_code,
        }
        pages["/ordinary-hls"] = (
            pages["/adaptive"]
            .replace(hls_code, plain_hls)
            .replace(
                "</video>",
                '<track label="Subtitles" kind="subtitles" src="/plain.vtt" default></video>',
            )
        )
        sites = self

        class Fixture(Handler):
            def do_GET(self):
                if any(
                    k in self.path + str(self.headers)
                    for k in (
                        "veil://",
                        ui.ident,
                        "#odrm=",
                        "ODRK2.",
                        "Bearer ",
                        "VEIL1 ",
                    )
                ):
                    sites.leaks += 1
                    return self.empty(403)
                edge = self.server.server_port == sites.cdn_port
                source = segments if edge else files
                if self.path in source:
                    mime = {
                        ".mp4": "video/mp4",
                        ".m3u8": "application/vnd.apple.mpegurl",
                        ".js": "text/javascript",
                        ".vtt": "text/vtt",
                        ".m4s": "video/iso.segment",
                    }
                    return self.file(source[self.path], mime[Path(self.path).suffix])
                if edge or self.path not in pages:
                    return self.empty(404)
                body = pages[self.path].encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.send_header("Content-Length", str(len(body)))
                self.send_header(
                    "Content-Security-Policy",
                    f"default-src 'none'; media-src 'self' blob:; connect-src 'self' {sites.cdn}; frame-src chrome-extension: moz-extension:; script-src 'self' 'unsafe-inline'; style-src 'unsafe-inline'",
                )
                self.end_headers()
                self.wfile.write(body)

        for number in [self.web_port, self.cdn_port]:
            http = Server(
                ("127.0.0.1", number),
                root / "empty",
                secrets.token_bytes(32),
                self.hls_site,
            )
            http.RequestHandlerClass = Fixture
            ctx.enter_context(running(http))

        self.stock = []
        for index, (site, number) in enumerate(self.library):
            folder = root / ("stock" + str(index))
            folder.mkdir()
            version, password, item, ordinary = ctx.enter_context(
                jellyfin(
                    os.environ["VEIL_JELLY"],
                    folder,
                    None,
                    carrier=carrier,
                    port=number,
                    ordinary=(plain, subs),
                )
            )
            assert {digest(p) for p in (folder / "jelly-media").rglob("*.mp4")} == {
                self.evidence["carrier"],
                digest(plain),
            }
            self.stock.append(
                dict(site=site, password=password, item=item, ordinary=ordinary)
            )
            print(
                "Disposable stock Jellyfin",
                index + 1,
                version,
                "offline import" if self.unlinked else "raw Admin export",
                flush=True,
            )
        if self.include_stock:
            assert (
                len(self.stock) == 2 and self.stock[0]["item"] != self.stock[1]["item"]
            )
        self.grant_ready = True

    def entry(self, owner):
        ui = owner.ui
        if not self.grant_ready:
            ui.el("#share-grant [name=name]").send_keys(
                "Temporary viewer " + secrets.token_hex(3)
            )
            ui.submit("grant")
        self.grant_ready = False
        box = ui.el("#share-invite [name=standard]")
        if not box.is_selected():
            box.click()
        ui.el("#share-invite [name=frames]").send_keys(" ".join(self.sites))
        ui.el("#share-invite button").click()
        wait(ui.d, lambda: ui.el("#inviteCode").is_displayed())
        code = ui.el("#inviteCode").get_property("value")
        assert code.startswith("veil://grant/v2#")
        encoded = code.split("#")[1].split("!")[0]
        assert json.loads(
            base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4))
        ) == {
            "issuer": owner.issuer,
            "store": None if self.unlinked else owner.store,
            "origins": [],
            "frames": self.sites,
        }
        ui.el("#continue").click()
        ui.idle()
        owner.reset_counts()
        owner.storage.reads = 0
        self.unavailable = False
        return dict(
            code=code,
            unlinked=self.unlinked,
            issuer=owner.issuer,
            store=owner.store,
            sites=self.sites,
            asset=owner.asset,
            stock=self.stock,
            web=self.web,
            hls=self.hls_site,
            cdn=self.cdn,
            segments=self.segments,
            peer=self.peer,
            other=self.other,
            proof=self.evidence,
            sustained=self.sustained,
        )

    def action(self, owner, op):
        if op == "stats":
            return {**owner.counts, "reads": owner.storage.reads, "leaks": self.leaks}
        if op == "revoke":
            owner.ui.revoke()
        elif op in ("offline", "online"):
            if owner.container:
                if op == "offline":
                    owner.container.stop()
                else:
                    owner.container.start()
                print("Compose issuer", op, flush=True)
            else:
                self.unavailable = op == "offline"
        else:
            raise ValueError("Unknown test action")
        return True


@contextmanager
def deployment(hls, sustained=False, *, stock=True, compose=False, unlinked=False):
    os.umask(0o077)
    with (
        tempfile.TemporaryDirectory(
            prefix="veil-private-", dir=ROOT / "build" if compose else None
        ) as tmp,
        ExitStack() as ctx,
    ):
        root = Path(tmp).resolve()
        names = [
            "media-a.localhost",
            "library-a.localhost",
            "library-b.localhost",
            "video.localhost",
            "player.localhost",
            "segments.localhost",
        ]
        ca, cert, key = tls(root, local_names=names)
        sites = FrameSites(hls, sustained, stock, unlinked)
        owner = Deployment(
            ctx, root / "owner", "a", ca, cert, key, frames=sites, compose=compose
        )
        yield root, ca, owner, sites


def exercise(name, packages, root, ca, owner, sites, launch=None, previous=None):
    from frames_recipient import run

    def hashes():
        return {
            str(p.relative_to(packages)): digest(p)
            for p in packages.rglob("*")
            if p.is_file()
        }

    original = hashes()
    entry = sites.entry(owner)

    def action(op):
        return sites.action(owner, op)

    with tempfile.TemporaryDirectory(dir=root) as profile:
        if launch:
            launch(ca, entry, action)
        else:
            binary = Path(os.environ["VEIL_CHROME" if name == "chrome" else "VEIL_FF"])
            run(
                name, binary, packages, Path(profile), ca, entry, action,
                key_file=sites.manual[1] if sites.unlinked else None,
                previous=previous,
            )
    assert original == hashes() and owner.storage.reads == sites.leaks == 0
    if sites.unlinked:
        obj, key, video, captions = sites.manual
        for kind, source in (("original", video), ("vtt", captions)):
            path = root / (name + "-restore-" + kind)
            restore(obj, key, path, kind)
            assert digest(path) == digest(source)
        print(
            name,
            "PASS offline original and captions restored after revocation",
            flush=True,
        )
    print(
        name,
        "PASS unchanged standard package, no item pairings or signed media reads",
        flush=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hls-player", type=Path, required=True)
    parser.add_argument("--packages", type=Path, required=True)
    parser.add_argument("--sustained", action="store_true")
    parser.add_argument(
        "--previous-packages", type=Path,
        help="Enroll once under the earlier 0.5.6 UI and upgrade that profile to the toolbar.",
    )
    parser.add_argument(
        "--unlinked-import",
        action="store_true",
        help="Import ODRK2 without a locator and verify offline recovery after revocation.",
    )
    parser.add_argument(
        "--web-only",
        action="store_true",
        help="Run the native and HLS pages without stock libraries.",
    )
    parser.add_argument("browser", choices=["chrome", "firefox"])
    parser.add_argument(
        "--compose-issuer",
        action="store_true",
        help="Run and recreate the standalone issuer container on the local engine.",
    )
    args = parser.parse_args()
    with deployment(
        args.hls_player.resolve(),
        args.sustained,
        stock=not args.web_only,
        compose=args.compose_issuer,
        unlinked=args.unlinked_import,
    ) as fixture:
        exercise(
            args.browser, args.packages.resolve(), *fixture,
            previous=args.previous_packages.resolve() if args.previous_packages else None,
        )
