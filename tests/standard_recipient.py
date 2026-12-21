"""Fresh-profile WebDriver checks for a deployment-independent, permissioned package."""

import hashlib
import os
import secrets
import shutil
import subprocess
import time
from contextlib import contextmanager
from urllib.parse import urlsplit

from selenium import webdriver
from selenium.webdriver.chrome.service import Service as Chrome
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.firefox.service import Service as Firefox
from selenium.webdriver.support.ui import WebDriverWait


def trusted(directory, ca):
    if (directory / "cert9.db").is_file():
        return  # Restart of the same temporary test profile.
    directory.mkdir(parents=True)
    for args in (
        ["-N", "--empty-password"],
        ["-A", "-n", "VEIL local test", "-t", "C,,", "-i", str(ca)],
    ):
        subprocess.run(["certutil", "-d", "sql:" + str(directory), *args], check=True)


@contextmanager
def client(name, binary, packages, root, ca):
    profile = root / "user"
    if name == "chrome":
        assert os.environ.get("VEIL_DISPOSABLE_XVFB") == "1"
        options = webdriver.ChromeOptions()
        options.binary_location = str(binary)
        ext = packages / "chrome"
        home = root / "chrome-home"
        for directory in (".pki", ".local/share/pki"):
            trusted(home / directory / "nssdb", ca)
        for flag in [
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-background-networking",
            "--user-data-dir=" + str(profile),
            "--load-extension=" + str(ext),
            "--disable-extensions-except=" + str(ext),
            "--window-size=1360,940",
        ]:
            options.add_argument(flag)
        options.add_experimental_option(
            "prefs",
            {
                "credentials_enable_service": False,
                "profile.password_manager_enabled": False,
            },
        )
        service = Chrome(
            executable_path=shutil.which("chromedriver"),
            env={**os.environ, "HOME": str(home)},
        )
        driver = webdriver.Chrome(options=options, service=service)
    else:
        trusted(profile, ca)
        options = webdriver.FirefoxOptions()
        options.binary_location = str(binary)
        options.accept_insecure_certs = False
        for flag in ["-headless", "-profile", str(profile)]:
            options.add_argument(flag)
        options.set_preference("signon.rememberSignons", False)
        service = Firefox(
            executable_path=shutil.which("geckodriver"),
            service_args=["--allow-system-access"],
        )
        driver = webdriver.Firefox(options=options, service=service)
    try:
        d = driver
        print("Client", name, d.capabilities["browserVersion"], flush=True)
        assert d.capabilities["acceptInsecureCerts"] is False
        if name == "chrome":
            assert not any(
                "ignore-certificate" in f
                or f in ("--no-sandbox", "--disable-web-security")
                for f in d.execute_cdp_cmd("Browser.getBrowserCommandLine", {})[
                    "arguments"
                ]
            )
            web = d.current_window_handle
            d.switch_to.new_window("tab")
            ident = (
                hashlib.sha256(os.fsencode(ext))
                .hexdigest()[:32]
                .translate(str.maketrans("0123456789abcdef", "abcdefghijklmnop"))
            )
            d.get("chrome-extension://" + ident + "/player.html")
            vault = d.current_window_handle
        else:
            d.install_addon(str(next(packages.glob("*.xpi"))), temporary=True)

            def welcome(driver):
                for handle in driver.window_handles:
                    driver.switch_to.window(handle)
                    if driver.current_url.startswith(
                        "moz-extension://"
                    ) and driver.current_url.endswith("/player.html"):
                        return handle

            vault = WebDriverWait(d, 15).until(welcome)
            d.switch_to.new_window("tab")
            web = d.current_window_handle
            d.switch_to.window(vault)
        WebDriverWait(d, 15).until(
            lambda x: x.find_element(By.ID, "unlock").is_displayed()
        )
        yield d, web, vault
    finally:
        driver.quit()


def approve(d, name, *, allow=True):
    # Exercise the native permission prompt only in this disposable test profile.
    if name == "firefox":
        with d.context("chrome"):
            button = WebDriverWait(d, 10).until(
                lambda x: x.execute_script("""
              const n=document.querySelector('#addon-webext-permissions-notification')
              return n?.getClientRects().length && !n.button.disabled ? n.button : null
            """)
            )
            time.sleep(1)
            if allow:
                d.execute_script("arguments[0].click()", button)
            else:
                d.execute_script(
                    "document.querySelector('#addon-webext-permissions-notification').secondaryButton.click()"
                )
    else:
        assert os.environ.get("VEIL_DISPOSABLE_XVFB") == "1" and os.environ.get(
            "DISPLAY"
        )
        time.sleep(1.5)
        subprocess.run(
            ["xdotool", "key", *(["Tab", "Return"] if allow else ["Escape"])],
            check=True,
        )


ALL_SITES = {"https://*/*", "http://*/*"}


def hosts(d):
    return set(
        d.execute_script(
            "return (globalThis.browser??chrome).permissions.getAll().then(p=>p.origins)"
        )
    )


def accept(d, name, entry, first, password):
    el = lambda key: d.find_element(By.ID, key)
    legacy = (
        d.execute_script(
            "return (globalThis.browser??chrome).runtime.getManifest().version"
        )
        == "0.4.0"
    )
    if first:
        assert hosts(d) == (set() if legacy else ALL_SITES)
        el("pass").send_keys(password)
        el("confirm").send_keys(password)
    start = hosts(d)
    el("deviceInvite").send_keys(entry["code"])
    assert el("deviceJoin").is_enabled() and entry["issuer"] in el("deviceJoin").text
    assert all(entry[k] in el("deviceNote").text for k in ("issuer", "store", "origin"))
    assert hosts(d) == start
    el("deviceJoin").click()
    if legacy:
        approve(d, name)
    try:
        WebDriverWait(d, 25).until(lambda _: "Grant saved" in el("deviceNote").text)
    except Exception:
        print("Enrollment status", el("deviceNote").text[:95], flush=True)
        raise
    assert not el("deviceInvite").get_property("value")
    assert entry["code"] not in d.page_source
    actual = hosts(d)
    expected = {
        "https://" + urlsplit(entry[k]).hostname + "/*"
        for k in ("issuer", "store", "origin")
    }
    assert actual == (start | expected if legacy else ALL_SITES)
    print(
        name,
        "PASS explicit trust and expected browser access",
        flush=True,
    )


def verify(name, binary, packages, root, ca, entries, action, previous=None):
    password = secrets.token_urlsafe(22)
    refs = {}

    def check(build, mode):
        profile_check(
            name, binary, build, root, ca, entries, action, password, refs, mode
        )

    check(packages, "clean")
    if previous is None:
        check(packages, "recipient")
        return

    # Only the disposable copy ever changes. Chrome derives an unpacked
    # extension's identity from its absolute path. Firefox uses the Gecko ID.
    if name == "chrome":
        live = root / "installed"
        shutil.copytree(previous / "chrome", live / "chrome")
        check(live, "before")
        (live / "chrome").rename(live / "prior")
        shutil.copytree(packages / "chrome", live / "chrome")
        check(live, "after")
    else:
        check(previous, "before")
        check(packages, "after")


def profile_check(
    name, binary, packages, root, ca, entries, action, password, refs, mode
):
    profile = root / ("clean" if mode == "clean" else "recipient")
    with client(name, binary, packages, profile, ca) as (d, web, vault):
        handles = set(d.window_handles)
        js = d.execute_script
        el = lambda key: d.find_element(By.ID, key)
        wait = lambda fn: WebDriverWait(d, 25, poll_frequency=0.2).until(lambda _: fn())
        version = js(
            "return (globalThis.browser??chrome).runtime.getManifest().version"
        )
        assert version == ("0.4.0" if mode == "before" else "0.5.5")
        initial = set() if mode == "before" else ALL_SITES
        actual = hosts(d)
        if mode != "after":
            assert actual == initial
        else:
            # Firefox may retain previous optional origins alongside the new required access.
            legacy_hosts = {
                "https://" + urlsplit(entry[k]).hostname + "/*"
                for entry in entries
                for k in ("issuer", "store", "origin")
            }
            assert ALL_SITES <= actual <= ALL_SITES | legacy_hosts
            assert all(
                v.get("enroll") == 1 and not v.get("issue") for v in action("stats")
            )
            assert not el("confirm").is_displayed()
        if mode in ("recipient", "before"):
            before = action("stats")
            for rejected in (
                "veil://grant/v1#https%3A%2F%2Fevil.example!" + "x" * 43,
                "veil://grant/v2#bad!" + "y" * 43,
            ):
                el("deviceInvite").send_keys(rejected)
                assert not el("deviceJoin").is_enabled()
                el("deviceInvite").clear()
            assert before == action("stats") and hosts(d) == initial
            if mode == "before":
                el("deviceInvite").send_keys(entries[0]["code"])
                assert el("deviceJoin").is_enabled() and action("stats") == before
                el("deviceJoin").click()
                approve(d, name, allow=False)
                wait(lambda: "Permission declined" in el("deviceNote").text)
                assert action("stats") == before and not hosts(d)
                print(
                    name,
                    "PASS declining browser access made no request and retained invite",
                    flush=True,
                )
            for i, entry in enumerate(entries):
                accept(d, name, entry, i == 0, password)
                after = action("stats")
                assert after[i].get("enroll") == 1 and not after[i].get("libraries")
                assert after[1 - i] == before[1 - i]
                before = after
            # Verify that the first deployment plays even with the second selected.
            assert len(d.find_elements(By.CSS_SELECTOR, "#deviceChoice option")) == 2
            assert entries[1]["issuer"] in js(
                "return document.querySelector('#deviceChoice').selectedOptions[0].text"
            )
            el("lock").click()
            if mode == "before":
                print(name, "Two grants saved in 0.4.0 before upgrade", flush=True)
                return
            d.refresh()
        if mode != "clean":
            wait(lambda: el("unlock").is_displayed())
            el("pass").send_keys(password)
            el("unlock").click()
            wait(lambda: el("lock").is_displayed())
            wait(
                lambda: (
                    len(d.find_elements(By.CSS_SELECTOR, "#deviceChoice option")) == 2
                )
            )
            js(
                "const s=document.querySelector('#deviceChoice');s.selectedIndex=[...s.options].findIndex(o=>o.text.includes(arguments[0]));s.dispatchEvent(new Event('change'))",
                entries[1]["issuer"],
            )

        def visible(selector):
            return next(
                (
                    x
                    for x in d.find_elements(By.CSS_SELECTOR, selector)
                    if x.is_displayed()
                ),
                None,
            )

        def play(i, allowed, revoke=False):
            entry = entries[i]
            before = action("stats")
            origin = entry["origin"]
            d.switch_to.window(web)
            url = origin + "/web/index.html#!/details?id=" + entry["item"]
            d.get(url)
            assert js(
                "return isSecureContext && location.origin===arguments[0]", origin
            )
            wait(lambda: visible("input[type=text]") or visible(".btnPlay"))
            if visible("input[type=text]"):
                visible("input[type=text]").send_keys("local-test")
                wait(lambda: visible("input[type=password]")).send_keys(
                    entry["password"], Keys.ENTER
                )
                wait(lambda: not visible("input[type=password]"))
                d.get(url)
            wait(lambda: visible(".btnPlay")).click()
            if entry.get("late_start"):
                # Seek through the stock media control. Leave the carrier,
                # page, player events and owner publication unmodified.
                WebDriverWait(d, 10, poll_frequency=0.015).until(
                    lambda _: js("""const v=document.querySelector('video');
                        if (v?.videoWidth!==1920 || v.readyState<1 || !Number.isFinite(v.duration)) return false;
                        v.currentTime=.42;
                        return true;""")
                )
            wait(
                lambda: js(
                    r"""const v=document.querySelector('video');return v?.videoWidth===1920 &&
                    v.currentTime>arguments[0] && !v.paused && /^#\/?video(?:[?]|$)/.test(location.hash)""",
                    0.68 if entry.get("late_start") else 0.25,
                )
            )
            bounds = js(
                """const v=document.querySelector('video'),u=new URL(v.currentSrc),r=v.getBoundingClientRect();
                    return u.origin===location.origin && u.pathname.toLowerCase().replaceAll('-','').startsWith('/videos/'+arguments[0]+'/stream')
                    && !v.mediaKeys && !v.srcObject && !v.hasAttribute('data-veil-id') && [r.x,r.y,r.width,r.height]""",
                entry["item"].lower().replace("-", ""),
            )
            assert (
                bounds
                and origin
                == urlsplit(d.current_url).scheme
                + "://"
                + urlsplit(d.current_url).netloc
            )
            if mode == "clean":
                refs[i] = (d.current_url, bounds)
            assert refs[i] == (d.current_url, bounds)
            if allowed:
                try:
                    wait(
                        lambda: js(
                            "const v=document.querySelector('video');return ['0','1'].includes(v.style.opacity)&&v.nextElementSibling?.style.pointerEvents==='none'"
                        )
                    )
                except Exception:
                    print("Aggregate counts", action("stats"), flush=True)
                    d.switch_to.window(vault)
                    print("Player status", el("status").text[:95], flush=True)
                    raise
                assert set(d.window_handles) == handles
                assert js(
                    """const v=document.querySelector('video'),s=v.nextElementSibling,r=s.getBoundingClientRect();
                        let readable=false;try{readable=!!frames[0].document}catch{}
                        return !readable && !s.shadowRoot && !document.querySelector('iframe') &&
                        [r.x,r.y,r.width,r.height].every((x,i)=>Math.abs(x-arguments[0][i])<.5)""",
                    bounds,
                )
                assert all(
                    t not in d.page_source
                    for t in [
                        password,
                        "ODRK2.",
                        "#odrm=",
                        "blob:",
                        *(
                            e[k]
                            for e in entries
                            for k in ("issuer", "store", "asset", "code")
                        ),
                    ]
                )

                def frame():
                    if name == "chrome":
                        host = d.find_element(By.CSS_SELECTOR, "video + div")
                        d.switch_to.frame(
                            host.shadow_root.find_element(By.CSS_SELECTOR, "iframe")
                        )
                    else:
                        d.switch_to.frame(0)

                frame()
                wait(
                    lambda: (
                        el("start").is_displayed()
                        or js(
                            "const v=document.querySelector('video');return v&&!v.paused&&v.currentTime>.1"
                        )
                    )
                )
                if el("start").is_displayed():
                    print(name, "browser required in-place Play", flush=True)
                    el("start").click()
                wait(
                    lambda: js(
                        "const v=document.querySelector('video');return !v.paused && !v.muted && v.currentTime>.5"
                    )
                )
                d.switch_to.default_content()
                js("document.querySelector('video').currentTime=10")
                frame()
                js("""const v=document.querySelector('video'),ctx=new AudioContext(),m=ctx.createAnalyser();
                      ctx.createMediaElementSource(v).connect(m);m.connect(ctx.destination);ctx.resume();
                      window.tone=()=>{const a=new Float32Array(m.fftSize);m.getFloatTimeDomainData(a);return a.some(x=>Math.abs(x)>.002)}""")
                wait(
                    lambda: js(
                        """const v=document.querySelector('video');return location.protocol.endsWith('-extension:') &&
                      v.videoWidth===640 && !v.paused && v.currentTime>10.1 && v.currentTime<17 && !v.muted && tone() &&
                      (arguments[0] ? v.textTracks[0]?.activeCues?.[0]?.text==='Second cue' : v.textTracks.length===0)""",
                        entry["captions"],
                    )
                )
                if entry.get("large"):
                    # This deployment serves the encrypted object by authenticated
                    # ranges. The native carrier remains in stock Jellyfin.
                    startup = action("ranges")
                    assert startup and None not in startup
                    requested = sum(b - a + 1 for a, b in startup)
                    assert 0 < requested < 32 * 1024**2
                    for target, cue in [(321, "Late cue"), (2, "First cue")]:
                        d.switch_to.default_content()
                        js(
                            "document.querySelector('video').currentTime=arguments[0]",
                            target,
                        )
                        frame()
                        wait(
                            lambda: js(
                                """const v=document.querySelector('video');
                            return v.currentTime>arguments[0]+.15 && v.currentTime<arguments[0]+4 &&
                                !v.seeking && !v.paused && tone() &&
                                v.textTracks[0]?.activeCues?.[0]?.text===arguments[1]""",
                                target,
                                cue,
                            )
                        )
                        if target == 321:
                            seek = action("ranges")[len(startup) :]
                            assert seek and None not in seek
                            offset = max(a for a, b in seek if b - a > 60000)
                            assert offset > 32 * 1024**2 and len(seek) < 100
                            print(
                                name,
                                "PASS authenticated seek to 321s, offset",
                                offset,
                                "range requests",
                                len(seek),
                                "startup bytes",
                                requested,
                                flush=True,
                            )
                    WebDriverWait(d, 55, poll_frequency=0.5).until(
                        lambda _: js("""
                        const v=document.querySelector('video');
                        return !v.paused && v.currentTime>28 && v.buffered.length &&
                            v.buffered.start(0)>0 && tone()""")
                    )
                    print(
                        name,
                        "PASS backward seek, captions, decoded audio and buffer eviction",
                        flush=True,
                    )
                if revoke:
                    action("revoke" + str(i))
                    js(
                        "const v=document.querySelector('video');v.currentTime=20;v.play()"
                    )
                    wait(
                        lambda: js(
                            "const v=document.querySelector('video');return !v.paused && v.currentTime>20.1 && tone()"
                        )
                    )
                    print(
                        name,
                        "PASS active playback after owner revocation",
                        flush=True,
                    )
                d.switch_to.default_content()
                after = action("stats")
                assert (
                    after[i]["issue"] == before[i].get("issue", 0) + 1
                    and after[i]["reads"] > before[i]["reads"]
                )
            else:
                if mode != "clean":
                    # Wait for the real denial before asserting there were no reads.
                    try:
                        wait(
                            lambda: (
                                action("stats")[i]["challenge"] > before[i]["challenge"]
                            )
                        )
                    except Exception:
                        print(
                            "Revocation counters", before, action("stats"), flush=True
                        )
                        print(
                            "Native video",
                            js(
                                "const v=document.querySelector('video');return [!!v,v?.readyState,v?.currentTime,v?.paused,document.hidden,frames.length]"
                            ),
                            flush=True,
                        )
                        d.switch_to.window(vault)
                        print(
                            "Player status",
                            el("status").text[:95],
                            el("stop").is_displayed(),
                            flush=True,
                        )
                        raise
                time.sleep(2.5)
                assert js(
                    "const v=document.querySelector('video');return !v.paused && v.currentTime>1 && !frames.length && !v.style.opacity && v.videoWidth===1920"
                )
                after = action("stats")
                if mode == "clean":
                    assert before == after
                else:
                    assert (
                        after[i]["challenge"] > before[i]["challenge"]
                        and after[i]["issue"] == before[i]["issue"]
                        and after[i]["reads"] == before[i]["reads"]
                    )
            assert d.current_url == refs[i][0]
            assert after[1 - i] == before[1 - i], "Cross-owner disclosure"
            print(
                name,
                mode,
                "owner",
                i + 1,
                "restored" if allowed else "native",
                bounds,
                "encrypted reads",
                after[i]["reads"] - before[i]["reads"],
                flush=True,
            )
            d.get("about:blank")
            d.switch_to.window(vault)
            if allowed:
                wait(lambda: not el("stop").is_displayed())
            elif mode == "clean" and entry.get("late_start"):
                assert "first group is missing" in el("object").text
                assert "Play from the beginning" in el("status").text
                print(
                    name,
                    "PASS late start, format-only notice and no authorization",
                    flush=True,
                )

        if mode == "clean":
            play(0, False)
            play(1, False)
        else:
            for i in range(2):
                play(i, True, True)
                for _ in range(2 if entries[i].get("late_start") else 1):
                    play(i, False)
            if mode == "after":
                assert all(
                    v.get("enroll") == 1 and v["issue"] == 1 for v in action("stats")
                )
                print(name, "PASS 0.4.0 to 0.5.5 with no new enrollment", flush=True)
            for i in range(2):
                el("deviceForget").click()
                wait(lambda: d.switch_to.alert).accept()
                wait(
                    lambda i=i: (
                        len(
                            d.find_elements(
                                By.CSS_SELECTOR, "#deviceChoice option:not([value=''])"
                            )
                        )
                        == 1 - i
                    )
                )
                assert hosts(d) == actual
            assert js(
                "return (globalThis.browser??chrome).storage.local.get(null).then(t=>!Object.keys(t.directItems).length && !Object.keys(t.enabled||{}).length)"
            )
            print(
                name,
                "PASS no cross-owner requests, fresh playback denied, devices removed",
                flush=True,
            )
