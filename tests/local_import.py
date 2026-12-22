"""Real, isolated browser tests for the invitation and selection entry points."""
from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import hashlib
import ipaddress
import json
import os
import secrets
import ssl
import subprocess
import sys
import tempfile
import time
from contextlib import ExitStack, contextmanager
from datetime import datetime, timedelta, timezone
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "integrations/browser-extension")]
from browsers import browser
from byte_checks import running
from extension_ui import Control, add_access, close_action, create_vault, open_action, popup
from grants.policy import Refused, execute
from grants.store import Store
from local_browser import export, panel, storage, wait
from local_export import synthetic
from odrm.files import save_private
from odrm.format import b64, key_text
from odrm.http import Handler
from standard_recipient import client
from toolbar_browser import lock, unlock


def tls(root):
    # Only the disposable browser profile trusts this ephemeral loopback CA.
    now = datetime.now(timezone.utc)
    root_key, leaf = (ec.generate_private_key(ec.SECP256R1()) for _ in range(2))
    owner = x509.Name([x509.NameAttribute(x509.oid.NameOID.COMMON_NAME, "VEIL loopback test")])
    def certificate(key, subject, ca):
        return (x509.CertificateBuilder().issuer_name(owner).subject_name(subject)
                .public_key(key.public_key()).serial_number(x509.random_serial_number())
                .not_valid_before(now - timedelta(minutes=10)).not_valid_after(now + timedelta(days=1))
                .add_extension(x509.BasicConstraints(ca=ca, path_length=None), critical=True)
                .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
                .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(root_key.public_key()), critical=False))
    ca = certificate(root_key, owner, True).sign(root_key, hashes.SHA256())
    subject = x509.Name([x509.NameAttribute(x509.oid.NameOID.COMMON_NAME, "localhost")])
    cert = (certificate(leaf, subject, False)
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]), False)
            .add_extension(x509.ExtendedKeyUsage([x509.oid.ExtendedKeyUsageOID.SERVER_AUTH]), False)
            .sign(root_key, hashes.SHA256()))
    pem = serialization.Encoding.PEM
    ca_file = root / "loopback.crt"
    ca_file.write_bytes(ca.public_bytes(pem))
    (root / "site.crt").write_bytes(cert.public_bytes(pem))
    save_private(root / "site.key", leaf.private_bytes(pem, serialization.PrivateFormat.PKCS8,
                                                      serialization.NoEncryption()))
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(root / "site.crt", root / "site.key")
    return ca_file, context


@dataclass(repr=False)
class Media:
    movie: Path
    key: str
    proofs: list[str]
    rate: float
    requests: list[tuple[str, int]] = field(default_factory=list)


def create_media(name, packages, root, sample, rate):
    binary = os.environ["VEIL_FF" if name == "firefox" else "VEIL_CHROME"]
    video = sample or synthetic(root / "original.mp4", small=True)
    password = secrets.token_urlsafe(24)
    downloads = root / "downloads"
    downloads.mkdir()
    with browser(name, binary, packages, root / "owner", local_ui=True, downloads=downloads) as (d, base):
        panel(d, name, base)
        create_vault(d, password)
        paths, key = export(d, name, video, password, secrets.token_urlsafe(24), downloads, root)
    proofs = [hashlib.sha256(path.read_bytes()).hexdigest() for path in (paths[2], video)]
    return Media(paths[0], key, proofs, rate)


@contextmanager
def fixture(root, packages, media=None):
    ca, context = tls(root)
    routes, events, leaked = {}, [], []
    class Endpoint(BaseHTTPRequestHandler):
        empty = Handler.empty
        def log_message(self, *args):
            pass
        def reply(self, code, data, kind):
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(data)
        def do_GET(self):
            if "?" in self.path:
                leaked.append("query string")
            if any(x in self.path + str(self.headers) for x in ("#", "ODRK2.", "veil:", "veil%3A", *secrets_in_page)):
                leaked.append("credential or fragment")
            if media and self.path == "/grid.mp4" and self.server is not issuer_server:
                return Handler.file(self, media.movie, "video/mp4")
            if self.path not in routes or self.server is issuer_server:
                return self.reply(404, b"", "text/plain")
            return self.reply(200, routes[self.path], "text/html; charset=utf-8")
        def do_POST(self):
            op = self.path.removeprefix("/v1/device/")
            allowed = ("enroll", "challenge", "issue") if media else ("enroll",)
            if (self.server is not issuer_server or self.path != "/v1/device/" + op or
                    op not in allowed or self.headers.get("Referer")):
                leaked.append("unexpected POST")
                return self.reply(403, b"{}", "application/json")
            body = self.rfile.read(int(self.headers["Content-Length"]))
            if b"ODRK2." in body or (media and media.key.split(".")[-1].encode() in body):
                leaked.append("key in request")
            if op == "enroll":
                events.append(op)
            try:
                result = execute(store, op, json.loads(body))
                status = 200
            except Refused as error:
                result, status = {}, error.status
            if op != "enroll":
                media.requests.append((op, status))
            self.reply(status, json.dumps(result).encode(), "application/json")

    with ExitStack() as stack:
        def serve(encrypted=True):
            server = ThreadingHTTPServer(("127.0.0.1", 0), Endpoint)
            if encrypted:
                server.socket = context.wrap_socket(server.socket, server_side=True)
            url = stack.enter_context(running(server))
            return server, url.replace("http:", "https:") if encrypted else url
        issuer_server, issuer = serve()
        _, site = serve()
        _, plain = serve(False)
        save_private(root / "master", secrets.token_bytes(32))
        store = Store(root / "issuer", issuer, root / "master", initialize=True)
        def call(op, **data):
            return execute(store, op, {"issuer":issuer, **data})
        asset = media.key.split(".")[1] if media else secrets.token_hex(16)
        call("asset", name="Synthetic", key=media.key if media else key_text(asset, secrets.token_bytes(32)))
        def invite(revoke=False, cancel=False, legacy=False):
            grant = call("grant", name="Test", asset=asset)["id"]
            if legacy:
                obj = {"v":2, "id":asset, "url":site + "/" + asset + ".odrb"}
                call("locator", id=asset, link=site + "/#odrm=" + b64(json.dumps(obj).encode()))
            response = call("invite", id=grant, **({} if legacy else {"standard":True, "frames":[site]}))
            if cancel:
                call("cancel", id=response["id"])
            if revoke:
                call("revoke", id=grant)
            if legacy:
                return "veil://grant/v1#" + quote(issuer, safe="") + "!" + response["invite"].split()[-1]
            return response["standard"]
        stale = invite()
        legacy = invite(legacy=True)  # Adds a locator, invalidating the earlier scope.
        valid = invite()
        denied = invite(cancel=True)
        revoked = invite(revoke=True)
        raw_id = secrets.token_hex(16)
        key = key_text(raw_id, secrets.token_bytes(32))
        other = key_text(raw_id, secrets.token_bytes(32))
        third = key_text(raw_id, secrets.token_bytes(32))
        links = {"stale":stale, "good":valid, "bad":"veil://grant/v2#bad!bad", "legacy":legacy, "denied":denied,
                 "revoked":revoked, "tail":valid[:-1]+"B", "query":"veil://grant/v2?x=1#bad!bad",
                 "unknown":"veil://other/unknown#bad"}
        page = '<!doctype html><meta charset="utf-8"><style>body{margin:40px}a{display:block}</style>'
        for ident, text in links.items():
            page += f'<a href="{escape(text)}"><span id="{ident}">{ident}</span></a>'
        for ident, text in {"key":key, "other":other, "third":third, "mixed":key+" text", "short":"ODRK2.invalid"}.items():
            page += f'<p><span id="{ident}">{escape(text)}</span></p>'
        secrets_in_page = [key.split(".")[-1], other.split(".")[-1], third.split(".")[-1],
                           *(text.split("!")[-1] for text in links.values() if len(text.split("!")[-1]) == 43)]
        page += '<p><input id="field" readonly value="ODRK2.invalid"></p>'
        if media:
            secrets_in_page.append(media.key.split(".")[-1])
            routes["/play"] = b"""<!doctype html><meta charset="utf-8">
              <main style="position:relative;width:640px;height:360px">
                <video style="display:block;width:100%;height:100%" controls playsinline preload="auto" src="/grid.mp4"></video>
              </main><button id="play" onclick="document.querySelector('video').play()">Play</button>"""
        routes["/"] = page.encode()
        routes["/veil-import.html"] = (packages / "veil-import.html").read_bytes()
        yield ca, site, plain, issuer, valid, key, events, call
        assert not leaked, set(leaked)


def select(d, name, element):
    # Select only the synthetic span. The production code receives the
    # browser menu's selectionText with no page script or clipboard reads.
    d.execute_script("""
      const target=arguments[0];
      if (target instanceof HTMLInputElement) { target.focus(); target.select(); }
      else getSelection().selectAllChildren(target)
    """, element)
    ActionChains(d).context_click(element).perform()
    if name == "firefox":
        with d.context("chrome"):
            menu = wait(d, lambda: d.execute_script("""
              return [...document.querySelectorAll('#contentAreaContextMenu menuitem')].find(
                item => item.label==='Add to VEIL' && item.getClientRects().length)
            """))
            d.execute_script("""
              arguments[0].doCommand();
              document.getElementById('contentAreaContextMenu').hidePopup()
            """, menu)
    else:
        assert os.environ.get("VEIL_DISPOSABLE_XVFB") == "1" and os.environ.get("DISPLAY")
        # In an isolated English Chrome for Testing profile Add to VEIL
        # immediately precedes Inspect. No other extensions are installed.
        time.sleep(.6)
        subprocess.run(["xdotool", "key", "--delay", "150", "End", "Up", "Return"], check=True)


def protocol_probe(d, name):
    # Opt-in only in an isolated test system with no native VEIL handler.
    # No invitation, credential or usable token is supplied to the OS.
    original = d.current_window_handle
    handles = set(d.window_handles)
    d.switch_to.new_window("tab")
    probe = d.current_window_handle
    outcome = "no extension review"
    try:
        d.get("veil://grant/v2#unsupported-test")
    except WebDriverException:
        outcome = "browser rejected direct navigation"
    time.sleep(.7)
    for handle in set(d.window_handles) - handles:
        d.switch_to.window(handle)
        assert handle == probe and not d.current_url.endswith("/local-import.html")
        d.close()
    d.switch_to.window(original)
    print(name, "PASS direct navigation without a source page,", outcome, flush=True)


def device_records(d, count, *secrets):
    assert d.execute_script("""
      const [expected,...values]=arguments;
      return new Promise(resolve=>{
        const request=indexedDB.open('veil-device',1);
        request.onsuccess=()=>{
          const db=request.result;
          const all=db.transaction('devices').objectStore('devices').getAll();
          all.onsuccess=()=>{
            const rows=all.result;
            resolve(rows.length===expected && rows.every(r=>!r.signing.extractable &&
              !r.wrapping.extractable && /^[a-f0-9]{64}$/.test(r.receipt)) &&
              !values.some(value=>JSON.stringify(rows).includes(value)));
            db.close();
          };
          all.onerror=()=>resolve(false);
        };
        request.onerror=()=>resolve(false);
      });
    """, count, *secrets)


def grant_playback(d, name, media, site, plain, web, vault, call):
    def play(origin):
        d.get(origin + "/play")
        wait(d, lambda: d.execute_script("return document.querySelector('video').readyState>=2"))
        assert "ODRK2." not in d.page_source
        d.execute_script("document.querySelector('video').playbackRate=arguments[0]", media.rate)
        d.find_element(By.ID, "play").click()

    def observed(expression, seconds):
        # Give the browser time to present optical rows between driver queries.
        try:
            WebDriverWait(d, seconds / media.rate, poll_frequency=.6).until(
                lambda driver: driver.execute_script("return " + expression))
        except TimeoutException:
            print(name, "Grant playback", media.requests, d.execute_script("""
              const v=document.querySelector('video'), q=v.getVideoPlaybackQuality();
              return {time:v.currentTime, error:v.error?.code, hidden:document.hidden,
                total:q.totalVideoFrames, dropped:q.droppedVideoFrames};
            """), flush=True)
            raise

    def untouched(reason):
        observed("document.querySelector('video').ended", 15)
        assert d.execute_script("return !document.querySelector('video + div') && !frames.length")
        # Prove an actual policy decision, not just a missing player.
        d.switch_to.window(vault)
        open_action(d, name)
        wait(d, lambda: popup(d, "return el('status').textContent.includes(arguments[0])", reason))
        close_action(d)
        d.switch_to.window(web)
        d.get(plain + "/")

    # The invitation was delivered on this HTTP origin. That does not
    # make it an approved playback site or authorize a device request.
    play(plain)
    untouched("No saved grant covers")
    assert not media.requests
    play(site)
    observed("document.querySelector('video + div')?.getBoundingClientRect().width>0", 22)
    assert media.requests == [("challenge", 200), ("issue", 200)]
    d.switch_to.window(vault)
    open_action(d, name)
    wait(d, lambda: popup(d, "return arguments[0].every(h=>el('frame-proof').textContent.includes(h))", media.proofs))
    Control(d, "stop").click()
    close_action(d)
    d.switch_to.window(web)
    d.get(plain + "/")
    call("revoke", id=call("status")["devices"][0]["grant_id"])
    play(site)
    untouched("Access denied or expired")
    assert media.requests[2:] and all(response == ("challenge", 403) for response in media.requests[2:])
    print(name, "PASS clicked grant limited to its approved site, both hashes matched, playback refused after revocation", flush=True)


def check(name, packages, *, expiry=False, probe_protocol=False, media=None):
    binary = os.environ["VEIL_FF" if name == "firefox" else "VEIL_CHROME"]
    password = secrets.token_urlsafe(24)
    with tempfile.TemporaryDirectory() as folder, fixture(Path(folder), packages, media) as setup:
        ca, site, plain, issuer, invite, key, posts, call = setup
        root = Path(folder) / "profiles"
        profile = lambda: client(name, binary, packages, root, ca, extension_tabs=True)
        with profile() as (d, web, vault):
            base = d.current_url.rsplit("/", 1)[0]
            create_vault(d, password)
            lock(d)
            close_action(d)
            d.switch_to.window(web)
            d.get(site + "/")
            el = lambda ident: d.find_element(By.ID, ident)
            def incoming(ident, *, selection=False, expected=None):
                before = set(d.window_handles)
                if selection:
                    select(d, name, el(ident))
                else:
                    el(ident).click()
                opened = wait(d, lambda: set(d.window_handles) - before, 18)
                assert len(opened) == 1
                d.switch_to.window(next(iter(opened)))
                wait(d, lambda: d.current_url == base + "/local-import.html", 15)
                wait(d, lambda: el("vault-status").text != "Checking vault…")
                if expected:
                    assert el("heading").text == expected, (ident, el("heading").text, el("intro").text)
                # Raw keys, passwords and the enrollment token all stay out
                # of the review tab, WebExtension storage and its requests.
                assert not any(secret in d.page_source for secret in (invite.split("!")[-1], "ODRK2.", password, key))
                assert not d.find_elements(By.CSS_SELECTOR, "input[type=password]")
                storage(d, key, key.split(".")[-1], invite.split("!")[-1], password)
                assert d.execute_script("return !performance.getEntriesByType('resource').some(r=>/^https?:/.test(r.name))")
                return d.current_window_handle

            def close_review(remaining=2):
                el("cancel").click()
                wait(d, lambda: len(d.window_handles) == remaining)
                d.switch_to.window(web)

            def approve(expected):
                assert el("approve").is_displayed() and el("approve").is_enabled()
                el("approve").click()
                wait(d, lambda: el("vault-status").text == "Review finished", 75)
                assert el("heading").text == expected, (el("heading").text, el("intro").text)
                assert not el("approve").is_displayed()

            def toolbar():
                d.switch_to.window(vault)
                open_action(d, name)

            def leave(handle):
                close_action(d)
                d.switch_to.window(handle)

            d.execute_script("document.querySelector('#good').parentNode.click()")
            time.sleep(.5)
            assert len(d.window_handles) == 2 and not posts
            review = incoming("good", expected="Unlock to review")
            assert not el("approve").is_displayed() and not el("scope").text and not posts
            toolbar()
            unlock(d, password)
            leave(review)
            wait(d, lambda: el("heading").text == "Review grant")
            assert issuer in el("scope").text and site in el("scope").text
            d.execute_script("document.getElementById('approve').click()")
            assert el("approve").is_enabled() and not posts
            close_review()
            assert not posts and not call("status")["devices"]
            for ident in ["bad", "query", "tail", "unknown"]:
                incoming(ident, expected="Access unavailable")
                assert not el("approve").is_displayed()
                close_review()
            d.get(plain + "/")
            incoming("legacy", expected="Access unavailable")
            assert "HTTPS" in el("intro").text
            close_review()
            assert not posts
            print(name, "PASS real link, synthetic click ignored, locked waiting, unlock, cancel, malformed and insecure legacy refused", flush=True)

            # Fresh grant over the optional first-party HTTPS page. Even
            # a real click starts only a local review. Returning to the
            # direct route below must still permit the first enrollment.
            landing = site + "/veil-import.html"
            d.get(landing + "#veil=" + quote(invite, safe="!"))
            wait(d, lambda: d.current_url == landing)
            assert invite.split("!")[-1] not in d.page_source and not posts
            incoming("veil-review", expected="Review grant")
            assert issuer in el("scope").text and site in el("scope").text and not posts
            close_review()
            assert not posts and not call("status")["devices"]
            d.get(plain + "/")

            review = incoming("good", expected="Review grant")
            d.switch_to.window(web)
            d.get(site + "/")
            d.switch_to.window(review)
            approve("Access unavailable")
            close_review()
            assert not posts
            d.get(plain + "/")
            review = incoming("good", expected="Review grant")
            toolbar()
            lock(d)
            leave(review)
            wait(d, lambda: el("heading").text == "Access unavailable")
            assert not el("approve").is_displayed() and not el("scope").text
            close_review()
            toolbar()
            unlock(d, password)
            leave(web)
            assert not posts
            incoming("good", expected="Review grant")
            assert not posts
            approve("Grant saved")
            assert len(posts) == 1 and len(call("status")["devices"]) == 1
            close_review()
            if media:
                grant_playback(d, name, media, site, plain, web, vault, call)
            incoming("good", expected="Already saved")
            close_review()
            assert len(posts) == 1
            incoming("stale", expected="Review grant")
            approve("Access unavailable")
            assert "deployment changed" in el("intro").text
            close_review()
            for ident in ["denied", "revoked"]:
                incoming(ident, expected="Review grant")
                approve("Access unavailable")
                assert "expired" in el("intro").text
                close_review()
            assert len(posts) == 4 and len(call("status")["devices"]) == 1
            print(name, "PASS HTTP v2 link, re-lock invalidates review, explicit enrollment, dedupe, cancelled and revoked invitations refused", flush=True)

            d.get(site + "/")
            incoming("legacy", expected="Review legacy grant")
            assert issuer in el("scope").text and site in el("scope").text
            approve("Grant saved")
            close_review()
            assert len(posts) == 5 and len(call("status")["devices"]) == 2
            d.get(landing + "#veil=" + quote(invite, safe="!"))
            wait(d, lambda: d.current_url == landing)
            assert len(d.window_handles) == 2 and invite.split("!")[-1] not in d.page_source
            incoming("veil-review", expected="Already saved")
            close_review()
            assert len(posts) == 5
            print(name, "PASS HTTPS legacy site consent and optional fragment handoff with URL scrub and no extra enrollment", flush=True)

            d.get(site + "/")
            select(d, name, el("field"))
            time.sleep(.6)
            assert len(d.window_handles) == 2
            incoming("short", selection=True, expected="Access unavailable")
            close_review()
            incoming("mixed", selection=True, expected="Access unavailable")
            close_review()
            incoming("key", selection=True, expected="Save viewing key?")
            assert key.split(".")[1] in el("scope").text
            close_review()
            incoming("key", selection=True, expected="Save viewing key?")
            approve("Viewing key saved")
            close_review()
            incoming("key", selection=True, expected="Already saved")
            close_review()
            first = incoming("other", selection=True, expected="Replace viewing key?")
            assert el("conflict").is_displayed() and not el("approve").is_enabled()
            el("replace").click()
            d.switch_to.window(web)
            incoming("third", selection=True, expected="Replace viewing key?")
            el("replace").click()
            approve("Viewing key saved")
            close_review(remaining=3)
            d.switch_to.window(first)
            approve("Access unavailable")
            assert "changed" in el("intro").text
            close_review()
            incoming("third", selection=True, expected="Already saved")
            close_review()
            incoming("key", selection=True, expected="Replace viewing key?")
            el("replace").click()
            approve("Viewing key saved")
            close_review()
            print(name, "PASS source origin change and stale replacement consent rejected", flush=True)
            toolbar()
            assert popup(d, "return el('saved').childElementCount===3")
            add_access(d)
            Control(d, "deviceInvite").fill(key_text(secrets.token_hex(16), secrets.token_bytes(32)))
            Control(d, "deviceJoin").click()
            wait(d, lambda: Control(d, "add").is_displayed())
            assert popup(d, "return el('saved').childElementCount===4")
            storage(d, key, key.split(".")[-1], invite.split("!")[-1], password)
            device_records(d, 2, key, invite.split("!")[-1], password)
            leave(web)
            assert len(posts) == 5
            print(name, "PASS native Add to VEIL, malformed and mixed selection rejected, confirmation, duplicate and conflict handling, original paste flow", flush=True)
            if expiry:
                incoming("other", selection=True, expected="Replace viewing key?")
                wait(d, lambda: el("heading").text == "Access unavailable", 135)
                assert not el("approve").is_displayed() and not el("scope").text
                close_review()
                print(name, "PASS expired review cleared without saving", flush=True)

        with profile() as (d, web, vault):
            base = d.current_url.rsplit("/", 1)[0]
            unlock(d, password)
            leave(web)
            d.get(site + "/")
            incoming("good", expected="Already saved")
            close_review()
            incoming("key", selection=True, expected="Already saved")
            close_review()
            assert len(posts) == 5 and len(call("status")["devices"]) == 2
            print(name, "PASS browser restart, grant and key remain deduplicated without contacting issuer", flush=True)
            if probe_protocol:
                protocol_probe(d, name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("browser", choices=["chrome", "firefox"])
    parser.add_argument("--packages", type=Path, required=True)
    parser.add_argument("--expiry", action="store_true")
    parser.add_argument("--probe-protocol", action="store_true",
                        help="Only in a disposable system with no OS handler, try a non-credential scheme URL")
    parser.add_argument("--playback", action="store_true", help="Create a synthetic export and exercise a clicked grant before and after revocation")
    parser.add_argument("--sample", type=Path, help="Pre-generated small synthetic fixture for --playback")
    parser.add_argument("--carrier-rate", type=float, choices=[.25, .5, 1], default=1)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as root:
        packages = args.packages.resolve()
        media = create_media(args.browser, packages, Path(root), args.sample, args.carrier_rate) if args.playback else None
        check(args.browser, packages, expiry=args.expiry, probe_protocol=args.probe_protocol, media=media)
