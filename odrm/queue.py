"""One durable local consumer. Apps can write the inbox without any key access."""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import signal
import sqlite3
import threading
import time
from contextlib import closing, contextmanager
from pathlib import Path

from cryptography.exceptions import InvalidTag

from .format import Invalid, encode, read_key, regular, save_private
from .imports import MAX_MESSAGE, SERVICES, config, submit, validate
from .inputs import inputs
from .library import fingerprint, original_info
from .s3 import check_envelope

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
 id TEXT PRIMARY KEY, source TEXT NOT NULL, event BLOB NOT NULL,
 state TEXT NOT NULL DEFAULT 'pending', attempts INTEGER NOT NULL DEFAULT 0,
 due INTEGER NOT NULL DEFAULT 0, issue TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS artifacts (
 digest TEXT PRIMARY KEY, slot TEXT UNIQUE NOT NULL, object TEXT UNIQUE
);
CREATE TABLE IF NOT EXISTS links (
 job TEXT NOT NULL, digest TEXT NOT NULL, path TEXT NOT NULL, PRIMARY KEY(job, path)
);
"""


@contextmanager
def writer(owner):
    import fcntl

    with (owner / "worker.lock").open("a+b") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Invalid("A queue worker already owns this directory.") from None
        yield


def receive(cfg, db):
    rejected = 0
    for file in sorted(cfg["inbox"].glob("*.odrmjob")):
        try:
            if (
                not re.fullmatch("[0-9a-f]{64}", file.stem)
                or regular(file).st_size > MAX_MESSAGE
            ):
                raise Invalid("Invalid spool record.")
            data = file.read_bytes()
            if hashlib.sha256(data).hexdigest() != file.stem:
                raise Invalid("Invalid event identifier.")
            event = json.loads(data)
            validate(cfg, event)
        except (OSError, ValueError, RecursionError):
            # Never log contents or delete an unrecognized file.
            rejected += 1
            continue
        with db:
            db.execute(
                "INSERT OR IGNORE INTO jobs(id,source,event) VALUES(?,?,?)",
                (file.stem, event["source"], data),
            )
        file.unlink()
    return rejected


def artifact(db, cfg, source, digest):
    """Persist a key slot before encoding so a restart can adopt a finished object."""
    owner, store = cfg["owner"], cfg["store"]
    record = db.execute(
        "SELECT slot,object FROM artifacts WHERE digest=?", (digest,)
    ).fetchone()
    ident = None
    if record:
        slot, ident = record
        key = owner / "keys" / slot
        if key.exists():
            expected, _ = read_key(key)
            if ident and expected != ident:
                raise Invalid("Mismatched stored key.")
            if (store / (expected + ".odrb")).exists():
                ident = expected
            elif not ident:
                # Crash after key publication, before publishing ciphertext.
                # Keep the unused key and reserve a fresh slot.
                record = None
        elif ident:
            raise Invalid("Missing stored key.")
    if not record:
        slot = secrets.token_hex(16) + ".odrk"
        key = owner / "keys" / slot
        with db:
            db.execute(
                "INSERT OR REPLACE INTO artifacts(digest,slot) VALUES(?,?)",
                (digest, slot),
            )
    created = not ident
    if created:
        ident = encode(source, store, key)["id"]
    obj, original = original_info(store, key)
    if obj != ident or original["sha256"] != digest:
        raise Invalid("Source changed or stored object differs.")
    # Authenticate all records and hash the restored track before announcing
    # success. A duplicate may be a previously damaged or missing object.
    check_envelope(store / (ident + ".odrb"), key)
    with db:
        db.execute("UPDATE artifacts SET object=? WHERE digest=?", (ident, digest))
    return created


def drain(cfg, db):
    result = {
        "invalidEvents": receive(cfg, db),
        "completed": 0,
        "created": 0,
        "reused": 0,
        "retry": 0,
        "failed": 0,
        "skipped": 0,
    }
    with db:
        db.execute("UPDATE jobs SET state='pending' WHERE state='running'")
    jobs = db.execute(
        "SELECT id,event,attempts FROM jobs WHERE state IN ('pending','retry') AND due<=? ORDER BY rowid",
        (int(time.time()),),
    ).fetchall()
    for job, data, attempts in jobs:
        with db:
            db.execute(
                "UPDATE jobs SET state='running',attempts=attempts+1 WHERE id=?", (job,)
            )
        issues = ""
        due = 0
        digests = set()
        assignments = []
        try:
            for source in inputs(cfg, json.loads(data)):
                _, digest = fingerprint(source)
                if digest not in digests:
                    made = artifact(db, cfg, source, digest)
                    result["created" if made else "reused"] += 1
                    digests.add(digest)
                assignments.append((job, digest, str(source.path)))
            state = "completed" if digests else "skipped"
            with db:
                db.executemany(
                    "INSERT OR IGNORE INTO links(job,digest,path) VALUES(?,?,?)",
                    assignments,
                )
        except (OSError, InvalidTag, ValueError, OverflowError) as exc:
            state = "failed" if attempts + 1 >= cfg["attempts"] else "retry"
            issues = (
                "filesystem" if isinstance(exc, OSError) else "source-or-authentication"
            )
            if state == "retry":
                due = int(time.time()) + cfg["delay"] * (2 ** min(attempts, 10))
        with db:
            db.execute(
                "UPDATE jobs SET state=?,issue=?,due=? WHERE id=?",
                (state, issues, due, job),
            )
        result[state] += 1
    return result


def status(cfg, db):
    jobs = []
    for job, source, state, attempts, due, issue in db.execute(
        "SELECT id,source,state,attempts,due,issue FROM jobs ORDER BY rowid"
    ):
        rows = db.execute(
            "SELECT DISTINCT object,slot FROM artifacts JOIN links USING(digest) WHERE links.job=? ORDER BY object",
            (job,),
        )
        items = [{"id": obj, "keyFile": "keys/" + slot} for obj, slot in rows]
        jobs.append(
            {
                "job": job,
                "source": source,
                "state": state,
                "attempts": attempts,
                "due": due or None,
                "issue": issue or None,
                "outputs": items,
            }
        )
    return {"inbox": sum(1 for _ in cfg["inbox"].glob("*.odrmjob")), "jobs": jobs}


def export_index(owner, db, out):
    if not out.resolve().is_relative_to(owner.resolve()):
        raise Invalid("Save the private index inside the owner directory.")
    rows = db.execute("""SELECT jobs.id,jobs.source,links.path,artifacts.object,artifacts.slot
       FROM jobs JOIN links ON jobs.id=links.job JOIN artifacts USING(digest)
       WHERE jobs.state='completed' ORDER BY jobs.rowid,links.path""")
    items = [
        {
            "job": job,
            "source": source,
            "path": path,
            "object": obj + ".odrb",
            "keyFile": "keys/" + key,
        }
        for job, source, path, obj, key in rows
    ]
    save_private(out, json.dumps({"v": 1, "items": items}, indent=2).encode())
    return {"entries": len(items)}


def operate(cfg, args):
    owner = cfg["owner"]
    for path in (owner, cfg["inbox"], cfg["store"]):
        if path.resolve() != path:
            raise Invalid("Queue paths must use physical directories.")
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
    if owner.stat().st_mode & 0o077:
        raise Invalid("Set the owner directory to 0700.")
    with closing(sqlite3.connect(owner / "queue.sqlite3")) as db:
        db.executescript(SCHEMA)
        if args.operation == "status":
            return status(cfg, db)
        if args.operation == "index":
            return export_index(owner, db, args.out)
        with writer(owner):
            if args.operation == "retry":
                with db:
                    changed = db.execute(
                        """UPDATE jobs SET state='pending',attempts=0,due=0,issue=''
                           WHERE id=? AND state IN ('failed','retry')""",
                        (args.job,),
                    ).rowcount
                if changed != 1:
                    raise Invalid("Choose a job in retry or failed state.")
                return {"requeued": True}
            return drain(cfg, db)


def run(args):
    if os.name != "posix":
        raise Invalid("Use a POSIX worker or the Linux container.")
    cfg = config(args.config)
    if args.operation in ("enqueue", "hook"):
        return submit(cfg, args)
    previous = os.umask(0o077)
    try:
        if args.operation != "work" or not args.follow:
            return operate(cfg, args)
        if args.interval < 1:
            raise Invalid("Choose a positive polling interval in seconds.")
        stopping = threading.Event()
        previous_handler = signal.signal(signal.SIGTERM, lambda *_: stopping.set())
        try:
            while not stopping.is_set():
                stats = operate(cfg, args)
                if any(stats.values()):
                    print(json.dumps(stats, separators=(",", ":")), flush=True)
                stopping.wait(args.interval)
        finally:
            signal.signal(signal.SIGTERM, previous_handler)
        return None
    except sqlite3.Error:
        raise Invalid(
            "Queue database unavailable. Check the private local state directory."
        ) from None
    finally:
        os.umask(previous)


def register(cmd):
    cli = cmd.add_parser(
        "queue", help="queue selected completed imports for a local worker"
    )
    cli.add_argument(
        "--config",
        type=Path,
        default=os.getenv("ODRM_QUEUE_CONFIG"),
        help="JSON config or ODRM_QUEUE_CONFIG",
    )
    ops = cli.add_subparsers(dest="operation", required=True)
    hook = ops.add_parser("hook", help="accept one successful scoped event")
    hook.add_argument("source", choices=SERVICES)
    manual = ops.add_parser(
        "enqueue", help="manually submit a completed file below the manual root"
    )
    manual.add_argument("path", type=Path)
    manual.set_defaults(source="manual")
    for sub in (hook, manual):
        sub.add_argument(
            "--dry-run", action="store_true", help="validate without creating any state"
        )
    worker = ops.add_parser("work", help="drain the inbox and currently due jobs")
    worker.add_argument(
        "--follow",
        action="store_true",
        help="keep accepting events and retrying due jobs",
    )
    worker.add_argument(
        "--interval", type=int, default=5, help="seconds between drains with --follow"
    )
    index = ops.add_parser(
        "index", help="privately map input paths to completed outputs"
    )
    index.add_argument(
        "--out", type=Path, required=True, help="a new JSON file under owner"
    )
    ops.add_parser("status", help="list job state and owner-relative key paths")
    retry = ops.add_parser("retry", help="clear the backoff or failure for one job")
    retry.add_argument("job")
    cli.set_defaults(run=run)
