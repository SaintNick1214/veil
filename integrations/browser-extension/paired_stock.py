"""Synthetic two-library check. No personal sessions, media or real server."""

import argparse
from contextlib import ExitStack
import hashlib
import os
from pathlib import Path
import secrets
import socket
import tempfile
import time
from urllib.parse import quote
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from stock_surface import (
    publish,
    watch_link,
    binding,
    browser,
    open_player,
    Server,
    WATCH,
    Storage,
    running,
    service,
    jellyfin,
    execute,
    build,
)


def loopback():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def exercise(
    name, ext, root, stock, storage, requests, ident, link, unpair, revoke, *, key=None
):
    token = link.split("!")[-1]
    # The ODRK fixture has captions. The Admin upload has one video track
    # with audio, and never exports a manual key to the test driver.
    captioned = key is not None
    key = key or "ODRK2."
    secret = secrets.token_urlsafe(22)
    executable = Path(os.environ["VEIL_CHROME" if name == "chrome" else "VEIL_FF"])
    refs = {}
    requests.clear()
    for mode in ["native", "recipient", "restart"]:
        profile = root / (name + ("-A" if mode == "native" else "-B"))
        with browser(name, executable, ext, profile, default_media=True) as (
            d,
            extension,
        ):
            web, vault = open_player(d, extension)
            handles = set(d.window_handles)
            js = d.execute_script

            def wait(check):
                return WebDriverWait(d, 20, poll_frequency=0.15).until(
                    lambda _: check()
                )

            def el(key):
                return d.find_element(By.ID, key)

            def visible(selector):
                return next(
                    (
                        x
                        for x in d.find_elements(By.CSS_SELECTOR, selector)
                        if x.is_displayed()
                    ),
                    None,
                )

            def slot():
                return js(
                    "const v=document.querySelector('video');return ['0','1'].includes(v?.style.opacity) && v.nextElementSibling?.style.pointerEvents==='none'"
                )

            def watch(index, expected, *, revoke_active=False):
                origin, version, password, item = stock[index]
                before = storage.reads, requests.copy()
                d.switch_to.window(web)
                details = origin + "/web/index.html#!/details?id=" + item
                d.get(details)
                wait(lambda: visible("input[type=text]") or visible(".btnPlay"))
                if visible("input[type=text]"):
                    visible("input[type=text]").send_keys("local-test")
                    wait(lambda: visible("input[type=password]")).send_keys(
                        password, Keys.ENTER
                    )
                    wait(lambda: not visible("input[type=password]"))
                    d.get(details)
                wait(lambda: visible(".btnPlay"))
                assert "[VEIL:" not in d.page_source and ident not in d.page_source
                wait(lambda: visible(".btnPlay")).click()
                wait(
                    lambda: js(
                        "const v=document.querySelector('video');return v?.videoWidth===1920 && !v.paused && v.currentTime>.3"
                    )
                )
                bounds = js(
                    """const v=document.querySelector('video'),p=new URL(v.currentSrc),b=v.getBoundingClientRect();
                  return p.origin===location.origin && p.pathname.toLowerCase().replaceAll('-','').startsWith('/videos/'+arguments[0]+'/stream') &&
                    !v.mediaKeys && !v.srcObject && !v.hasAttribute('data-veil-id') &&
                    [b.x,b.y,b.width,b.height]""",
                    item.replace("-", "").lower(),
                )
                assert bounds
                if mode == "native":
                    refs[index] = (d.current_url, bounds)
                assert (d.current_url, bounds) == refs[index]
                if expected == "yes":
                    wait(slot)
                    assert js(
                        """const v=document.querySelector('video'),w=v.nextElementSibling,b=w.getBoundingClientRect();
                      let readable=false;try{readable=!!frames[0].document}catch{}
                      return !readable && !w.shadowRoot && !document.querySelector('iframe') && [b.x,b.y,b.width,b.height].every((x,i)=>Math.abs(x-arguments[0][i])<.5)""",
                        bounds,
                    )
                    assert all(
                        s not in d.page_source
                        for s in (key, token, secret, ident, "#odrm=", "blob:")
                    )
                    assert (
                        requests["issue"] == before[1]["issue"] + 1
                        and storage.reads > before[0]
                    )
                    assert set(d.window_handles) == handles

                    def enter():
                        if name == "chrome":
                            frame = d.find_element(
                                By.CSS_SELECTOR, "video + div"
                            ).shadow_root.find_element(By.CSS_SELECTOR, "iframe")
                            d.switch_to.frame(frame)
                        else:
                            d.switch_to.frame(0)

                    enter()
                    wait(
                        lambda: (
                            el("start").is_displayed()
                            or js(
                                "const v=document.querySelector('video'); return !v.paused && v.currentTime>.1"
                            )
                        )
                    )
                    if el("start").is_displayed():
                        el("start").click()
                        print(
                            name,
                            "library",
                            index + 1,
                            "browser required in-place Play",
                            flush=True,
                        )
                    else:
                        print(
                            name,
                            "library",
                            index + 1,
                            "started automatically after stock Play",
                            flush=True,
                        )
                    wait(
                        lambda: js(
                            "const v=document.querySelector('video');return !v.paused && !v.muted && v.currentTime>.6"
                        )
                    )
                    d.switch_to.default_content()
                    wait(lambda: js("return !document.querySelector('video').paused"))
                    js("document.querySelector('video').currentTime=10")
                    enter()
                    js(
                        """const v=document.querySelector('video'),ac=new AudioContext(),meter=ac.createAnalyser();
                      ac.createMediaElementSource(v).connect(meter);meter.connect(ac.destination);ac.resume();
                      window.hasAudio=()=>{const a=new Float32Array(meter.fftSize);meter.getFloatTimeDomainData(a);
                         return a.some(x=>Math.abs(x)>.002)}"""
                    )
                    wait(
                        lambda: js(
                            """const v=document.querySelector('video');return location.protocol.endsWith('-extension:') &&
                     v.videoWidth===640 && !v.paused && v.currentTime>10.1 && v.currentTime<17 && v.volume>0 && !v.muted &&
                     hasAudio() && (arguments[0] ? v.textTracks[0]?.activeCues?.[0]?.text==='Second cue' : v.textTracks.length===0)""",
                            captioned,
                        )
                    )
                    if revoke_active:
                        revoke()
                        js(
                            "const v=document.querySelector('video');v.currentTime=20;v.play()"
                        )
                        wait(
                            lambda: js("""
                            const v=document.querySelector('video')
                            return !v.paused && v.currentTime>20.1 && hasAudio()
                        """)
                        )
                        print(
                            name,
                            "PASS active playback, seek and audio after revoke",
                            flush=True,
                        )
                    d.switch_to.default_content()
                    assert d.current_url == refs[index][0] and slot()
                else:
                    time.sleep(1.6)
                    assert (
                        not slot()
                        and storage.reads == before[0]
                        and js(
                            """const v=document.querySelector('video');
                      return !v.paused && v.currentTime>1 && !frames.length && !v.style.opacity && v.videoWidth===1920"""
                        )
                    )
                    if expected in ("native", "locked", "forgotten"):
                        assert requests == before[1]
                    if expected == "revoked":
                        assert (
                            requests["challenge"] > before[1]["challenge"]
                            and requests["issue"] == before[1]["issue"]
                        )
                    if expected == "unpaired":
                        assert requests["issue"] == before[1]["issue"] + 1
                print(
                    name,
                    mode,
                    "PASS library",
                    index + 1,
                    "view",
                    expected,
                    bounds,
                    "reads",
                    storage.reads - before[0],
                    flush=True,
                )
                d.get("about:blank")
                time.sleep(0.55)
                d.switch_to.window(vault)

            stage = "enrollment"
            try:
                if mode == "native":
                    for i in range(2):
                        stage = "native " + str(i)
                        watch(i, "native")
                    continue
                if mode == "recipient":
                    el("pass").send_keys(secret)
                    el("confirm").send_keys(secret)
                    el("deviceInvite").send_keys(link)
                    wait(
                        lambda: (
                            el("deviceJoin").is_enabled()
                            and all(x[0] in el("deviceNote").text for x in stock)
                        )
                    )
                    el("deviceJoin").click()
                    wait(lambda: "Grant saved" in el("deviceNote").text)
                    assert requests["enroll"] == requests["libraries"] == 1
                    print(
                        name,
                        "PASS one invite and one Accept, two exact origins enabled, no site setup",
                    )
                else:
                    stage = "locked"
                    assert not el("confirm").is_displayed()
                    watch(1, "locked")
                    el("pass").send_keys(secret)
                    el("unlock").click()
                    wait(lambda: el("lock").is_displayed())
                assert js(
                    """const api=globalThis.browser??chrome;
                    return api.storage.local.get(null).then(x=>Object.keys(x.enabled||{}).length===2 &&
                    Object.keys(x.directItems||{}).length===2 && !Array.from(arguments).some(t=>JSON.stringify(x).includes(t)))""",
                    secret,
                    token,
                    key,
                )
                for i in range(2):
                    stage = "authorized " + str(i)
                    watch(i, "yes")
                if mode == "restart":
                    stage = "unpair"
                    unpair()
                    watch(0, "unpaired")
                    stage = "revoke"
                    watch(1, "yes", revoke_active=True)
                    watch(1, "revoked")
                    stage = "forget"
                    el("deviceForget").click()
                    WebDriverWait(d, 8).until(EC.alert_is_present()).accept()
                    wait(lambda: "forgotten" in el("deviceNote").text)
                    assert js(
                        "const api=globalThis.browser??chrome;return api.storage.local.get(null).then(x=>!Object.keys(x.directItems).length&&!Object.keys(x.enabled).length)"
                    )
                    watch(1, "forgotten")
                    assert requests["enroll"] == 1
            except Exception as e:
                import traceback

                print(
                    "FAIL",
                    name,
                    mode,
                    stage,
                    type(e).__name__,
                    [f.lineno for f in traceback.extract_tb(e.__traceback__)],
                    dict(requests),
                )
                try:
                    d.switch_to.window(web)
                    print(
                        "Media state",
                        js(
                            "const v=document.querySelector('video');return [v?.currentTime,v?.style.opacity,frames.length,v?.nextElementSibling?.style.pointerEvents]"
                        ),
                    )
                    d.switch_to.window(vault)
                    print(
                        "Vault",
                        el("status").text[:110],
                        "note",
                        el("deviceNote").text[:100],
                    )
                except Exception:
                    pass
                raise RuntimeError(stage) from None


def libraries(root, ctx, ext, ident, presentation):
    stock = []
    for n in range(2):
        site = root / str(n)
        site.mkdir()
        port = loopback()
        endpoint = "http://127.0.0.1:" + str(port)
        details = ctx.enter_context(
            jellyfin(
                os.environ["VEIL_JELLY"],
                site,
                None,
                carrier=presentation,
                port=port,
            )
        )
        stock.append((endpoint, *details))
        print(
            "Stock Web",
            details[0],
            endpoint,
            "independent data and library",
            n + 1,
            flush=True,
        )
    assert stock[0][3] != stock[1][3] and stock[0][0] != stock[1][0]
    assert all(s[0] not in (ext / "chrome" / "origins.js").read_text() for s in stock)
    rows = [binding(s[0], s[3], ident, presentation) for s in stock]
    return stock, rows


def main(args):
    with tempfile.TemporaryDirectory(prefix="veil-paired-") as tmp, ExitStack() as ctx:
        root = Path(tmp).resolve()
        presentation, ident, key = publish(root, 35)
        storage = Server(
            ("127.0.0.1", (28911 if args.isolated else 8911) if args.packages else 0),
            root / "objects",
            secrets.token_bytes(32),
            WATCH,
        )
        storage.RequestHandlerClass = Storage
        storage.seeking = storage.large = False
        storage.reads = 0
        store = ctx.enter_context(running(storage))
        issuer, requests = ctx.enter_context(
            service(root, (28912 if args.isolated else 8912) if args.packages else 0)
        )

        def owner(op, **kw):
            return execute(issuer, op, {"issuer": issuer.issuer, **kw})

        ext = args.packages.resolve() if args.packages else root / "extension"
        if not args.packages:
            build(ext, store, [issuer.issuer], [(store, store)], issuer_pairings=True)
        packages = [*ext.glob("*.zip"), *ext.glob("*.xpi")]

        def hashes():
            return [hashlib.sha256(p.read_bytes()).hexdigest() for p in packages]

        original = hashes()
        assert len(original) == 2
        print("Packages before any library exists", original, flush=True)
        owner(
            "asset",
            name="Shared synthetic",
            key=key,
            link=watch_link(store, storage.key, ident),
        )
        stock, rows = libraries(root, ctx, ext, ident, presentation)
        pairids = [owner("pair", **row)["id"] for row in rows]
        for name in args.names:
            grant = owner("grant", name="One direct grant", asset=ident)["id"]
            _, origin, token = owner("invite", id=grant)["invite"].split(" ")
            assert origin == issuer.issuer
            link = "veil://grant/v1#" + quote(origin, safe="") + "!" + token
            exercise(
                name,
                ext,
                root,
                stock,
                storage,
                requests,
                ident,
                link,
                lambda: owner("unpair", id=pairids[0]),
                lambda: owner("revoke", id=grant),
                key=key,
            )
            pairids[0] = owner("pair", **rows[0])["id"]
        assert hashes() == original
        print("PASS same packages across two approved libraries and all clean profiles")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("names", nargs="*", default=["chrome", "firefox"])
    parser.add_argument("--packages", type=Path)
    parser.add_argument(
        "--isolated",
        action="store_true",
        help="Use ports 28911 and 28912 with the private paired package",
    )
    main(parser.parse_args())
