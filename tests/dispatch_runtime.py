"""Inside a fresh network-isolated service image. No installed library or keys."""

from __future__ import annotations

import base64
import contextlib
import json
import os
import re
import secrets
import shutil
import socket
import sqlite3
import subprocess
import sys
import time
import traceback
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlencode

sys.path.insert(0, "/")
from hook_runtime import call, launch, probe, verify

INBOX = Path("/srv/odrm/inbox")
GATE = Path("/gate")


def message():
    paths = list(INBOX.glob("*.odrmjob"))
    assert len(paths) == 1
    return json.loads(paths[0].read_bytes())


def handoff(index=0):
    # Let the independent worker finish before the application replaces a title.
    # This is test orchestration only. Actual hooks have already returned.
    (GATE / f"posted-{index}").touch()
    for _ in range(480):
        if (GATE / f"checked-{index}").exists():
            assert not list(INBOX.iterdir())
            return
        if (GATE / "abort").exists():
            break
        time.sleep(0.15)
    raise TimeoutError("worker")


@contextlib.contextmanager
def app(service, key):
    cmd = launch(service, key)
    if service == "nzbget":
        configure_nzb()
    if service == "sabnzbd":
        configure_sab()
    with subprocess.Popen(
        cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    ) as proc:
        try:
            for _ in range(120):
                assert proc.poll() is None
                try:
                    probe(service, key)
                    break
                except (URLError, ConnectionError, TimeoutError):
                    time.sleep(0.25)
            else:
                raise TimeoutError("startup")
            yield
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(4)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()


def seed(service):
    # Only populate catalogue metadata in the throw-away application's
    # empty database while stopped. No server, download or search records.
    path = Path("/config") / (service + ".db")
    assert path.is_file() and not path.is_symlink()
    con = sqlite3.connect(path)

    def insert(table, **row):
        assert con.execute("SELECT count(*) FROM " + table).fetchone()[0] == 0
        con.execute(
            "INSERT INTO "
            + table
            + " ("
            + ",".join(row)
            + ") VALUES ("
            + ",".join(["?"] * len(row))
            + ")",
            tuple(row.values()),
        )

    try:
        con.execute("BEGIN")
        insert("Tags", Id=1, Label="odrm")
        con.execute("INSERT INTO Tags(Id,Label) VALUES(2,'sample')")
        profile = con.execute(
            "SELECT Id FROM QualityProfiles ORDER BY Id LIMIT 1"
        ).fetchone()[0]
        folder = (
            "/media/"
            + ("series" if service == "sonarr" else "movies")
            + "/Synthetic Fixture (2024)"
        )
        Path(folder).mkdir(parents=True)
        now = "2024-01-01 00:00:00"
        common = {
            "Id": 1,
            "Title": "Synthetic Fixture",
            "CleanTitle": "syntheticfixture",
            "SortTitle": "synthetic fixture",
            "Status": 1,
            "Year": 2024,
            "Images": "[]",
            "Genres": "[]",
            "Runtime": 10,
            "OriginalLanguage": 1,
            "Ratings": "{}",
            "LastInfoSync": now,
        }
        library = {
            "Path": folder,
            "Monitored": 0,
            "QualityProfileId": profile,
            "Tags": "[2,1]",
            "Added": now,
        }
        if service == "sonarr":
            insert(
                "Series",
                **common,
                **library,
                TvdbId=90111111,
                TvRageId=0,
                TvMazeId=0,
                TitleSlug="synthetic-fixture",
                SeasonFolder=0,
                SeriesType=0,
                UseSceneNumbering=0,
                Seasons='[{"seasonNumber":1,"monitored":false}]',
                Actors="[]",
                FirstAired=now,
            )
            insert(
                "Episodes",
                Id=1,
                SeriesId=1,
                SeasonNumber=1,
                EpisodeNumber=1,
                Title="First",
                EpisodeFileId=0,
                Monitored=0,
                AirDate="2024-01-01",
                AirDateUtc=now,
                Images="[]",
                Ratings="{}",
                UnverifiedSceneNumbering=0,
                Runtime=10,
                TvdbId=90111112,
            )
        else:
            insert(
                "MovieMetadata",
                **common,
                TmdbId=90222222,
                Recommendations="[]",
                OriginalTitle=common["Title"],
                CleanOriginalTitle=common["CleanTitle"],
                Keywords="[]",
            )
            insert(
                "Movies",
                Id=1,
                **library,
                MovieFileId=0,
                MinimumAvailability=0,
                MovieMetadataId=1,
            )
        con.commit()
    finally:
        con.close()


def imports(service, key):
    with app(service, key):
        verify(service, key)
    seed(service)
    with app(service, key):

        def api(resource, body=None):
            return call(service, "/api/v3/" + resource, {"X-Api-Key": key}, body)

        scripts = api("notification/schema")
        custom = next(s for s in scripts if s["implementation"] == "CustomScript")
        next(f for f in custom["fields"] if f["name"] == "path")["value"] = (
            "/opt/odrm-hooks/" + service + ".sh"
        )
        custom.update(name="ODRM synthetic", onDownload=True, onUpgrade=True)
        setup = api("notification", custom)
        assert setup["id"] and setup["onDownload"] and setup["onUpgrade"]
        assert not list(INBOX.iterdir())
        items = api("series" if service == "sonarr" else "movie")
        assert len(items) == 1 and items[0]["id"] == 1
        qualities = [r["quality"] for r in api("qualitydefinition")]
        endpoint = (
            "episodefile?seriesId=1" if service == "sonarr" else "moviefile?movieId=1"
        )
        assert not api(endpoint)
        previous_id = None
        for idx, (original, quality) in enumerate(
            (("input.mp4", "HDTV-720p"), ("upgrade.mp4", "WEBDL-1080p"))
        ):
            title = "Synthetic.Fixture." + ("S01E01" if service == "sonarr" else "2024")
            source = Path("/fixture") / original
            stage = Path("/config/stage") / (title + "." + quality + ".mp4")
            stage.parent.mkdir(exist_ok=True)
            shutil.copyfile(source, stage)
            chosen = next(q for q in qualities if q["name"] == quality)
            file = {
                "path": str(stage),
                "quality": {
                    "quality": chosen,
                    "revision": {"version": 1, "real": 0, "isRepack": False},
                },
                "languages": [{"id": 1, "name": "English"}],
                "indexerFlags": 0,
            }
            if service == "sonarr":
                file.update(seriesId=1, episodeIds=[1])
            else:
                file.update(movieId=1)
            job = api(
                "command",
                {"name": "ManualImport", "files": [file], "importMode": "copy"},
            )
            for _ in range(120):
                progress = api("command/" + str(job["id"]))
                if progress["status"] in ("completed", "failed", "aborted"):
                    break
                time.sleep(0.25)
            assert progress["status"] == "completed"
            for _ in range(25):
                if list(INBOX.glob("*.odrmjob")):
                    break
                time.sleep(0.15)
            entry = message()
            assert entry["source"] == service and entry["label"] == "odrm"
            assert entry["stamp"][2] == source.stat().st_size and entry[
                "path"
            ].startswith("/media/")
            assert (
                Path(entry["path"]).read_bytes()
                == source.read_bytes()
                == stage.read_bytes()
            )
            # Check the native library has replaced the first record. The
            # declared quality is fixture metadata, not a resolution measurement.
            (current,) = api(endpoint)
            assert current["id"] != previous_id and current["path"] == entry["path"]
            assert current["quality"]["quality"]["name"] == quality
            previous_id = current["id"]
            handoff(idx)
            assert (
                Path(entry["path"]).read_bytes()
                == source.read_bytes()
                == stage.read_bytes()
            )


def configure_nzb():
    cfg = Path("/config/nzbget.conf")
    body = cfg.read_text()
    for k, v in {
        "DestDir": "/media",
        "Extensions": "OdrmQueue",
        "Server1.Host": "127.0.0.1",
        "Server1.Port": "6791",
        "Server1.Connections": "1",
        "Server1.Encryption": "no",
        "Server1.Active": "yes",
        "Server1.Optional": "no",
        "Server1.Username": "",
        "Server1.Password": "",
        "Unpack": "no",
        "AppendCategoryDir": "yes",
        "ArticleCache": "1",
        "DiskSpace": "0",
        "CrashDump": "no",
        "PostStrategy": "sequential",
    }.items():
        if re.search("(?mi)^" + re.escape(k) + "=", body):
            body = re.sub("(?mi)^" + re.escape(k) + "=.*$", k + "=" + v, body)
        else:
            body += "\n" + k + "=" + v + "\n"
    cfg.write_text(body)


def configure_sab():
    cfg = Path("/config/sab.ini")
    Path("/media/complete").mkdir()
    ini = (
        cfg.read_text()
        .replace("complete_dir = /config/complete", "complete_dir = /media/complete")
        .replace(
            "download_dir = /config/incomplete", "download_dir = /media/incomplete"
        )
    )
    cfg.write_text(
        ini
        + """
no_dupes = 0
pre_check = 0
send_stats = 0
[servers]
[[loopback]]
host = 127.0.0.1
port = 6791
connections = 1
ssl = 0
enable = 1
[categories]
[[local]]
name = local
pp = 0
script = sabnzbd.sh
dir = local
[[ignore]]
name = ignore
pp = 0
script = sabnzbd.sh
dir = ignore
"""
    )


def nzbget(key):
    secret = base64.b64encode(("qa:" + key).encode()).decode()

    def rpc(method, *params):
        reply = call(
            "nzbget",
            "/jsonrpc",
            {"Authorization": "Basic " + secret},
            {"method": method, "params": list(params), "id": 1},
        )
        return reply["result"]

    data = base64.b64encode(Path("/sample.nzb").read_bytes()).decode()
    with app("nzbget", key):
        verify("nzbget", key)
        assert not rpc("history")
        for category in ("ignore", "local"):
            serial = rpc(
                "append",
                category + ".nzb",
                data,
                category,
                0,
                False,
                False,
                "",
                0,
                "FORCE",
                [],
            )
            assert serial > 0
            for _ in range(180):
                item = next((x for x in rpc("history") if x["NZBID"] == serial), None)
                if item:
                    break
                time.sleep(0.15)
            else:
                raise TimeoutError("NZBGet")
            assert item["Status"].startswith("SUCCESS") and item["Category"] == category
            status = "NONE" if category == "ignore" else "SUCCESS"
            assert item["ScriptStatuses"] == [{"Name": "OdrmQueue", "Status": status}]
            check_standalone("nzbget", category, Path(item["DestDir"]) / "clip.mp4")


def sabnzbd(key):
    def api(mode, **opts):
        query = urlencode({"mode": mode, "apikey": key, "output": "json", **opts})
        return call("sabnzbd", "/api?" + query, {})

    with app("sabnzbd", key):
        verify("sabnzbd", key)
        assert not api("history")["history"]["slots"]
        api("resume")
        for category in ("ignore", "local"):
            job = api(
                "addlocalfile",
                name="/sample.nzb",
                nzbname=category,
                cat=category,
                pp=0,
                script="sabnzbd.sh",
            )
            assert job["status"]
            for _ in range(230):
                done = api("history")["history"]["slots"]
                item = next((m for m in done if m["nzo_id"] in job["nzo_ids"]), None)
                if (
                    item
                    and item["status"] in ("Completed", "Failed")
                    and item.get("storage")
                ):
                    break
                time.sleep(0.15)
            else:
                raise TimeoutError("SABnzbd")
            assert (
                item["status"] == "Completed"
                and item["category"] == category
                and item["script"] == "sabnzbd.sh"
            )
            check_standalone("sabnzbd", category, Path(item["storage"]))


def check_standalone(service, category, path):
    expected = Path("/fixture/input.mp4").read_bytes()
    assert path.is_relative_to("/media") and path.read_bytes() == expected
    if category == "ignore":
        assert not list(INBOX.iterdir())
        return
    entry = message()
    assert (
        entry["source"] == service
        and entry["label"] == category
        and entry["path"] == str(path.parent)
    )
    assert entry["files"] == ([path.name] if service == "sabnzbd" else None)
    handoff()
    assert path.read_bytes() == expected


def exercise(service):
    if (
        not __debug__
        or os.getenv("ODRM_DISPOSABLE_TEST") != "1"
        or not Path("/.dockerenv").exists()
    ):
        raise SystemExit("Requires a disposable test container.")
    # Docker Desktop can create several dormant tunnel devices in an
    # isolated namespace. Only loopback may have Linux IFF_UP (bit 0).
    active = {
        name
        for _, name in socket.if_nameindex()
        if int((Path("/sys/class/net") / name / "flags").read_text(), 0) & 1
    }
    if active != {"lo"}:
        raise SystemExit("Requires isolated loopback.")
    if any(list(d.iterdir()) for d in (Path("/config"), Path("/media"), GATE, INBOX)):
        raise SystemExit("Requires fresh test directories.")
    assert (
        not Path("/srv/odrm/owner").exists() and not Path("/srv/odrm/objects").exists()
    )
    key = secrets.token_hex(16)
    if service in ("radarr", "sonarr"):
        imports(service, key)
    else:
        {"sabnzbd": sabnzbd, "nzbget": nzbget}[service](key)


def redacted_error(kind, _error, tb):
    # Never print the local request URL, script output or application credentials.
    trace = [
        (f.name, f.lineno) for f in traceback.extract_tb(tb) if f.filename == __file__
    ]
    print(f"{kind.__name__} in {trace[-3:]}", file=sys.stderr)


if __name__ == "__main__":
    sys.excepthook = redacted_error
    exercise(sys.argv[1])
