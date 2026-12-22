"""Exercise the packaged toolbar using one passive tab in a fresh browser profile.

Use --previous-packages with a pristine 0.5.6 build to test the transition from
the retired configuration page. Only the old package uses that page. Run
all_sites_browser.py for real video and the running Firefox permission prompt.
"""

import argparse
import base64
import json
import os
import secrets
import shutil
import sys
import tempfile
import time
from pathlib import Path

from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "integrations/browser-extension")]
from browsers import browser, open_player
from extension_ui import (
    Control, add_access, close_action, create_vault, extension_url,
    open_action, popup, select_row,
)
from odrm.format import key_text


def encode(payload):
    raw = json.dumps(payload, separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def wait(d, predicate, timeout=12):
    WebDriverWait(d, timeout, poll_frequency=0.10).until(lambda _: predicate())


def toolbar(d, name, base):
    assert len(d.window_handles) == 1
    d.get(extension_url(d, base) + "notices.txt")
    open_action(d, name)
    wait(d, lambda: popup(d, """
        const m=api.runtime.getManifest();
        return !m.options_ui && !m.options_page &&
          new view.URL(m.action.default_popup,api.runtime.getURL('')).href===view.location.href &&
          view.location.href===api.runtime.getURL('popup.html') &&
          view.innerWidth>=300 && view.document.documentElement.scrollWidth<=view.innerWidth
    """))
    assert len(d.window_handles) == 1


def unlock(d, password):
    assert not Control(d, "confirm").is_displayed()
    Control(d, "pass").fill(password)
    Control(d, "unlock").click()
    wait(d, lambda: Control(d, "lock").is_displayed())


def lock(d):
    Control(d, "lock").click()
    wait(d, lambda: Control(d, "pass").is_displayed())
    assert popup(d, """
        return el('state').textContent==='Locked' && !el('saved').childElementCount &&
          !el('scope').textContent && !el('review').textContent && !el('search').value &&
          ![...view.document.querySelectorAll('input[type=password]')].some(e=>e.value)
    """)


def timer(d, minutes):
    popup(d, """
        const field=el('minutes');
        field.value=String(arguments[0]);
        field.dispatchEvent(new view.Event('change',{bubbles:true}));
    """, minutes)
    wait(d, lambda: "Auto-lock updated" in Control(d, "notice").text)


def encrypted(d, *credentials):
    # Run comparisons inside the test browser. Never serialize its storage
    # or a private value into a test result, log, assertion or screenshot.
    assert popup(d, """
        const values=[...arguments];
        return Promise.all([api.storage.local.get(),api.storage.session.get()]).then(parts=>{
          const saved=JSON.stringify(parts);
          const doc=view.document.documentElement.outerHTML;
          return parts[0].vault?.v===1 && !!parts[0].vault.box &&
            !values.some(s=>saved.includes(s) || doc.includes(s));
        })
    """, *credentials)


def old_profile(d, base, key, password):
    web, _ = open_player(d, base)
    el = lambda field: d.find_element(By.ID, field)
    el("pass").send_keys(password)
    el("confirm").send_keys(password)
    el("deviceInvite").send_keys(key)
    wait(d, lambda: el("deviceJoin").is_enabled())
    el("deviceJoin").click()
    wait(d, lambda: "Viewing key saved" in el("deviceNote").text)
    el("disable").click()
    wait(d, lambda: el("enable").is_displayed())
    el("lock").click()
    d.close()
    d.switch_to.window(web)
    d.get("about:blank")


def upgrade(name, binary, packages, previous, root):
    video = secrets.token_hex(16)
    key = key_text(video, secrets.token_bytes(32))
    password = secrets.token_urlsafe(24)
    profile = root / "existing"
    if name == "chrome":
        # Unpacked Chrome IDs depend on the absolute directory path.
        live = root / "extension"
        shutil.copytree(previous / name, live / name)
    else:
        live = previous
    with browser(name, binary, live, profile, local_ui=True) as (d, base):
        old_profile(d, base, key, password)
    if name == "chrome":
        (live / name).rename(live / "old")
        shutil.copytree(packages / name, live / name)
    else:
        live = packages
    with browser(name, binary, live, profile, local_ui=True) as (d, base):
        toolbar(d, name, base)
        assert Control(d, "state").text == "Locked"
        unlock(d, password)
        assert video[:8] in Control(d, "saved").text
        Control(d, "settings").click()
        assert Control(d, "enable").is_displayed()
        Control(d, "enable").click()
        wait(d, lambda: Control(d, "disable").is_displayed())
        Control(d, "back").click()
        encrypted(d, password, key, video)
        lock(d)
        assert len(d.window_handles) == 1
    print(name, "PASS existing 0.5.6 vault, saved key and pause setting in the toolbar", flush=True)


def fresh(name, binary, packages, root, check_idle):
    profile = root / "recipient"
    password = secrets.token_urlsafe(6)  # Exactly eight characters.
    assert len(password) == 8
    videos = [secrets.token_hex(16) for _ in range(3)]
    keys = [key_text(asset, secrets.token_bytes(32)) for asset in videos]

    def watch(index, include_key):
        asset = videos[index]
        data = {"v": 2, "id": asset, "url": "https://store.example/" + asset + ".odrb"}
        if include_key:
            data["key"] = keys[index]
        return "https://watch.example/#odrm=" + encode(data)

    with browser(name, binary, packages, profile, local_ui=True) as (d, base):
        toolbar(d, name, base)
        el = lambda key: Control(d, key)
        assert el("confirm").is_displayed()
        assert el("pass").get_property("minLength") == 8
        assert "at least 8 characters" in el("vault-note").text
        el("pass").fill(password[:7])
        el("confirm").fill(password[:7])
        el("unlock").click()
        assert "at least 8 characters" in el("auth-error").text
        assert popup(d, "return api.storage.local.get('vault').then(data=>!data.vault)")
        el("pass").fill(password)
        el("confirm").fill(secrets.token_urlsafe(24))
        el("unlock").click()
        assert popup(d, "return view.document.activeElement===el('confirm') && !el('confirm').value")
        create_vault(d, password)
        assert el("empty").is_displayed() and el("minutes").get_property("value") == "15"

        el("settings").click()
        assert el("minutes").is_displayed()
        timer(d, 5)
        el("back").click()
        assert el("minutes").is_displayed() and el("minutes").get_property("value") == "5"

        # The passive tab shares the extension origin, but isn't the popup.
        assert popup(d, """
            return new Promise(resolve=>{
              const port=api.runtime.connect({name:'veil-vault'});
              port.onMessage.addListener(()=>resolve(false));
              port.onDisconnect.addListener(()=>{void api.runtime.lastError; resolve(true)});
              port.postMessage({id:1,action:'state'});
            });
        """)
        add_access(d)
        for bad in [keys[0] + " " + keys[1], watch(0, False), watch(1, False) + " " + keys[0]]:
            el("deviceInvite").fill(bad)
            assert not el("deviceJoin").is_enabled() and el("import-error").text
        el("back").click()

        for i, text in enumerate([keys[0], watch(1, True), watch(2, False) + " " + keys[2]]):
            add_access(d)
            el("deviceInvite").fill(text)
            assert el("deviceJoin").text == "Save key to vault"
            assert videos[i] in el("review").text
            assert not el("deviceInvite").get_property("value")
            el("deviceJoin").click()
            wait(d, lambda: el("add").is_displayed())
            assert popup(d, "return el('saved').childElementCount") == i + 1
        encrypted(d, password, *keys, *videos)
        add_access(d)
        el("deviceInvite").fill(key_text(videos[0], secrets.token_bytes(32)))
        assert el("replace-label").is_displayed() and not el("deviceJoin").is_enabled()
        el("replace").click()
        assert el("deviceJoin").is_enabled()
        el("edit-access").click()
        assert not el("deviceInvite").get_property("value") and not el("deviceJoin").is_enabled()

        binding = {"issuer": "https://owner.example", "store": None,
                   "origins": [], "frames": ["https://media.example"]}
        token = secrets.token_urlsafe(32)
        invite = "veil://grant/v2#" + encode(binding) + "!" + token
        el("deviceInvite").fill(invite)
        assert el("deviceJoin").text == "Trust and save"
        assert binding["issuer"] in el("review").text and binding["frames"][0] in el("review").text
        assert not el("deviceInvite").get_property("value")
        encrypted(d, token, invite)
        el("back").click()
        el("search").fill(videos[1][12:27].upper())
        assert popup(d, "return el('saved').childElementCount===1")
        select_row(d, "key")
        assert videos[1] in el("scope").text
        el("forget").click()
        el("cancel").click()
        assert el("forget").is_displayed()
        el("back").click()
        popup(d, """view.document.querySelector('[data-kind="grant"]').click()""")
        assert el("no-results").is_displayed()
        el("clear").click()
        assert popup(d, "return el('saved').childElementCount===3")
        timer(d, 1)
        close_action(d)
        if check_idle:
            # No open popup, polling, playback or website messages.
            time.sleep(37)
        open_action(d, name)
        assert el("state").text == "Unlocked" and el("minutes").get_property("value") == "1"
        if check_idle:
            wait(d, lambda: el("state").text == "Locked", 32)
            assert not el("saved").text and "inactivity" in el("status").text
            unlock(d, password)
            print(name, "PASS closed toolbar past 30s and real one-minute idle lock", flush=True)
        add_access(d)
        el("deviceInvite").fill(invite)
        lock(d)
        el("pass").fill(secrets.token_urlsafe(24))
        el("unlock").click()
        wait(d, lambda: el("auth-error").is_displayed())
        assert not el("saved").text and not el("pass").get_property("value")
        unlock(d, password)
        assert popup(d, "return el('saved').childElementCount===3")
        assert len(d.window_handles) == 1
        close_action(d)
        d.get("about:blank")
        print(name, "PASS one-tab setup, seven rejected, eight accepted, unlock, masked imports, scope, search, confirmation and lock", flush=True)

    with browser(name, binary, packages, profile, local_ui=True) as (d, base):
        toolbar(d, name, base)
        assert Control(d, "state").text == "Locked"
        unlock(d, password)
        assert Control(d, "minutes").get_property("value") == "1"
        select_row(d, "key")
        Control(d, "forget").click()
        Control(d, "remove").click()
        wait(d, lambda: popup(d, "return el('saved').childElementCount===2"))
        assert len(d.window_handles) == 1
        print(name, "PASS restart locked, timer persisted, removal confirmed", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("browser", choices=["firefox", "chrome"])
    parser.add_argument("--packages", type=Path, required=True)
    parser.add_argument("--previous-packages", type=Path)
    parser.add_argument("--check-idle", action="store_true")
    args = parser.parse_args()
    name = args.browser
    binary = os.environ["VEIL_FF" if name == "firefox" else "VEIL_CHROME"]
    with tempfile.TemporaryDirectory() as folder:
        if args.previous_packages:
            upgrade(name, binary, args.packages.resolve(), args.previous_packages.resolve(), Path(folder).resolve())
        fresh(name, binary, args.packages.resolve(), Path(folder).resolve(), args.check_idle)
