"""End-to-end creator, vault, recipient and Grid playback in disposable profiles."""
from __future__ import annotations

import argparse
import hashlib
import os
import secrets
import sys
import tempfile
from http.server import ThreadingHTTPServer
from pathlib import Path

from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "integrations/browser-extension")]
from browsers import browser
from byte_checks import running
from extension_ui import (
    Control, add_access, close_action, create_vault, extension_url,
    open_action, popup, select_row,
)
from local_export import check_carrier, synthetic, unwrap
from odrm.format import restore
from odrm.http import Handler
from selenium.webdriver.common.keys import Keys
from toolbar_browser import lock, unlock


def wait(driver, condition, timeout=30):
    return WebDriverWait(driver, timeout, poll_frequency=.10).until(lambda _: condition())


def panel(d, name, base):
    d.get(extension_url(d, base) + "notices.txt")
    open_action(d, name)


def launch(d, name, button):
    previous = d.current_window_handle
    Control(d, button).click()
    wait(d, lambda: len(d.window_handles) == 2)
    d.switch_to.window(next(h for h in d.window_handles if h != previous))
    wait(d, lambda: d.execute_script("return location.pathname==='/local.html' && !!document.querySelector('#vault-status[data-open]')"))
    assert d.current_url.startswith(("moz-extension://" if name == "firefox" else "chrome-extension://"))
    return previous


def choose(d, path):
    el = lambda key: d.find_element(By.ID, key)
    el("input").send_keys(str(path.resolve()))
    wait(d, lambda: el("start-job").is_enabled())
    assert not el("error").text
    assert path.name in el("filename").text


def submit(d, password, confirmation=None, *, error=False):
    el = lambda key: d.find_element(By.ID, key)
    el("password").send_keys(password)
    if confirmation is not None:
        el("again").send_keys(confirmation)
    el("start-job").click()
    wait(d, lambda: el("result").is_displayed() or el("error").is_displayed(), 90)
    assert not el("password").get_property("value") and not el("again").get_property("value")
    assert bool(el("error").text) == error, el("error").text
    if error:
        assert not el("result").is_displayed()
    else:
        assert el("result").is_displayed()


def storage(d, *values):
    # Only a boolean leaves the profile. No secrets in assertions or logs.
    assert d.execute_script("""
      const api=globalThis.browser??chrome, values=[...arguments];
      return Promise.all([api.storage.local.get(), api.storage.session.get(), api.storage.sync.get()]).then(parts=>{
        const serialized=JSON.stringify(parts);
        return parts[0].vault?.v===1 && !!parts[0].vault.box &&
          !values.some(value=>serialized.includes(value));
      })
    """, *values)


def export(d, name, source, vault_password, video_password, downloads, tmp):
    previous = launch(d, name, "encrypt-video")
    el = lambda key: d.find_element(By.ID, key)
    bad = tmp / "empty.mp4"
    bad.touch()
    el("input").send_keys(str(bad))
    wait(d, lambda: "nonempty" in el("error").text)
    choose(d, source)
    submit(d, video_password, secrets.token_urlsafe(20), error=True)
    assert "match" in el("error").text
    # Cancel on a real progress event, even on machines fast enough to
    # finish before WebDriver could send the next command.
    d.execute_script("""
      const p=document.getElementById('progress');
      const observe=new MutationObserver(()=>{
        if (p.value<29) return;
        observe.disconnect();
        document.getElementById('cancel-job').click();
      });
      observe.observe(p,{attributes:true,attributeFilter:['value']});
    """)
    el("password").send_keys(video_password)
    el("again").send_keys(video_password)
    el("start-job").click()
    wait(d, lambda: "Cancelled" in el("notice").text)
    assert not list(downloads.iterdir())
    assert not el("input").get_property("value")
    assert not el("password").get_property("value")
    assert not el("download-video").get_attribute("href")
    choose(d, source)
    submit(d, video_password, video_password)
    assert not list(downloads.iterdir())
    assert not d.execute_script("return performance.getEntriesByType('resource').some(r=>/^https?:/.test(r.name))")
    ident = el("video-id").text
    assert len(ident) == 32
    paths = []
    for key, ext in [("video", "mp4"), ("access", "veilkey"), ("object", "odrb")]:
        if key == "object":
            d.find_element(By.TAG_NAME, "summary").click()
        link = el("download-" + key)
        assert link.get_attribute("href").startswith("blob:")
        link.click()
        path = downloads / ("VEIL-" + ident + "." + ext)
        wait(d, lambda: path.exists() and path.stat().st_size > 0)
        paths.append(path)
    expected = unwrap(paths[1], video_password)
    assert expected.split(".")[1] == ident
    storage(d, expected, expected.split(".")[2], ident, vault_password, video_password, source.name)
    original = tmp / "check.mp4"
    test_key = tmp / "check.odrk"
    test_key.write_text(expected)
    test_key.chmod(0o600)
    restore(paths[2], test_key, original)
    assert original.read_bytes() == source.read_bytes()
    el("reset").click()
    assert not el("download-video").get_attribute("href") and not el("video-id").text
    d.close()
    d.switch_to.window(previous)
    open_action(d, name)
    assert popup(d, "return el('saved').childElementCount===1 && el('saved').textContent.includes('Created here')")
    print(name, "PASS picker, invalid input, mismatch, progress cancellation, three manual downloads and exact authenticated restore", flush=True)
    return paths, expected


def masked(d):
    assert popup(d, """
      return !el('revealed-key').value && !el('revealed-key').getClientRects().length &&
        !el('reveal-password').value && !el('revealed').textContent.includes('ODRK2.')
    """)


def reveal(d, password, expected):
    button = lambda key: Control(d, key)
    masked(d)
    button("reveal").click()
    assert button("reveal-password").get_property("type") == "password"
    button("reveal-password").fill(password)
    button("reveal-confirm").click()
    wait(d, lambda: button("revealed-key").is_displayed() or button("reveal-error").text)
    if expected is None:
        assert "vault password" in button("reveal-error").text
        masked(d)
        button("reveal-cancel").click()
        return
    assert popup(d, "return el('revealed-key').value===arguments[0] && !el('reveal-password').value", expected)


def confirmation(d, name, password, video_password, expected):
    select_row(d, "key")
    reveal(d, video_password, None)
    reveal(d, password, expected)
    wait(d, lambda: not Control(d, "revealed-key").is_displayed(), 23)
    masked(d)
    reveal(d, password, expected)
    close_action(d)
    open_action(d, name)
    select_row(d, "key")
    masked(d)
    reveal(d, password, expected)
    lock(d)
    masked(d)
    storage(d, expected, expected.split(".")[2], password, video_password)
    print(name, "PASS wrong password denied, exact reauthenticated key, real 15-second timeout, close and lock", flush=True)


def import_access(d, name, access, video_password, expected, tmp):
    previous = launch(d, name, "open-access")
    el = lambda key: d.find_element(By.ID, key)
    assert el("open-tab").get_attribute("aria-pressed") == "true"
    assert not el("again").is_displayed()
    choose(d, access)
    submit(d, secrets.token_urlsafe(20), error=True)
    assert "unlock access" in el("error").text
    broken = tmp / "damaged.veilkey"
    data = access.read_bytes()
    broken.write_bytes(data[:-1] + bytes([data[-1] ^ 1]))
    choose(d, broken)
    submit(d, video_password, error=True)
    choose(d, access)
    submit(d, video_password)
    assert el("video-id").text == expected.split(".")[1]
    el("reset").click()
    choose(d, access)
    submit(d, video_password)
    assert "Already saved" in el("done").text
    storage(d, expected, expected.split(".")[2], video_password)
    d.close()
    d.switch_to.window(previous)
    open_action(d, name)
    assert popup(d, "return el('saved').childElementCount===1")
    select_row(d, "key")
    assert not Control(d, "reveal").is_displayed()
    close_action(d)
    print(name, "PASS separate recipient, wrong password and damaged file denied, valid import, deduplication, no imported-key reveal", flush=True)


def playback(d, name, movie, width, rate, source, encrypted):
    # No hostname, metadata or storage route identifies this video.
    class Host(Handler):
        def do_GET(self):
            if self.path == "/movie.mp4":
                return self.file(movie, "video/mp4")
            if self.path != "/":
                return self.empty(404)
            data = b"""<!doctype html><meta charset="utf-8">
            <style>main{position:relative;margin:16px;width:640px;height:360px}
            video{display:block;width:100%;height:100%}</style>
            <main><video controls playsinline preload="auto" src="/movie.mp4"></video></main>
            <button id="go" onclick="document.querySelector('video').play()">Play</button>"""
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Host)
    with running(server) as site:
        server.watch = site
        control = d.current_window_handle
        d.switch_to.new_window("tab")
        d.get(site + "/")
        wait(d, lambda: d.execute_script("return document.querySelector('video').readyState>=2"))
        assert d.execute_script("return document.querySelector('video').videoWidth===1920 && !frames.length")
        # Headless software emulation can drop most 1080p frames at 30 fps.
        d.execute_script("document.querySelector('video').playbackRate=arguments[0]", rate)
        d.find_element(By.ID, "go").click()
        try:
            wait(d, lambda: d.execute_script("return document.querySelector('video + div')?.getBoundingClientRect().width>0"), 24 / rate)
        except Exception:
            print(name, "Native carrier diagnostics", d.execute_script("""
              const v=document.querySelector('video'), q=v.getVideoPlaybackQuality();
              return {duration:v.duration,time:v.currentTime,error:v.error?.code,
                rate:v.playbackRate,total:q.totalVideoFrames,dropped:q.droppedVideoFrames};
            """), flush=True)
            raise
        assert d.current_url == site + "/"
        if name == "firefox":
            d.switch_to.frame(0)
        else:
            host = d.find_element(By.CSS_SELECTOR, "video + div")
            d.switch_to.frame(host.shadow_root.find_element(By.CSS_SELECTOR, "iframe"))
        assert d.execute_script("return location.protocol.endsWith('-extension:')")
        wait(d, lambda: d.execute_script("return document.querySelector('video')?.videoWidth===arguments[0]", width))
        if d.execute_script("return document.querySelector('video').paused"):
            d.execute_script("document.querySelector('video').focus()")
            d.switch_to.active_element.send_keys(Keys.SPACE)
        wait(d, lambda: d.execute_script("return document.querySelector('video').currentTime>.1"))
        d.switch_to.default_content()
        assert d.current_url == site + "/" and "ODRK2." not in d.page_source
        if encrypted.stat().st_size > 2 * 24 * 4038:
            # Keep the source visible until the progressive reader has had
            # every encrypted group, including records beyond first playback.
            wait(d, lambda: d.execute_script("return document.querySelector('video').ended"), 20 / rate)
        d.switch_to.window(control)
        open_action(d, name)
        digests = [hashlib.sha256(p.read_bytes()).hexdigest() for p in (encrypted, source)]
        try:
            wait(d, lambda: popup(d, "return arguments[0].every(h=>el('frame-proof').textContent.includes(h))", digests), 15)
        except Exception:
            print(name, "Private reader", popup(d, """
              return {status:el('status').textContent, progress:el('visible-progress').textContent,
                matches:arguments[0].map(h=>el('frame-proof').textContent.includes(h))}
            """, digests), flush=True)
            raise
        print(name, "PASS visible Grid MP4 playing at original dimensions, encrypted and clear SHA-256 matched", flush=True)


def run(name, packages, reader, sample, rate, progressive):
    binary = os.environ["VEIL_FF" if name == "firefox" else "VEIL_CHROME"]
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        downloads = root / "downloads"
        downloads.mkdir()
        source = sample or synthetic(root / "private sample.mp4", small=not progressive)
        width = 640 if progressive else 480
        assert (source.stat().st_size > 2 * 24 * 4038) == progressive
        video_password, vault_password = (secrets.token_urlsafe(21) for _ in range(2))
        def profile(kind, build=packages):
            return browser(name, binary, build, root / kind, local_ui=True, downloads=downloads, default_media=True)
        with profile("owner") as (d, base):
            panel(d, name, base)
            create_vault(d, vault_password)
            paths, expected = export(d, name, source, vault_password, video_password, downloads, root)
            confirmation(d, name, vault_password, video_password, expected)
        if not sample:
            check_carrier(paths[0], paths[2], source, paths[1], video_password, root)
        with profile("owner") as (d, base):
            panel(d, name, base)
            assert Control(d, "state").text == "Locked"
            unlock(d, vault_password)
            select_row(d, "key")
            reveal(d, vault_password, expected)
            Control(d, "hide-key").click()
            masked(d)
            print(name, "PASS real browser restart locked, correct password reveals exact original key", flush=True)
        with profile("recipient") as (d, base):
            panel(d, name, base)
            create_vault(d, secrets.token_urlsafe(24))
            import_access(d, name, paths[1], video_password, expected, root)
            playback(d, name, paths[0], width, rate, source, paths[2])
        if reader:
            with profile("existing-reader", reader) as (d, base):
                panel(d, name, base)
                create_vault(d, secrets.token_urlsafe(24))
                add_access(d)
                Control(d, "deviceInvite").fill(expected)
                Control(d, "deviceJoin").click()
                wait(d, lambda: Control(d, "add").is_displayed())
                close_action(d)
                playback(d, name, paths[0], width, rate, source, paths[2])
                print(name, "PASS pre-feature reader with the original ODRK2 key", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("browser", choices=["firefox", "chrome"])
    parser.add_argument("--packages", required=True, type=Path)
    parser.add_argument("--reader", type=Path, help="Unmodified baseline reader packages")
    parser.add_argument("--sample", type=Path, help="Pre-generated small synthetic fixture from local_export.synthetic")
    parser.add_argument("--carrier-rate", type=float, choices=[.25, .5, 1], default=1,
                        help="Use .25 or .5 in CPU-only emulation to avoid dropped visible frames")
    parser.add_argument("--progressive", action="store_true", help="Use a multi-record progressive Grid fixture")
    args = parser.parse_args()
    run(args.browser, args.packages.resolve(), args.reader and args.reader.resolve(), args.sample and args.sample.resolve(), args.carrier_rate, args.progressive)
