"""Admin UI acceptance and shared helpers for HTTPS extension tests."""

from __future__ import annotations

import argparse
import contextlib
import os
import secrets
import shutil
import signal
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import quote, urlsplit

from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
from sharing_browser import (
    PYTHON,
    ROOT,
    origin,
    port,
    process,
    small_fixture,
)

import transport
from odrm.format import PREFIX
from owner_media import (
    ENVELOPE,
    GROUP,
    LARGE_GROUP,
    LARGE_REPAIR,
    LARGE_WIDTH,
    MAGIC,
    REPAIR,
    WIDTH,
)

MEDIA = origin(8911)
WATCH = origin(8910)


def verify_mp4(path, encrypted, transcode, *, large_cells=False):
    original = encrypted.read_bytes()
    ident = encrypted.stem
    assert original.startswith(PREFIX.pack(b"ODRB", 2, bytes.fromhex(ident)))
    group = LARGE_GROUP if large_cells else GROUP
    widths = (WIDTH, LARGE_WIDTH) if large_cells else (WIDTH, 0)
    repair = LARGE_REPAIR if large_cells else REPAIR
    groups = (len(original) + ENVELOPE.size + group - 1) // group
    paths = [path]
    if transcode:
        paths.append(path.with_name("rendition.mp4"))
        transport.local_pass(path, paths[1], 1920, 1080)
    for video in paths:
        report, data = transport.extract(
            video, 1920, 1080, groups, widths, lambda _: None, repair=repair
        )
        layers = ["base"] if large_cells else []
        if not large_cells or video == path:
            layers.append("main")
        for label in layers:
            item = report["layers"][label]
            assert item["blocks"] == groups
            start = item["offset"]
            body = data[start : start + item["length"]]
            assert ENVELOPE.unpack_from(body) == (MAGIC, len(original))
            assert body[ENVELOPE.size : ENVELOPE.size + len(original)] == original
            assert not any(body[ENVELOPE.size + len(original) :])
        print(
            "Exact ODRB object and ID recovered from",
            "local 1080p pass" if video != path else "downloaded MP4",
            flush=True,
        )


@contextlib.contextmanager
def services(root, desktop, ports):
    if not desktop:
        proc = subprocess.Popen(
            [PYTHON, "-u", "tests/sharing_demo.py", "--ports", *map(str, ports)],
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            for line in proc.stdout:
                if line.startswith("Synthetic video "):
                    video = Path(line.strip().removeprefix("Synthetic video "))
                    yield (
                        origin(ports[0]),
                        origin(ports[3]),
                        video.parent / "owner/admin.key",
                        video,
                        video.parent / "objects",
                    )
                    return
            raise RuntimeError(
                "Walkthrough unavailable. Check the selected loopback ports."
            )
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
            _, log = proc.communicate(timeout=15)
            assert not any(
                secret in log
                for secret in ("veil://grant", "ODRK2.", "Bearer ", "#odrm=")
            )
        return
    number, edge = port(), port()
    issuer, admin = origin(edge), origin(number)
    small_fixture(root)
    common = ["--issuer", issuer, "--data", root / "state", "--master", root / "master"]
    token = root / "token"
    env = {
        k: v for k, v in os.environ.items() if k in {"PATH", "HOME", "TMPDIR", "LANG"}
    }
    env["VEIL_ISSUER"] = issuer
    for args in [
        ["init", *common],
        ["token", "--out", token, "--verifier", root / "owner.verifier"],
    ]:
        subprocess.run([PYTHON, "-m", "grants", *args], cwd=ROOT, env=env, check=True)
    with (
        process(
            [
                "-m",
                "grants",
                "serve",
                *common,
                "--port",
                str(edge),
                "--watch",
                WATCH,
                "--owner",
                root / "owner.verifier",
            ],
            issuer + "/v1/info",
            env,
        ),
        process(
            [
                "./Start VEIL.command",
                "--no-browser",
                "--local-dir",
                root / "desk",
                "--port",
                str(number),
            ],
            admin + "/admin",
            env,
        ),
    ):
        yield admin, issuer, token, root / "input.mp4", root / "desk/objects"


def find(driver, selector):
    return driver.find_element(By.CSS_SELECTOR, selector)


def wait(driver, check, timeout=20):
    return WebDriverWait(driver, timeout, poll_frequency=0.15).until(lambda _: check())


class Owner:
    def __init__(self, root, binary, *, driver=None):
        self.download = root / "downloads"
        self.download.mkdir(exist_ok=driver is not None)
        if driver is not None:
            self.d = driver
            return
        opts = webdriver.ChromeOptions()
        opts.binary_location = str(binary)
        for arg in [
            "--headless=new",
            "--no-first-run",
            "--disable-background-networking",
            "--window-size=1360,1000",
            "--user-data-dir=" + str(root / "owner-profile"),
        ]:
            opts.add_argument(arg)
        opts.add_experimental_option(
            "prefs",
            {
                "download.default_directory": str(self.download),
                "download.prompt_for_download": False,
                "credentials_enable_service": False,
                "profile.password_manager_enabled": False,
            },
        )
        self.d = webdriver.Chrome(
            options=opts, service=Service(executable_path=shutil.which("chromedriver"))
        )

    def el(self, selector):
        return find(self.d, selector)

    def idle(self):
        wait(self.d, lambda: not self.el("#content").get_attribute("aria-busy"))

    def submit(self, op):
        btn = self.el("#share-" + op + " button")
        btn.click()
        WebDriverWait(self.d, 100).until(EC.staleness_of(btn))
        self.idle()

    def prepare(
        self,
        admin,
        issuer,
        token,
        video,
        objects,
        transcode,
        *,
        publisher=MEDIA,
        large_cells=False,
        resume=False,
        captions=None,
        match_duration=False,
    ):
        d = self.d
        d.get(admin)
        if urlsplit(admin).path != "/admin":
            wait(d, lambda: self.el("#openAdmin").is_enabled())
            self.el("#openAdmin").click()
            d.switch_to.frame(self.el("#adminFrame"))
        wait(d, lambda: self.el('a[href="#sharing"]').is_displayed())
        self.el('a[href="#sharing"]').click()
        wait(d, lambda: self.el("#title").text == "Sharing")
        wait(d, lambda: self.el("#share-connect [name=issuer]").is_displayed())
        self.el("#share-connect [name=issuer]").send_keys(issuer)
        self.el("#share-connect [name=token]").send_keys(token.read_text().strip())
        self.submit("connect")
        if not resume:
            # The standard export is single-layer. Ten repair frames require opt-in.
            assert self.el("#share-media [name=carrier]").is_selected()
            assert not self.el("#share-media [name=largeCells]").is_selected()
            self.el("#share-media [name=name]").send_keys("Synthetic video")
            self.el("#share-media [name=video]").send_keys(str(video))
            if captions:
                self.el("#share-media [name=captions]").send_keys(str(captions))
            if large_cells:
                self.el("#share-media [name=largeCells]").click()
            if match_duration:
                self.el("#share-media [name=matchDuration]").click()
            self.submit("media")
        url = self.el('a[href*="/view/"]').get_attribute("href")
        assert url.startswith(publisher + "/view/")
        self.url = url
        link = self.el("a[download]")
        ident = Path(urlsplit(link.get_attribute("href")).path).stem
        assert (
            ident not in url
            and self.el("#shareTarget").get_attribute("value") == "asset:" + ident
        )
        self.ident = ident
        link.click()
        path = self.download / ("VEIL-" + ident + ".mp4")
        published = objects.parent / path.name
        wait(
            d,
            lambda: path.exists() and path.stat().st_size == published.stat().st_size,
            45,
        )
        assert path.read_bytes() == published.read_bytes()
        obj = objects / (ident + ".odrb")
        assert not list(objects.rglob("*.odrk"))
        verify_mp4(path, obj, transcode, large_cells=large_cells)
        self.el('[data-sharing="renew-local"]').click()
        wait(d, lambda: self.el("#prompt").is_displayed())
        self.el("#continue").click()
        self.idle()
        self.el("#share-grant [name=name]").send_keys("Recipient")
        self.submit("grant")
        self.issuer = issuer
        print("Admin picker, encrypted download and grant ready", flush=True)

    def pair(self, origin, item, durationMs, *, asset=None):
        if asset is not None:
            assert self.el("#share-pair [name=asset]").get_property("value") == asset
        for field, value in (
            ("origin", origin),
            ("item", item),
            ("durationMs", str(durationMs)),
        ):
            self.el(f"#share-pair [name={field}]").send_keys(value)
        self.submit("pair")
        assert item in self.el("#content").text and origin in self.el("#content").text
        return self.el('[data-sharing="unpair"]').get_attribute("data-id")

    def unpair(self, row):
        d = self.d
        btn = self.el(f'[data-sharing="unpair"][data-id="{row}"]')
        btn.click()
        wait(d, lambda: self.el("#prompt").is_displayed())
        self.el("#continue").click()
        WebDriverWait(d, 15).until(EC.staleness_of(btn))
        self.idle()
        assert not d.find_elements(
            By.CSS_SELECTOR, f'[data-sharing="unpair"][data-id="{row}"]'
        )

    def check_pairs(self):
        ids = [
            self.pair(origin, secrets.token_hex(16), 35001)
            for origin in (
                "https://library-a.example",
                "https://library-b.example:8443",
            )
        ]
        for row in ids:
            self.unpair(row)
        assert not self.d.find_elements(By.CSS_SELECTOR, '[data-sharing="unpair"]')
        print("PASS Admin owner paired and removed two library items", flush=True)

    def invite(self):
        self.el("#share-invite button").click()
        wait(self.d, lambda: self.el("#inviteCode").is_displayed())
        code = self.el("#inviteCode").get_property("value")
        assert code.startswith("veil://grant/v1#" + quote(self.issuer, safe="") + "!")
        assert self.ident not in code and "ODRK2." not in code and "#odrm" not in code
        self.el("#continue").click()
        self.idle()
        return code

    def revoke(self):
        self.el('[data-sharing="status"]').click()
        self.idle()
        self.el('[data-sharing="revoke"]').click()
        wait(self.d, lambda: self.el("#prompt").is_displayed())
        self.el("#continue").click()
        self.idle()
        assert "Revoked" in self.el("#content").text


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--desktop", action="store_true")
    parser.add_argument("--chrome", type=Path, required=True)
    parser.add_argument("--transcode", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="veil-export-") as temp:
        root = Path(temp).resolve()
        ports = (8765, 8910, 8911, 8912) if args.desktop else tuple(port() for _ in range(4))
        with services(root, args.desktop, ports) as (admin, issuer, token, video, objects):
            owner = Owner(root, args.chrome)
            try:
                owner.prepare(admin, issuer, token, video, objects, args.transcode, publisher=origin(ports[2]))
                owner.check_pairs()
                owner.invite()
                owner.revoke()
            finally:
                owner.d.quit()


if __name__ == "__main__":
    main()
