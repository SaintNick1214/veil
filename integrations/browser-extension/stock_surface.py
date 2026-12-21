"""Unmodified Jellyfin Web, private synthetic library and isolated recipient profiles."""

import argparse
import os
import secrets
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.parse import quote
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from browsers import browser, open_player, toolbar
from discovery_browser import service, Storage, Server, WATCH, running, build, execute
from smoke import JELLYFIN, jellyfin, watch_link, cli
from owner_media import carrier
from publish_direct import prepare, binding


def synthetic_source(root, seconds):
    source = root / "original.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-nostdin",
            "-f",
            "lavfi",
            "-i",
            f"testsrc2=s=640x360:r=24:d={seconds}",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency=440:sample_rate=48000:duration={seconds}",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-pix_fmt",
            "yuv420p",
            "-g",
            "24",
            "-keyint_min",
            "24",
            "-sc_threshold",
            "0",
            *(
                [
                    "-b:v",
                    "880k",
                    "-maxrate",
                    "880k",
                    "-minrate",
                    "880k",
                    "-bufsize",
                    "1760k",
                    "-x264-params",
                    "nal-hrd=cbr:force-cfr=1",
                ]
                if seconds > 100
                else ["-crf", "21"]
            ),
            "-c:a",
            "aac",
            "-movflags",
            "+faststart",
            "-shortest",
            str(source),
        ],
        check=True,
    )
    return source


def publish(root, seconds):
    source = synthetic_source(root, seconds)
    cc = root / "caption.vtt"
    cc.write_text(
        "WEBVTT\n\n00:00:00.000 --> 00:00:07.500\nFirst cue\n\n00:00:08.000 --> 00:00:17.500\nSecond cue\n\n00:05:00.000 --> 00:05:59.000\nLate cue\n"
    )
    keyfile = root / "private" / "fixture.odrk"
    ident = cli(
        "encode",
        source,
        "--store",
        root / "objects",
        "--key-out",
        keyfile,
        "--captions",
        cc,
    )["id"]
    if seconds > 100:
        assert source.stat().st_size > 40 * 1024 * 1024
    raw = root / "grid.mp4"
    carrier(root / "objects" / (ident + ".odrb"), raw)

    timed = root / "presentation.mp4"
    actual = prepare(source, raw, timed)
    print(
        "Owned movie",
        source.stat().st_size,
        "carrier",
        timed.stat().st_size,
        "duration",
        actual,
        "packet equality verified",
        flush=True,
    )
    return timed, ident, keyfile.read_text().strip()


def trial(
    name,
    root,
    stock,
    issued,
    ext,
    code,
    ident,
    storage,
    requests,
    ref=None,
    revoke=None,
    saved=None,
):
    version, password, item = stock
    binary = Path(os.environ["VEIL_CHROME" if name == "chrome" else "VEIL_FF"])
    resuming = issued == "restart"
    profile = root / (name + ("manual" if saved else issued))
    with browser(name, binary, ext, profile, default_media=True) as (
        d,
        extension,
    ):
        web, vault = open_player(d, extension)

        def el(key):
            return d.find_element(By.ID, key)

        def visible(selector):
            return next(
                (
                    e
                    for e in d.find_elements(By.CSS_SELECTOR, selector)
                    if e.is_displayed()
                ),
                None,
            )

        js = d.execute_script

        def wait(test):
            return WebDriverWait(d, 18, poll_frequency=0.12).until(lambda _: test())

        def position():
            return js(
                """const v=document.querySelector('video'), b=v.getBoundingClientRect();
               return [b.x,b.y,b.width,b.height]"""
            )

        def placed():
            return js(
                """const v=document.querySelector('video');
                return v?.nextElementSibling?.style?.pointerEvents==='none' && v.style.opacity==='0'"""
            )

        def enter():
            if name == "chrome":
                host = d.find_element(By.CSS_SELECTOR, "video + div")
                d.switch_to.frame(
                    host.shadow_root.find_element(By.CSS_SELECTOR, "iframe")
                )
            else:
                d.switch_to.frame(0)

        stage = "login"
        try:
            d.switch_to.window(web)
            url = JELLYFIN + "/web/index.html#!/details?id=" + item
            if resuming:
                d.get(url)
                wait(lambda: visible(".btnPlay") or visible("input[type=text]"))
            else:
                d.get(JELLYFIN + "/web/index.html")
            if not resuming or visible("input[type=text]"):
                wait(lambda: visible("input[type=text]")).send_keys("local-test")
                wait(lambda: visible("input[type=password]")).send_keys(
                    password, Keys.ENTER
                )
                wait(lambda: not visible("input[type=password]"))
            d.get(url)
            wait(lambda: visible(".btnPlay"))
            assert ident not in d.page_source and "[VEIL:" not in d.page_source
            stage = "consent"
            toolbar(
                d,
                web,
                vault,
                name,
                "No VEIL signal available. Ordinary playback stays unchanged.",
            )
            secret = saved[0] if saved else secrets.token_urlsafe(24)
            if resuming:
                assert el("disable").is_displayed() and not el("confirm").is_displayed()
            else:
                el("enable").click()
                wait(lambda: el("disable").is_displayed())
                el("pass").send_keys(secret)
                el("confirm").send_keys(secret)
                if not saved and issued != "without":
                    stage = "accept"
                    el("deviceInvite").send_keys(code)
                    el("deviceJoin").click()
                    wait(lambda: "Grant saved" in el("deviceNote").text)
                else:
                    el("unlock").click()
                wait(lambda: el("lock").is_displayed())
            handles = set(d.window_handles)
            d.switch_to.window(web)
            stage = "native Play"
            before = storage.reads, requests["challenge"]
            storage.ranges.clear()
            wait(lambda: visible(".btnPlay")).click()
            wait(
                lambda: js(
                    "const v=document.querySelector('video');return v?.videoWidth===arguments[0] && !v.paused && v.currentTime>.3",
                    640 if issued == "ordinary" else 1920,
                )
            )
            current = d.current_url
            original = position()
            assert js(
                r"""const v=document.querySelector('video'), p=new URL(v.currentSrc);
               return p.origin===location.origin && /^\/Videos\/[a-f0-9-]+\/stream(\.mp4)?$/i.test(p.pathname) &&
                   !v.controls && !v.mediaKeys && !v.srcObject && !v.hasAttribute('data-veil-id') &&
                   performance.getEntriesByType('resource').filter(e=>e.initiatorType==='video').every(e=>!e.serverTiming?.some(m=>m.name==='veil'))"""
            )
            if ref:
                assert ref[0] == current and ref[1] == original
            if saved:
                stage = "restart locked" if resuming else "manual setup"
                time.sleep(1)
                assert not placed() and storage.reads == before[0]
                d.switch_to.window(vault)
                wait(lambda: el("object").text == ident)
                if resuming:
                    assert "Unlock" in el("status").text
                    el("pass").send_keys(secret)
                    el("unlock").click()
                    wait(lambda: el("lock").is_displayed())
                else:
                    el("grant").send_keys(saved[1])
                    el("key").send_keys(saved[2])
                    if not el("remember").is_selected():
                        el("remember").click()
                    el("start").click()
                d.switch_to.window(web)
            elif issued != "with":
                stage = "no access"
                time.sleep(1.5)
                assert (
                    not placed()
                    and storage.reads == before[0]
                    and position() == original
                )
                assert js(
                    "const v=document.querySelector('video');return v.currentTime>1 && !v.paused && !v.style.opacity && !frames.length"
                )
                d.switch_to.window(vault)
                if issued == "ordinary":
                    assert (
                        el("object").text != ident
                        and requests["challenge"] == before[1]
                    )
                    print(
                        name,
                        "PASS ordinary stock Play, native video advances, zero grant challenges and private reads",
                    )
                    return
                wait(lambda: el("object").text == ident)
                wait(
                    lambda: (
                        ("No saved access" if issued == "without" else "Access denied")
                        in el("status").text
                    )
                )
                assert requests["challenge"] == before[1] + (issued == "revoked")
                print(
                    name,
                    issued,
                    "PASS native carrier advancing, no private reads, detected, viewport",
                    original,
                )
                return current, original
            stage = "placement"
            wait(placed)
            assert (
                d.current_url == current
                and set(d.window_handles) == handles
                and original == position()
            )
            assert js(
                """const v=document.querySelector('video'),b=v.nextElementSibling.getBoundingClientRect();
                let readable=false;
                try {readable=!!window.frames[0].document;} catch{}
                return !readable && !v.nextElementSibling.shadowRoot && !document.querySelector('iframe') &&
                [b.x,b.y,b.width,b.height].every((x,i)=>Math.abs(x-arguments[0][i])<.5)""",
                original,
            )
            assert all(
                x not in d.page_source
                for x in (secret, code, ident, "ODRK2.", "#odrm=")
            )
            enter()
            stage = "frame playback"
            wait(
                lambda: js(
                    "const v=document.querySelector('video');return location.protocol.endsWith('-extension:') && v.videoWidth===640 && !v.paused && v.currentTime>.5"
                )
            )
            assert js(
                """const v=document.querySelector('video'),b=v.getBoundingClientRect();
                 return v.volume>0 && !v.muted && b.x===0 && b.y===0 && Math.abs(b.width-arguments[0][2])<.5 &&
                 Math.abs(b.height-arguments[0][3])<.5""",
                original,
            )
            js(
                """const v=document.querySelector('video'),ac=new AudioContext(), meter=ac.createAnalyser();
                ac.createMediaElementSource(v).connect(meter);meter.connect(ac.destination);
                window.audioPresent=()=>{const a=new Float32Array(meter.fftSize);
                   meter.getFloatTimeDomainData(a);return a.some(x=>Math.abs(x)>.002)};
                ac.resume()"""
            )
            wait(lambda: js("return audioPresent()"))
            d.switch_to.default_content()
            if storage.largeMovie:
                early = sum(b - a + 1 for a, b in storage.ranges)
                assert early < storage.bytes // 2
                print(
                    name,
                    "streaming before seek",
                    early,
                    "private bytes of",
                    storage.bytes,
                    flush=True,
                )
            stage = "pause and seek"
            # Exercise the stock player's media clock. Never patch player APIs.
            js("document.querySelector('video').pause()")
            enter()
            wait(lambda: js("return document.querySelector('video').paused"))
            d.switch_to.default_content()
            js("const v=document.querySelector('video'); v.currentTime=10;v.play()")
            enter()
            wait(
                lambda: js(
                    """const v=document.querySelector('video');
                return !v.paused && v.currentTime>10.1 && v.currentTime<13 && audioPresent() &&
                    v.textTracks[0]?.activeCues?.[0]?.text==='Second cue'"""
                )
            )
            actual = js("return document.querySelector('video').currentTime")
            d.switch_to.default_content()
            hostTime = js("return document.querySelector('video').currentTime")
            assert (
                abs(hostTime - actual) < 0.7
                and d.current_url == current
                and requests["issue"] == (0 if saved else 1)
            )
            print(
                name,
                "PASS same URL and rectangle, stock clock pause/resume, seek, decoded audio, second cue, delta",
                round(abs(hostTime - actual), 3),
            )
            if storage.largeMovie:
                stage = "seek beyond 32 MiB"
                storage.ranges.clear()
                js("document.querySelector('video').currentTime=321")
                enter()
                wait(
                    lambda: js(
                        """const v=document.querySelector('video');
                   return v.currentTime>321.2 && v.currentTime<332 && !v.seeking && audioPresent() &&
                       v.textTracks[0]?.activeCues?.[0]?.text==='Late cue'"""
                    )
                )
                offset = max(a for a, b in storage.ranges if b - a > 60000)
                assert offset > 32 * 1024 * 1024 and len(storage.ranges) < 100
                print(
                    name,
                    "PASS authenticated forward seek offset",
                    offset,
                    "audio and late cue, reads",
                    len(storage.ranges),
                )
                d.switch_to.default_content()
                stage = "back seek"
                js("document.querySelector('video').currentTime=2")
                enter()
                wait(
                    lambda: js(
                        """const v=document.querySelector('video');
                   return 2.15<v.currentTime && v.currentTime<7 && !v.seeking && audioPresent() &&
                       v.textTracks[0]?.activeCues?.[0]?.text==='First cue'"""
                    )
                )
                d.switch_to.default_content()
                print(name, "PASS backward seek and first cue")
                stage = "continuous playback"
                enter()
                WebDriverWait(d, 45, poll_frequency=0.5).until(
                    lambda _: js(
                        """const v=document.querySelector('video');
                 return !v.paused && v.currentTime>26 && v.buffered.length && v.buffered.start(0)>0 && audioPresent()"""
                    )
                )
                print(
                    name,
                    "PASS continuous playback and eviction, buffered seconds",
                    js(
                        """const v=document.querySelector('video');
                   return [v.buffered.start(0),v.buffered.end(v.buffered.length-1)]"""
                    ),
                )
                d.switch_to.default_content()
            d.switch_to.window(vault)
            assert not el("movie").is_displayed()
            if saved:
                wait(lambda: ident in el("saved").text)
                assert not el("movie").is_displayed()
                assert js(
                    """const api=globalThis.browser??chrome;
                    return api.storage.local.get(null).then(data=>!Array.from(arguments).some(x=>JSON.stringify(data).includes(x)))""",
                    *saved,
                )
            el("lock").click()
            d.switch_to.window(web)
            wait(lambda: not placed())
            assert position() == original
            print(name, "PASS Lock returned original video")
            if saved:
                assert not requests["challenge"]
                print(
                    name, "PASS", issued, "same profile, sealed key, no issuer requests"
                )
                return current, original
            if revoke:
                stage = "grant revoked before next authorization"
                revoke()
                time.sleep(0.5)
                before = storage.reads
                d.switch_to.window(vault)
                el("pass").send_keys(secret)
                el("unlock").click()
                wait(lambda: "Access denied" in el("status").text)
                d.switch_to.window(web)
                assert (
                    d.current_url == current and not placed() and position() == original
                )
                assert before == storage.reads and js(
                    "return !document.querySelector('video').paused"
                )
                print(
                    name,
                    "PASS revoked next authorization, zero added reads, carrier still playing",
                )
        except Exception as exc:
            import traceback

            print(
                "FAIL",
                name,
                issued,
                stage,
                type(exc).__name__,
                [f.lineno for f in traceback.extract_tb(exc.__traceback__)],
                "reads",
                storage.reads,
                "issue",
                requests["issue"],
            )
            try:
                d.switch_to.window(web)
                print(
                    "Host state",
                    js(
                        """const v=document.querySelector('video');return [v?.currentTime,v?.duration,v?.style.opacity,frames.length,location.hash.split('?')[0].slice(0,18)]"""
                    ),
                )
                d.switch_to.window(vault)
                print("Vault", el("status").text[:120])
            except Exception:
                pass
            raise RuntimeError(stage) from None


def run(root, names, large, ordinary=False, restart=False):
    path, ident, key = publish(root, 360 if large else 18)
    test = Server(("127.0.0.1", 0), root / "objects", secrets.token_bytes(32), WATCH)

    class Meter(Storage):
        def do_GET(self):
            interval = self.headers.get("Range", "").removeprefix("bytes=").split("-")
            if len(interval) == 2 and all(x.isdecimal() for x in interval):
                test.ranges.append(tuple(map(int, interval)))
            return super().do_GET()

    test.ranges = []
    test.largeMovie = large
    test.bytes = (root / "original.mp4").stat().st_size
    test.RequestHandlerClass = Meter
    test.reads = 0
    test.seeking = test.large = False
    with (
        running(test) as store,
        service(root) as (issuer, requests),
        jellyfin(
            os.environ["VEIL_JELLY"],
            root,
            None,
            carrier=(root / "original.mp4" if ordinary else path),
        ) as stock,
    ):
        print(
            "Stock Jellyfin Web",
            stock[0],
            (
                "ordinary negative, unrelated owner binding"
                if ordinary
                else "unmarked direct play. Owner-published item binding."
            ),
        )

        def owner(op, **kwargs):
            return execute(issuer, op, {"issuer": issuer.issuer, **kwargs})

        owner(
            "asset", name="Synthetic", key=key, link=watch_link(store, test.key, ident)
        )
        ext = root / "extension"
        mapping = [
            binding(
                JELLYFIN, secrets.token_hex(16) if ordinary else stock[2], ident, path
            )
        ]
        build(ext, store, [issuer.issuer], [(JELLYFIN, JELLYFIN)], mapping)
        for name in names:
            requests.clear()
            if restart:
                saved = (
                    secrets.token_urlsafe(24),
                    watch_link(store, test.key, ident),
                    key,
                )
                ref = trial(
                    name,
                    root,
                    stock,
                    "save",
                    ext,
                    key,
                    ident,
                    test,
                    requests,
                    saved=saved,
                )
                trial(
                    name,
                    root,
                    stock,
                    "restart",
                    ext,
                    key,
                    ident,
                    test,
                    requests,
                    ref,
                    saved=saved,
                )
                continue
            grant = owner("grant", name="Synthetic " + name, asset=ident)["id"]

            def invite():
                _, origin, token = owner("invite", id=grant)["invite"].split(" ")
                return "veil://grant/v1#" + quote(origin, safe="") + "!" + token

            if ordinary:
                trial(
                    name, root, stock, "ordinary", ext, invite(), ident, test, requests
                )
                continue
            ref = trial(name, root, stock, "without", ext, None, ident, test, requests)
            trial(
                name,
                root,
                stock,
                "with",
                ext,
                invite(),
                ident,
                test,
                requests,
                ref,
                lambda: owner("revoke", id=grant),
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("names", nargs="*", default=["chrome", "firefox"])
    parser.add_argument("--large", action="store_true")
    parser.add_argument(
        "--ordinary",
        action="store_true",
        help="Ordinary stock Play against an unrelated declaration with an enrolled device",
    )
    parser.add_argument(
        "--restart",
        action="store_true",
        help="Remember a manual key, restart and unlock",
    )
    args = parser.parse_args()
    if args.restart and args.ordinary:
        parser.error("Choose one stock test at a time.")
    with tempfile.TemporaryDirectory(prefix="veil-stock-") as tmp:
        run(Path(tmp).resolve(), args.names, args.large, args.ordinary, args.restart)
