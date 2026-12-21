"""Owner-only storage. Open a fresh connection per transaction."""

from __future__ import annotations

import os
import secrets
import sqlite3
import stat
from contextlib import contextmanager
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from odrm.files import regular, save_private
from odrm.origins import origin

# Append migrations. Each entry is applied under BEGIN IMMEDIATE, including
# user_version. Do not use executescript (it can commit an open transaction).
MIGRATIONS = (
    (
        "CREATE TABLE settings(issuer TEXT PRIMARY KEY, check_value BLOB NOT NULL)",
        "CREATE TABLE assets(id TEXT PRIMARY KEY, name TEXT NOT NULL, sealed BLOB NOT NULL, disabled INTEGER)",
        "CREATE TABLE collections(id TEXT PRIMARY KEY, name TEXT NOT NULL)",
        """CREATE TABLE members(collection TEXT REFERENCES collections, asset TEXT REFERENCES assets,
              PRIMARY KEY(collection,asset))""",
        """CREATE TABLE grants(id TEXT PRIMARY KEY, name TEXT NOT NULL,
              collection TEXT REFERENCES collections, live INTEGER NOT NULL, expires INTEGER, revoked INTEGER)""",
        """CREATE TABLE scope(grant_id TEXT REFERENCES grants, asset TEXT REFERENCES assets,
              PRIMARY KEY(grant_id,asset))""",
        """CREATE TABLE invites(id TEXT PRIMARY KEY, grant_id TEXT REFERENCES grants, digest BLOB UNIQUE,
              expires INTEGER NOT NULL, used INTEGER, revoked INTEGER)""",
        """CREATE TABLE devices(id TEXT PRIMARY KEY, grant_id TEXT REFERENCES grants,
              invite TEXT UNIQUE REFERENCES invites, signing BLOB NOT NULL UNIQUE, wrapping BLOB NOT NULL UNIQUE,
              created INTEGER NOT NULL, revoked INTEGER)""",
        """CREATE TABLE challenges(nonce TEXT PRIMARY KEY, device TEXT REFERENCES devices,
              asset TEXT REFERENCES assets, expires INTEGER NOT NULL)""",
        "CREATE INDEX challenge_age ON challenges(expires)",
        "CREATE TABLE audit(at INTEGER NOT NULL, event TEXT NOT NULL, target TEXT, outcome TEXT NOT NULL)",
    ),
    (
        "ALTER TABLE devices ADD COLUMN last_issued INTEGER",
        "ALTER TABLE audit ADD COLUMN device TEXT",
        "CREATE INDEX device_challenges ON challenges(device)",
        "CREATE INDEX grants_by_collection ON grants(collection)",
    ),
    ("ALTER TABLE assets ADD COLUMN locator BLOB",),
    (
        """CREATE TABLE jellyfin_items(
            id TEXT PRIMARY KEY, origin TEXT NOT NULL, item TEXT NOT NULL,
            asset TEXT NOT NULL REFERENCES assets(id), durationMs INTEGER NOT NULL,
            UNIQUE(origin,item))""",
        "CREATE INDEX jellyfin_asset ON jellyfin_items(asset)",
    ),
    # Optional explicit consent scope for reading a finite Grid carrier.
    # NULL preserves the behavior of every existing invitation and device.
    ("ALTER TABLE invites ADD COLUMN frame_origins TEXT",),
)


def canonical(value):
    if (
        not isinstance(value, str)
        or origin(value) != value
        or value.endswith(":443" if value.startswith("https:") else ":80")
    ):
        raise ValueError("Expected a canonical origin")
    return value


def read_private(path: Path, size: int):
    st = regular(path)
    if st.st_size != size or (os.name == "posix" and st.st_mode & 0o077):
        raise ValueError("Invalid secret file or permissions")
    return path.read_bytes()


def seal(master, issuer, ident, data):
    iv = secrets.token_bytes(12)
    return iv + AESGCM(master).encrypt(iv, data, f"VEIL/1 {issuer} {ident}".encode())


def unseal(master, issuer, ident, data):
    return AESGCM(master).decrypt(
        data[:12], data[12:], f"VEIL/1 {issuer} {ident}".encode()
    )


@contextmanager
def transaction(path):
    db = sqlite3.connect(
        path.as_uri() + "?mode=rw", uri=True, timeout=5, isolation_level=None
    )
    try:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA secure_delete=ON")
        db.execute("PRAGMA synchronous=FULL")
        db.execute("BEGIN IMMEDIATE")
        yield db
        db.commit()
    finally:
        db.close()


def migrate(db):
    version = db.execute("PRAGMA user_version").fetchone()[0]
    if not 0 <= version <= len(MIGRATIONS):
        raise ValueError("Unsupported schema")
    for index in range(version, len(MIGRATIONS)):
        for statement in MIGRATIONS[index]:
            db.execute(statement)
        db.execute(f"PRAGMA user_version={index + 1}")


class Store:
    def __init__(self, directory, issuer, master, *, initialize=False):
        self.issuer = canonical(issuer)
        self.key = read_private(master, 32)
        directory = directory.absolute()
        if initialize:
            directory.mkdir(mode=0o700, exist_ok=True)
        st = directory.lstat()
        if not stat.S_ISDIR(st.st_mode) or (os.name == "posix" and st.st_mode & 0o077):
            raise ValueError("Use a private directory")
        self.path = directory / "grants.sqlite3"
        if initialize:
            self.path.touch(mode=0o600, exist_ok=False)
        elif regular(self.path).st_mode & 0o077 and os.name == "posix":
            raise ValueError("Insecure database")
        with transaction(self.path) as db:
            migrate(db)
            if initialize:
                db.execute(
                    "INSERT INTO settings VALUES(?,?)",
                    (issuer, seal(self.key, issuer, "check", b"VEIL")),
                )
            self.verify(db)

    def verify(self, db):
        row = db.execute("SELECT * FROM settings").fetchone()
        if (
            not row
            or row["issuer"] != self.issuer
            or unseal(self.key, self.issuer, "check", row["check_value"]) != b"VEIL"
        ):
            raise ValueError("Wrong issuer or master")

    def quarantine(self):
        """Never bring an older backup online with potentially stale grants."""
        with transaction(self.path) as db:
            self.verify(db)
            for table in ("grants", "devices", "invites"):
                db.execute(
                    f"UPDATE {table} SET revoked=CAST(strftime('%s','now') AS INTEGER) WHERE revoked IS NULL"
                )
            db.execute("UPDATE invites SET digest=NULL")
            db.execute("DELETE FROM challenges")
            db.execute("UPDATE assets SET locator=NULL")
            db.execute("DELETE FROM jellyfin_items")
            db.execute(
                "INSERT INTO audit VALUES(CAST(strftime('%s','now') AS INTEGER),'restore',NULL,'quarantine',NULL)"
            )

    def maintain(self, new_master=None):
        # Persist a new secret before touching the database. A crash leaves
        # either old or new fully usable. Never overwrite the old key file.
        new = secrets.token_bytes(32)
        if new_master:
            save_private(new_master, new)
        with transaction(self.path) as db:
            self.verify(db)
            if (
                db.execute("PRAGMA integrity_check").fetchone()[0] != "ok"
                or db.execute("PRAGMA foreign_key_check").fetchone()
            ):
                raise ValueError("Database check failed")
            for row in db.execute("SELECT id,sealed,locator FROM assets").fetchall():
                ident = row["id"]
                raw = unseal(self.key, self.issuer, ident, row["sealed"])
                if row["locator"]:
                    link = unseal(
                        self.key, self.issuer, "link/" + ident, row["locator"]
                    )
                    if new_master:
                        db.execute(
                            "UPDATE assets SET locator=? WHERE id=?",
                            (seal(new, self.issuer, "link/" + ident, link), ident),
                        )
                if new_master:
                    db.execute(
                        "UPDATE assets SET sealed=? WHERE id=?",
                        (seal(new, self.issuer, ident, raw), ident),
                    )
            if new_master:
                db.execute(
                    "UPDATE settings SET check_value=?",
                    (seal(new, self.issuer, "check", b"VEIL"),),
                )
                db.execute("DELETE FROM challenges")
        if new_master:
            self.key = new
