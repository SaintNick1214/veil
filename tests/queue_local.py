"""Run the actual POSIX hooks and installed CLI against a disposable synthetic library."""

from __future__ import annotations

import concurrent.futures
import fcntl
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from byte_browser import fixture
from byte_checks import ROOT

HOOKS = ROOT / "integrations/hooks"
BIN = Path(os.environ.get("ODRM_BIN", Path(sys.executable).with_name("odrm"))).resolve()


def snapshot(path):
    st = path.stat()
    return (st.st_ino, st.st_nlink, st.st_mode, st.st_mtime_ns, path.read_bytes())


class QueueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        source = Path(cls.tmp.name)
        fixture(source, seconds=2)
        cls.data = (source / "input.mp4").read_bytes()
        other = source / "other.mp4"
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-i",
                source / "input.mp4",
                "-t",
                "1",
                "-c",
                "copy",
                "-movflags",
                "+faststart",
                other,
            ],
            check=True,
        )
        cls.upgrade = other.read_bytes()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = root = Path(tmp.name).resolve()
        self.media = media = root / "Library"
        self.jobs = jobs = root / "Complete"
        self.folder = folder = jobs / "One Job"
        self.owner, self.store, self.inbox = (
            root / "private",
            root / "encrypted",
            root / "inbox",
        )
        self.db = self.owner / "queue.sqlite3"
        media.mkdir()
        folder.mkdir(parents=True)
        self.episode = media / "Private Name $'[]&; 01.mp4"
        self.movie = media / "Private Name 02.mp4"
        self.episode.write_bytes(self.data)
        self.episode.chmod(0o444)
        os.link(self.episode, self.movie)
        self.copy = folder / "Copy.mp4"
        shutil.copyfile(self.episode, self.copy)
        (folder / "skip.nfo").write_bytes(b"ignore")
        self.config = root / "queue.json"
        self.cfg = {
            "owner": str(self.owner),
            "store": str(self.store),
            "inbox": str(self.inbox),
            "attempts": 2,
            "delay": 60,
            "sources": {
                "manual": {"root": str(media)},
                "sonarr": {"root": str(media), "tags": ["odrm"]},
                "radarr": {"root": str(media), "tags": ["odrm"]},
                "sabnzbd": {
                    "root": str(jobs),
                    "categories": ["local"],
                    "standalone": True,
                },
                "nzbget": {
                    "root": str(jobs),
                    "categories": ["local"],
                    "standalone": True,
                },
            },
        }
        self.save()
        self.sonarr = {
            "Sonarr_EventType": "Download",
            "Sonarr_EpisodeFile_Path": str(self.episode),
            "Sonarr_Series_Tags": "ignore|odrm",
            "Sonarr_IsUpgrade": "False",
        }
        self.radarr = {
            "radarr_eventtype": "Download",
            "radarr_moviefile_path": str(self.movie),
            "radarr_movie_tags": "odrm",
            "radarr_isupgrade": "False",
        }
        self.sab = {
            "SAB_PP_STATUS": "0",
            "SAB_CAT": "local",
            "SAB_COMPLETE_DIR": str(folder),
            "SAB_FILES": json.dumps(["Copy.mp4", "skip.nfo"]),
        }
        self.nzb = {
            "NZBPP_TOTALSTATUS": "SUCCESS",
            "NZBPP_CATEGORY": "local",
            "NZBPP_FINALDIR": str(folder),
            "NZBPP_DIRECTORY": str(jobs / "prior"),
        }

    def save(self):
        self.config.write_text(json.dumps(self.cfg))

    def invoke(self, *args, env=None, code=0):
        environ = {
            "ODRM_BIN": str(BIN),
            "ODRM_QUEUE_CONFIG": str(self.config),
            "PATH": os.defpath,
            "LANG": "en_US.UTF-8",
            "PYTHONDONTWRITEBYTECODE": "1",
        }
        result = subprocess.run(
            [str(a) for a in args],
            check=False,
            cwd=self.root,
            env=environ | dict(env or {}),
            capture_output=True,
            text=True,
            timeout=30,
        )
        for word in (
            "Traceback",
            "ODRK2.",
            "Private Name",
            "sig=",
            "#odrm=",
            str(self.root),
        ):
            self.assertNotIn(word, result.stdout + result.stderr)
        self.assertEqual(result.returncode, code, result.stderr)
        return json.loads(result.stdout) if result.stdout else None

    def cli(self, *args, **kwargs):
        return self.invoke(BIN, "queue", *args, **kwargs)

    def hook(self, name, env, code=0):
        script = HOOKS / ("nzbget/odrm.sh" if name == "nzbget" else name + ".sh")
        return self.invoke(script, env=env, code=code)

    def test_filters_and_dry_run(self):
        assert self.cli("hook", "sonarr", "--dry-run", env=self.sonarr)["dryRun"]
        assert self.cli("enqueue", self.movie, "--dry-run")["dryRun"]
        for event in ("Test", "Grab", "Rename", "HealthIssue", "EpisodeFileDelete", ""):
            assert self.hook("sonarr", self.sonarr | {"Sonarr_EventType": event})[
                "skipped"
            ]
        assert self.hook("radarr", self.radarr | {"radarr_movie_tags": "odrm2"})[
            "skipped"
        ]
        self.hook("nzbget", self.nzb | {"NZBPP_TOTALSTATUS": "WARNING"}, 95)
        self.hook("nzbget", self.nzb | {"NZBPP_SCRIPTSTATUS": "FAILURE"}, 95)
        self.hook("nzbget", self.nzb | {"NZBPP_CATEGORY": "other"}, 95)
        assert self.hook("sabnzbd", self.sab | {"SAB_PP_STATUS": "2"})["skipped"]
        assert self.hook("sabnzbd", self.sab | {"SAB_CAT": "other"})["skipped"]
        self.cfg["sources"].pop("nzbget")
        self.cfg["sources"].pop("sabnzbd")
        self.save()
        assert self.hook("sabnzbd", self.sab)["skipped"]
        self.hook("nzbget", self.nzb, 95)
        assert not any(f.exists() for f in (self.owner, self.inbox, self.store))

    def test_across_apps_and_upgrades(self):
        baseline = [snapshot(p) for p in (self.episode, self.movie, self.copy)]
        assert self.episode.stat().st_ino != self.copy.stat().st_ino
        start = time.perf_counter()
        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
            ids = {
                result["job"]
                for result in pool.map(
                    lambda _: self.hook("sonarr", self.sonarr), range(6)
                )
            }
        assert len(ids) == 1
        print(
            f"Six simultaneous hook invocations finished in {time.perf_counter() - start:.3f}s"
        )
        self.hook("radarr", self.radarr)
        self.hook("nzbget", self.nzb, 93)
        self.hook("sabnzbd", self.sab)
        assert not self.owner.exists() and not self.store.exists()
        assert len(list(self.inbox.glob("*.odrmjob"))) == 4
        results = self.cli("work")
        assert [results[k] for k in ("completed", "created", "reused")] == [4, 1, 3], (
            results
        )
        status = self.cli("status")
        assert status["inbox"] == 0
        assert len({job["outputs"][0]["id"] for job in status["jobs"]}) == 1
        first = status["jobs"][0]["outputs"][0]
        item = self.store / (first["id"] + ".odrb")
        key = self.owner / first["keyFile"]
        for file in (key, item, self.db):
            assert not file.stat().st_mode & 0o077
        self.invoke(
            BIN, "restore", item, "--key", key, "--out", self.root / "restore.mp4"
        )
        assert (self.root / "restore.mp4").read_bytes() == self.data
        assert baseline == [snapshot(p) for p in (self.episode, self.movie, self.copy)]
        self.hook("sonarr", self.sonarr)
        assert self.cli("work")["completed"] == 0
        self.invoke(BIN, "init-signer", "--out", self.owner / "signing")
        self.invoke(
            BIN,
            "library",
            self.episode,
            "--store",
            self.store,
            "--key",
            key,
            "--signing-key",
            self.owner / "signing",
            "--watch",
            "http://127.0.0.1:8787",
            "--maps",
            self.root / "maps",
        )
        # A separate importer replaces one path, leaving the original hard link in place.
        new = self.root / "new.mp4"
        new.write_bytes(self.upgrade)
        new.replace(self.movie)
        self.hook("radarr", self.radarr | {"radarr_isupgrade": "True"})
        assert self.cli("work")["created"] == 1
        assert (
            self.episode.read_bytes() == self.data
            and self.movie.read_bytes() == self.upgrade
        )
        assert len(list(self.store.glob("*.odrb"))) == 2
        assert len(list((self.owner / "keys").glob("*.odrk"))) == 2
        print(
            "Four apps, hard links and a copy produced one object. Changed upgrade produced the second."
        )

    def test_follow_and_index(self):
        import select

        self.cfg["delay"] = 1
        self.save()
        self.hook("sonarr", self.sonarr)
        parked = self.root / "holding.mp4"
        self.episode.rename(parked)
        env = {
            "PATH": os.defpath,
            "LANG": "en_US.UTF-8",
            "ODRM_QUEUE_CONFIG": str(self.config),
        }
        with subprocess.Popen(
            [BIN, "queue", "work", "--follow", "--interval", "1"],
            cwd=self.root,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        ) as worker:

            def next_update():
                assert select.select([worker.stdout], [], [], 12)[0], (
                    "Worker did not report status"
                )
                return json.loads(worker.stdout.readline())

            try:
                assert next_update()["retry"] == 1
                parked.rename(self.episode)
                assert next_update()["created"] == 1
                self.hook("radarr", self.radarr)
                assert next_update()["reused"] == 1
            finally:
                worker.terminate()
                worker.wait(10)
            assert worker.returncode == 0 and not worker.stderr.read()
        out = self.owner / "index.json"
        self.cli("index", "--out", self.media / "private.json", code=1)
        assert self.cli("index", "--out", out)["entries"] == 2
        assert out.stat().st_mode & 0o077 == 0 and b"ODRK2." not in out.read_bytes()
        entries = json.loads(out.read_bytes())["items"]
        assert {i["path"] for i in entries} == {str(self.episode), str(self.movie)}
        assert len({i["keyFile"] for i in entries}) == 1
        self.cli("index", "--out", out, code=1)
        print(
            "Continuous worker recovered automatically, picked up a new import and stopped cleanly."
        )

    def test_scope_guards(self):
        outside = self.root / "Elsewhere.mp4"
        outside.write_bytes(self.upgrade)
        link = self.media / "link.mp4"
        link.symlink_to(outside)
        self.cli("enqueue", link, code=1)
        self.cli("enqueue", outside, code=1)
        self.hook("nzbget", self.nzb | {"NZBPP_FINALDIR": str(self.jobs)}, 94)
        for value in ('["../else.mp4"]', '["/file.mp4"]', "null", "not-json"):
            self.hook("sabnzbd", self.sab | {"SAB_FILES": value}, 1)
        self.cfg["store"] = str(self.media / "encrypted")
        self.save()
        self.cli("enqueue", self.episode, code=1)
        self.cfg["store"] = str(self.store)
        self.cfg["sources"]["nzbget"]["standalone"] = False
        self.save()
        self.hook("nzbget", self.nzb, 94)
        assert not self.inbox.exists()
        self.cfg["sources"]["nzbget"]["standalone"] = True
        self.save()
        self.cli("enqueue", self.movie)
        self.movie.rename(self.root / "preserved")
        self.movie.symlink_to(outside)
        assert self.cli("work")["retry"] == 1
        assert not list(self.store.glob("*.odrb"))
        assert outside.read_bytes() == self.upgrade
        (self.inbox / "unexpected.odrmjob").write_text("{}")
        assert self.cli("work")["invalidEvents"] == 1
        assert (self.inbox / "unexpected.odrmjob").exists()

    def test_only_declared_outputs(self):
        (self.folder / "other.mp4").write_bytes(self.upgrade)
        self.hook("sabnzbd", self.sab)
        assert self.cli("work")["created"] == 1
        job = self.cli("status")["jobs"][0]
        assert len(job["outputs"]) == 1
        # For a tool without a file list inspect only its completed job folder, skip symlinks.
        (self.folder / "unsafe.mp4").symlink_to(self.episode)
        self.hook("nzbget", self.nzb, 93)
        assert self.cli("work")["created"] == 1
        assert len(list(self.store.glob("*.odrb"))) == 2

    def test_retries_lock_and_crash_recovery(self):
        job = self.cli("enqueue", self.episode)["job"]
        parked = self.root / "paused.mp4"
        self.episode.rename(parked)
        assert self.cli("work")["retry"] == 1
        assert self.cli("work")["retry"] == 0
        current = self.cli("status")["jobs"][0]
        assert current["attempts"] == 1 and current["issue"] == "filesystem"
        self.cli("retry", job)
        assert self.cli("work")["retry"] == 1
        # Simulate elapsed backoff without sleeping.
        with sqlite3.connect(self.db) as conn:
            conn.execute("UPDATE jobs SET due=0")
        assert self.cli("work")["failed"] == 1
        parked.rename(self.episode)
        self.cli("retry", job)
        with (self.owner / "worker.lock").open("a+b") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.cli("work", code=1)
        assert self.cli("work")["created"] == 1
        # Reproduce interruption after publishing the object and before DB acknowledgement.
        initial = self.cli("status")["jobs"][0]["outputs"]
        with sqlite3.connect(self.db) as conn:
            conn.execute("DELETE FROM links")
            conn.execute("UPDATE artifacts SET object=NULL")
            conn.execute("UPDATE jobs SET state='running'")
        assert self.cli("work")["reused"] == 1
        assert self.cli("status")["jobs"][0]["outputs"] == initial
        assert len(list(self.store.glob("*.odrb"))) == 1
        target = self.store / (initial[0]["id"] + ".odrb")
        with target.open("r+b") as f:
            f.seek(-1, os.SEEK_END)
            byte = f.read(1)[0]
            f.seek(-1, os.SEEK_END)
            f.write(bytes([byte ^ 1]))
        self.cli("enqueue", self.movie)
        assert self.cli("work")["retry"] == 1
        last = self.cli("status")["jobs"][-1]
        assert not last["outputs"] and last["issue"] == "source-or-authentication"
        assert len(list(self.store.glob("*.odrb"))) == 1
        print(
            "Failure, backoff, retry, worker exclusion, interrupted commit and corrupted duplicate checked."
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
