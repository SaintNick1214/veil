"""End-to-end creator, vault, recipient and Grid playback in disposable profiles."""
from __future__ import annotations

import argparse
import base64
from contextlib import nullcontext
import hashlib
import json
import os
import secrets
import shutil
import sys
import tempfile
from http.server import ThreadingHTTPServer
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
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
from local_audio import decoded_notes, monitor_tones
from local_export import audio_digest, check_carrier, synthetic, unwrap
from odrm.format import b64, key_text, restore
from odrm.http import Handler, Server, signed_url
from selenium.webdriver.common.keys import Keys
from toolbar_browser import lock, unlock


def wait(driver, condition, timeout=30):
    return WebDriverWait(driver, timeout, poll_frequency=.10).until(lambda _: condition())


def panel(d, name, base):
    d.get(extension_url(d, base) + "notices.txt")
    open_action(d, name)


def privacy_notice(d, name, base):
    """Settings opens the packaged policy without a web request."""
    control = d.current_window_handle
    url = extension_url(d, base) + "privacy.txt"
    Control(d, "settings").click()
    assert popup(d, """
        const policy=el("preferences").querySelector("a[href='privacy.txt']");
        if (policy?.href!==arguments[0] || !policy.getClientRects().length) return false;
        policy.click();
        return true;
    """, url)
    wait(d, lambda: len(d.window_handles) == 2)
    d.switch_to.window(next(tab for tab in d.window_handles if tab != control))
    wait(d, lambda: d.current_url == url)
    assert d.execute_script("""
        return document.body.innerText.includes("VEIL browser extension privacy policy") &&
          !performance.getEntriesByType("resource").some(r=>/^https?:/.test(r.name));
    """)
    d.close()
    d.switch_to.window(control)
    close_action(d)
    open_action(d, name)
    print(name, "PASS Settings opened the offline privacy policy", flush=True)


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


def sealed_entry(d, password, expected):
    # Independent check of the v1 vault using the disposable test password.
    # Parse only the synthetic profile created by this test.
    record = d.execute_script("""
      return (globalThis.browser??chrome).storage.local.get('vault').then(result=>result.vault)
    """)
    assert set(record) == {"box", "iv", "salt", "v"} and record["v"] == 1
    assert len(record["iv"]) == 12 and len(record["salt"]) == 16
    key = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes(record["salt"]), 600000, 32)
    aad = b"VEIL local vault v1 / PBKDF2-SHA256-600000 / AES-256-GCM"
    cipher = base64.b64decode(record["box"], validate=True)
    entries = json.loads(AESGCM(key).decrypt(bytes(record["iv"]), cipher, aad))
    assert entries == {expected.split(".")[1]: {"key": expected, "offline": True, "generated": True}}


def export(d, name, source, vault_password, video_password, downloads, tmp):
    previous = launch(d, name, "encrypt-video")
    # A private tab is still not the toolbar. It must not be able to use
    # the control port, even to request a public snapshot of the vault.
    assert d.execute_script("""
      const api=globalThis.browser??chrome;
      return new Promise(resolve=>{
        const port=api.runtime.connect({name:'veil-vault'});
        const timer=setTimeout(()=>resolve(false),5000);
        port.onMessage.addListener(()=>resolve(false));
        port.onDisconnect.addListener(()=>{
          void api.runtime.lastError;
          clearTimeout(timer);
          resolve(true);
        });
        port.postMessage({action:'state',id:1});
      })
    """)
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
    digest = audio_digest(source)
    assert ("H.264 video + AAC audio" if digest else "No audio track") in el("file-info").text
    assert "2 repair frames per 24 data frames" in el("timing").text
    submit(d, video_password, video_password)
    assert el("done").text == ("Video and audio encrypted" if digest else "Video encrypted")
    assert ("original sound" if digest else "no audio track") in el("carrier-info").text
    assert not list(downloads.iterdir())
    assert not d.execute_script("return performance.getEntriesByType('resource').some(r=>/^https?:/.test(r.name))")
    ident = el("video-id").text
    assert len(ident) == 32
    assert not el("download-object").is_displayed()
    for key, label in (("video", "20 fps"), ("slow", "8 fps"), ("access", "access file")):
        link = el("download-" + key)
        assert link.is_displayed() and label in link.text
    paths = []
    for key, suffix in [("video", ".mp4"), ("access", ".veilkey"), ("object", ".odrb"), ("slow", "-8fps.mp4")]:
        if key == "object":
            d.find_element(By.TAG_NAME, "summary").click()
        link = el("download-" + key)
        assert link.get_attribute("href").startswith("blob:")
        link.click()
        path = downloads / ("VEIL-" + ident + suffix)
        wait(d, lambda: path.exists() and path.stat().st_size > 0)
        paths.append(path)
    expected = unwrap(paths[1], video_password)
    assert expected.split(".")[1] == ident
    storage(d, expected, expected.split(".")[2], ident, vault_password, video_password, source.name)
    sealed_entry(d, vault_password, expected)
    print(name, "PASS popup-only vault port and independent authenticated vault read", flush=True)
    original = tmp / "check.mp4"
    test_key = tmp / "check.odrk"
    test_key.write_text(expected)
    test_key.chmod(0o600)
    restore(paths[2], test_key, original)
    assert original.read_bytes() == source.read_bytes()
    assert audio_digest(original) == digest
    print(name, "PASS exact decoded AAC audio" if digest else "PASS video with no audio track", flush=True)
    el("reset").click()
    assert not el("video-id").text
    assert all(not el("download-" + key).get_attribute("href") for key in ("video", "access", "object", "slow"))
    d.close()
    d.switch_to.window(previous)
    open_action(d, name)
    assert popup(d, "return el('saved').childElementCount===1 && el('saved').textContent.includes('Created here')")
    print(name, "PASS picker, invalid input, mismatch, progress cancellation, four manual downloads and exact authenticated restore", flush=True)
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
    assert not el("low-rate").is_displayed() and not el("exports").is_displayed()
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


def hardware_probe(d):
    """Chrome diagnostics only. Restrict observations to our synthetic carrier tab."""
    tools, connection = d.start_devtools()
    session = connection.session_id
    try:
        connection.session_id = None  # SystemInfo belongs to the browser target.
        gpu, _, _, _ = connection.execute(tools.system_info.get_info())
    finally:
        connection.session_id = session
    status = gpu.feature_status
    print("GPU", gpu.devices[0].device_string, "video_decode", status.get("video_decode"),
          "gpu_compositing", status.get("gpu_compositing"), flush=True)
    assert status.get("video_decode") == "enabled"
    assert status.get("gpu_compositing") == "enabled"
    players = {}
    def changed(event):
        props = players.setdefault(event.player_id, {})
        for field in event.properties:
            if field.name in {"kVideoDecoderName", "kIsPlatformVideoDecoder", "kResolution"}:
                props[field.name] = field.value
    connection.add_callback(tools.media.PlayerPropertiesChanged, changed)
    connection.execute(tools.media.enable())

    def check():
        frames = d.execute_script("""
          const v=document.querySelector('video'), q=v.getVideoPlaybackQuality();
          return {total:q.totalVideoFrames, dropped:q.droppedVideoFrames,
            rate:v.playbackRate, ended:v.ended, duration:v.duration};
        """)
        print("Chrome synthetic carrier", frames, "decoder properties", list(players.values()), flush=True)
        assert frames["ended"] and frames["rate"] == 1 and frames["total"] > 0
        assert frames["dropped"] == 0, "Hardware probe dropped carrier frames"
        assert any(str(p.get("kIsPlatformVideoDecoder")).lower() == "true"
                   and p.get("kResolution") == "1920x1080" for p in players.values())
    return check


def playback(d, name, movie, width, rate, source, encrypted, hardware=False, *, previous=False, check_output=False, observe=None):
    # No hostname, metadata or storage route identifies this video.
    class Host(Handler):
        def do_GET(self):
            if self.path == "/movie.mp4":
                try:
                    return self.file(movie, "video/mp4")
                except (BrokenPipeError, ConnectionResetError):
                    # Chromium can cancel an initial preload and issue a new
                    # range request. Playback and both digests must still pass.
                    return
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
        probe = hardware_probe(d) if hardware else None
        d.get(site + "/")
        wait(d, lambda: d.execute_script("return document.querySelector('video').readyState>=2"))
        assert d.execute_script("return document.querySelector('video').videoWidth===1920 && !frames.length")
        # CPU-only emulation can drop visible 1080p frames during playback.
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
        if previous and d.execute_script("return document.querySelector('video').paused"):
            # Pre-fix releases only exposed the native controls here.
            d.execute_script("document.querySelector('video').focus()")
            d.switch_to.active_element.send_keys(Keys.SPACE)
        elif not previous:
            start = d.find_element(By.ID, "start")
            wait(d, lambda: start.is_displayed() or d.execute_script("return !document.querySelector('video').paused"))
            if start.is_displayed():
                start.click()
                print(name, "PASS real Play video prompt after autoplay rejection", flush=True)
        wait(d, lambda: d.execute_script("""
            const v=document.querySelector('video');
            return v.currentTime>.1 && !v.paused && !v.muted && v.volume>0 &&
                   !document.getElementById('start')?.getClientRects().length;
        """))
        if observe:
            observe(d)
        if check_output:
            wait(d, lambda: d.execute_script("return document.querySelector('video').currentTime>5.8"))
        d.switch_to.default_content()
        assert d.current_url == site + "/" and "ODRK2." not in d.page_source
        if encrypted.stat().st_size > 2 * 24 * 4038:
            # Keep the source visible until the progressive reader has had
            # every encrypted group, including records beyond first playback.
            duration = d.execute_script("return document.querySelector('video').duration")
            wait(d, lambda: d.execute_script("return document.querySelector('video').ended"), (duration + 12) / rate)
        if probe:
            probe()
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


def watch_reader(d, name, watch, encrypted, expected, width, root):
    # Test the independently built Watch client, not an extension bridge.
    # Only a generated key is entered in the ordinary Watch form. The
    # object store serves ciphertext through its usual signed range route.
    ident = expected.split(".")[1]
    objects = root / "watch-objects"
    objects.mkdir(mode=0o700)
    shutil.copyfile(encrypted, objects / (ident + ".odrb"))
    secret = secrets.token_bytes(32)
    server = Server(("127.0.0.1", 0), objects, secret, "http://127.0.0.1", viewer=watch)
    server.watch = f"http://127.0.0.1:{server.server_port}"
    leaked, reads = [], []
    wrong = key_text(ident, secrets.token_bytes(32))

    class Watch(Handler):
        def do_GET(self):
            if any(part in self.path + str(self.headers) for part in
                   ["ODRK2.", "#odrm=", expected.split(".")[-1], wrong.split(".")[-1]]):
                leaked.append(True)
                return self.empty(400)
            if self.path.startswith("/objects/"):
                reads.append(True)
            super().do_GET()

    server.RequestHandlerClass = Watch
    with running(server) as origin:
        body = {"v": 2, "id": ident, "url": signed_url(origin, secret, ident, 300)}
        link = origin + "/#odrm=" + b64(json.dumps(body).encode())
        d.get(origin + "/")
        el = lambda key: d.find_element(By.ID, key)
        el("link").send_keys(link, Keys.ENTER)
        wait(d, lambda: el("viewKey").is_displayed())
        assert not reads and not el("movie").is_displayed()
        el("viewKey").send_keys(wrong, Keys.ENTER)
        wait(d, lambda: el("viewKey").is_displayed() and el("status").text)
        assert not el("viewKey").get_property("value") and not el("movie").is_displayed()
        el("viewKey").send_keys(expected, Keys.ENTER)
        wait(d, lambda: el("movie").is_displayed())
        assert "Original" in el("caption").text and not el("viewKey").get_property("value")
        assert d.execute_script("""
          const v=document.getElementById('movie');
          return v.readyState>=2 && v.videoWidth===arguments[0] && !v.error;
        """, width)
        assert d.current_url == origin + "/" and reads and not leaked
        el("another").click()
        wait(d, lambda: el("link").is_displayed())
        print(name, "PASS standalone Watch form, wrong key refused and exported ODRB original decoded", flush=True)


def run(name, packages, reader, sample, rate, progressive, watch=None, slow=False, hardware=False,
        *, silent=False, check_output=False, check_pcm=False):
    binary = os.environ["VEIL_FF" if name == "firefox" else "VEIL_CHROME"]
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        downloads = root / "downloads"
        downloads.mkdir()
        source = sample or synthetic(root / "private sample.mp4", small=not progressive, silent=silent)
        width = 640 if progressive else 480
        assert (source.stat().st_size > 2 * 24 * 4038) == progressive
        video_password, vault_password = (secrets.token_urlsafe(21) for _ in range(2))
        def profile(kind, build=packages):
            return browser(name, binary, build, root / kind, local_ui=True, downloads=downloads,
                           accelerated=hardware, default_media=kind == "recipient" and check_output)
        with profile("owner") as (d, base):
            panel(d, name, base)
            create_vault(d, vault_password)
            privacy_notice(d, name, base)
            paths, expected = export(d, name, source, vault_password, video_password, downloads, root)
            confirmation(d, name, vault_password, video_password, expected)
        if not sample:
            check_carrier(paths[0], paths[2], source, paths[1], video_password, root, paths[3])
        movie = paths[3] if slow else paths[0]
        print(name, "Grid export", 8 if slow else 20, "fps, host speed", rate, flush=True)
        with profile("owner") as (d, base):
            panel(d, name, base)
            assert Control(d, "state").text == "Locked"
            unlock(d, vault_password)
            select_row(d, "key")
            reveal(d, vault_password, expected)
            Control(d, "hide-key").click()
            masked(d)
            print(name, "PASS real browser restart locked, correct password reveals exact original key", flush=True)
            if watch:
                lock(d)
                close_action(d)
                watch_reader(d, name, watch, paths[2], expected, width, root)
        # Only the disposable CI sink may receive unmuted browser output.
        with (monitor_tones() if check_output else nullcontext()), profile("recipient") as (d, base):
            panel(d, name, base)
            create_vault(d, secrets.token_urlsafe(24))
            import_access(d, name, paths[1], video_password, expected, root)
            playback(d, name, movie, width, rate, source, paths[2], hardware, check_output=check_output,
                     observe=decoded_notes if check_pcm else None)
        if reader:
            with profile("existing-reader", reader) as (d, base):
                panel(d, name, base)
                create_vault(d, secrets.token_urlsafe(24))
                add_access(d)
                Control(d, "deviceInvite").fill(expected)
                Control(d, "deviceJoin").click()
                wait(d, lambda: Control(d, "add").is_displayed())
                close_action(d)
                playback(d, name, movie, width, rate, source, paths[2], hardware, previous=True)
                print(name, "PASS pre-feature reader with the original ODRK2 key", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("browser", choices=["firefox", "chrome"])
    parser.add_argument("--packages", required=True, type=Path)
    parser.add_argument("--reader", type=Path, help="Unmodified baseline reader packages")
    parser.add_argument("--sample", type=Path, help="Pre-generated matching synthetic fixture from local_export.synthetic")
    parser.add_argument("--carrier-rate", type=float, choices=[.25, .5, 1], default=1,
                        help="Use .25 or .5 in CPU-only emulation to avoid dropped visible frames")
    parser.add_argument("--progressive", action="store_true", help="Use a multi-record progressive Grid fixture")
    parser.add_argument("--slow", action="store_true", help="Play the 8 fps Grid export instead of the primary MP4")
    parser.add_argument("--watch", type=Path, help="Exercise an independently built, trusted local Watch client")
    parser.add_argument("--hardware-chrome", action="store_true",
                        help="Require accelerated decode of the progressive carrier in headless Chrome")
    parser.add_argument("--silent", action="store_true", help="Generate a short source without an audio track")
    audio = parser.add_mutually_exclusive_group()
    audio.add_argument("--check-output", action="store_true", help="Check the three notes at the isolated CI audio sink")
    audio.add_argument("--check-pcm", action="store_true", help="Check the three decoded notes before silent output")
    args = parser.parse_args()
    if args.silent and args.sample:
        parser.error("--silent requires a generated clip")
    if (args.check_output or args.check_pcm) and (args.silent or args.sample or args.progressive):
        parser.error("Audio checks require the default generated clip")
    if args.hardware_chrome and (args.browser != "chrome" or not args.progressive or args.carrier_rate != 1):
        parser.error("--hardware-chrome requires chrome --progressive at normal speed")
    run(args.browser, args.packages.resolve(), args.reader and args.reader.resolve(),
        args.sample and args.sample.resolve(), args.carrier_rate, args.progressive, args.watch and args.watch.resolve(), args.slow,
        args.hardware_chrome, silent=args.silent, check_output=args.check_output, check_pcm=args.check_pcm)
