"""Version 1 authorization policy and cryptographic operations for ODRB v2."""

from __future__ import annotations

import base64
import hashlib
import json
import re
import secrets
import sqlite3
import time
from urllib.parse import urlsplit

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ed25519, padding, rsa

from odrm.format import b64

from .store import canonical, seal, transaction, unseal

LIMIT = 16384  # JSON request and recipient response budget shared with the browser.
ID = re.compile("[0-9a-f]{32}")
OWNER = {
    "status",
    "asset",
    "disable",
    "locator",
    "pair",
    "unpair",
    "collection",
    "add",
    "remove",
    "grant",
    "invite",
    "cancel",
    "revoke",
    "disconnect",
}
PUBLIC = {"enroll", "challenge", "issue", "libraries"}


class Refused(Exception):
    def __init__(self, code="invalid", status=400):
        self.code, self.status = code, status


def require(ok, code="invalid", status=400):
    if not ok:
        raise Refused(code, status)


def decode(text, length):
    require(isinstance(text, str) and re.fullmatch("[a-zA-Z0-9_-]{1,1024}", text))
    raw = base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    require(b64(raw) == text and len(raw) == length)
    return raw


def label(body):
    value = body.get("name")
    require(
        isinstance(value, str)
        and 1 <= len(value.strip()) <= 80
        and value.isprintable()
        and not re.search(r"(?i)ODRK2\.|VEIL1 |://|#odrm=|[A-Za-z0-9_-]{43,}", value)
    )
    return value.strip()


def identifier(body, field="id"):
    value = body.get(field)
    require(isinstance(value, str) and ID.fullmatch(value))
    return value


def proof(issuer, purpose, *parts):
    # Every field has a restricted ASCII grammar. Same array as JSON.stringify.
    return json.dumps(
        ["VEIL/1", issuer, purpose, *parts], separators=(",", ":")
    ).encode()


def verify(signing, message, signature):
    try:
        ed25519.Ed25519PublicKey.from_public_bytes(signing).verify(
            decode(signature, 64), message
        )
    except InvalidSignature:
        raise Refused("proof", 403) from None


def wrapping_key(data):
    public = serialization.load_der_public_key(data)
    require(
        isinstance(public, rsa.RSAPublicKey)
        and public.key_size == 3072
        and public.public_numbers().e == 65537
        and public.public_bytes(
            serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
        )
        == data
    )
    return public


def eligible(db, device, asset, now):
    row = db.execute(
        """
        SELECT d.signing, d.wrapping, a.sealed,a.locator FROM devices d
        JOIN grants g ON g.id=d.grant_id JOIN assets a ON a.id=?
        WHERE d.id=? AND d.revoked IS NULL AND g.revoked IS NULL AND a.disabled IS NULL
        AND (g.expires IS NULL OR g.expires>?)
        AND ((g.live=0 AND EXISTS (SELECT 1 FROM scope WHERE grant_id=g.id AND asset=a.id))
          OR (g.live=1 AND EXISTS (SELECT 1 FROM members WHERE collection=g.collection AND asset=a.id)))
        """,
        (asset, device, now),
    ).fetchone()
    require(row, "denied", 403)
    return row


def status(db, issuer, now):
    def rows(sql):
        return [dict(row) for row in db.execute(sql)]

    return {
        "v": 1,
        "issuer": issuer,
        "now": now,
        "assets": rows(
            "SELECT id,name,disabled,locator IS NOT NULL AS linked FROM assets ORDER BY rowid DESC"
        ),
        "collections": rows("SELECT * FROM collections ORDER BY rowid DESC"),
        "members": rows("SELECT * FROM members"),
        "jellyfin": rows("SELECT * FROM jellyfin_items ORDER BY rowid DESC"),
        "grants": rows("SELECT * FROM grants ORDER BY rowid DESC"),
        "scope": rows("SELECT * FROM scope"),
        "invites": rows(
            "SELECT id,grant_id,expires,used,revoked FROM invites ORDER BY rowid DESC"
        ),
        "devices": rows(
            "SELECT id,grant_id,invite,created,revoked,last_issued FROM devices ORDER BY rowid DESC"
        ),
        "audit": rows("SELECT * FROM audit ORDER BY rowid DESC LIMIT 100"),
    }


def locator(store, ident, text):
    if text == "":
        return None
    require(isinstance(text, str) and 0 < len(text) <= 14000)
    parts = urlsplit(text)
    canonical(parts.scheme + "://" + parts.netloc)
    require(
        parts.path in ("", "/")
        and not parts.query
        and parts.fragment.startswith("odrm=")
    )
    fragment = parts.fragment[5:]
    require(re.fullmatch("[A-Za-z0-9_-]+", fragment))
    raw = base64.urlsafe_b64decode(fragment + "=" * (-len(fragment) % 4))
    require(b64(raw) == fragment)
    item = json.loads(raw)
    require(
        isinstance(item, dict)
        and set(item) == {"v", "id", "url"}
        and isinstance(item["url"], str)
        and item["v"] == 2
        and item["id"] == ident
    )
    url = urlsplit(item["url"])
    require(
        canonical(url.scheme + "://" + url.netloc) != store.issuer
        and not url.fragment
        and url.path.endswith("/" + ident + ".odrb")
    )
    return seal(store.key, store.issuer, "link/" + ident, text.encode())


def jellyfin_origin(value, issuer):
    origin = canonical(value)
    parts = urlsplit(origin)
    host = parts.hostname
    require(
        len(origin) <= 255
        and origin != issuer
        and not host.endswith(".")
        and (parts.scheme == "https" or host == "127.0.0.1")
    )
    return origin


def direct_items(db, grant):
    # Explicit publications for this one video only. A collection invite
    # must not reveal a membership list or a library inventory.
    rows = db.execute(
        """SELECT j.origin,j.item,j.asset,j.durationMs FROM jellyfin_items j
        JOIN assets a ON a.id=j.asset JOIN scope s ON s.asset=j.asset
        JOIN grants g ON g.id=s.grant_id
        WHERE g.id=? AND g.collection IS NULL AND g.live=0
        AND a.disabled IS NULL AND a.locator IS NOT NULL ORDER BY j.origin,j.item""",
        (grant,),
    )
    return [dict(row) for row in rows]


def fits_enrollment(payload):
    """Check the actual UTF-8 wire size before issuing or consuming an invite."""
    require(len(json.dumps(payload, separators=(",", ":")).encode()) <= LIMIT, "size", 413)


def deployment(db, store, grant, frames=None):
    """Public origins only. Never send a locator or credentials in this descriptor."""
    require(store.issuer.startswith("https://"))
    jellyfin_origin(store.issuer, None)
    rows = db.execute(
        """SELECT DISTINCT a.id, a.locator FROM assets a JOIN grants g ON g.id=?
        WHERE a.disabled IS NULL AND a.locator IS NOT NULL AND
        ((g.live=0 AND EXISTS (SELECT 1 FROM scope s WHERE s.grant_id=g.id AND s.asset=a.id))
        OR (g.live=1 AND EXISTS (SELECT 1 FROM members m WHERE m.collection=g.collection AND m.asset=a.id)))""",
        (grant,),
    )
    stores = set()
    for asset, sealed in rows:
        link = unseal(store.key, store.issuer, "link/" + asset, sealed).decode()
        encoded = urlsplit(link).fragment[5:]
        url = urlsplit(
            json.loads(base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)))[
                "url"
            ]
        )
        stores.add(jellyfin_origin(url.scheme + "://" + url.netloc, store.issuer))
        require(len(stores) <= 1)
    storage = stores.pop() if stores else None
    origins = sorted({p["origin"] for p in direct_items(db, grant)})
    require(
        (storage is not None or (frames is not None and not origins))
        and storage not in origins
        and all(o.startswith("https://") for o in origins)
        and (storage is None or storage.startswith("https://"))
    )
    info = {"issuer": store.issuer, "store": storage, "origins": origins}
    if frames is not None:
        # No inventory or site-specific item IDs are needed for optical
        # discovery. Only an individual video has a local exact match.
        require(isinstance(frames, list) and frames)
        require(
            db.execute(
                """SELECT 1 FROM grants g JOIN scope s ON g.id=s.grant_id
            JOIN assets a ON s.asset=a.id WHERE g.id=? AND g.collection IS NULL
            AND g.live=0 AND a.disabled IS NULL""",
                (grant,),
            ).fetchone()
        )
        approved = [jellyfin_origin(o, store.issuer) for o in frames]
        require(all(o.startswith("https://") for o in approved))
        require(approved == sorted(set(approved)))
        info["frames"] = approved
    return info


def manage(db, store, op, data, now):
    new = secrets.token_hex(16)
    if op == "asset":
        fields = data["key"].strip().split(".")
        require(len(fields) == 3 and fields[0] == "ODRK2" and ID.fullmatch(fields[1]))
        new = fields[1]
        encrypted = seal(store.key, store.issuer, new, decode(fields[2], 32))
        db.execute(
            "INSERT INTO assets VALUES(?,?,?,NULL,?)",
            (new, label(data), encrypted, locator(store, new, data.get("link", ""))),
        )
    elif op == "locator":
        new = identifier(data)
        require(
            db.execute(
                "UPDATE assets SET locator=? WHERE id=? AND disabled IS NULL",
                (locator(store, new, data["link"]), new),
            ).rowcount
        )
    elif op == "pair":
        require(set(data) == {"issuer", "origin", "item", "asset", "durationMs"})
        origin = jellyfin_origin(data["origin"], store.issuer)
        item, asset = identifier(data, "item"), identifier(data, "asset")
        ms = data["durationMs"]
        require(type(ms) is int and 0 < ms < 2**53)
        require(
            db.execute(
                "SELECT 1 FROM assets WHERE id=? AND disabled IS NULL AND locator IS NOT NULL",
                (asset,),
            ).fetchone()
        )
        db.execute(
            "INSERT INTO jellyfin_items VALUES(?,?,?,?,?)",
            (new, origin, item, asset, ms),
        )
    elif op == "unpair":
        new = identifier(data)
        require(
            db.execute("DELETE FROM jellyfin_items WHERE id=?", (new,)).rowcount,
            "conflict",
            409,
        )
    elif op == "collection":
        db.execute("INSERT INTO collections VALUES(?,?)", (new, label(data)))
    elif op in {"add", "remove"}:
        collection, asset = identifier(data, "collection"), identifier(data, "asset")
        if op == "add":
            require(
                db.execute(
                    "SELECT 1 FROM assets WHERE id=? AND disabled IS NULL", (asset,)
                ).fetchone()
            )
            db.execute("INSERT INTO members VALUES(?,?)", (collection, asset))
        else:
            require(
                db.execute(
                    "DELETE FROM members WHERE collection=? AND asset=?",
                    (collection, asset),
                ).rowcount
            )
        return {"id": collection}
    elif op == "grant":
        collection, expires, live = (
            data.get("collection"),
            data.get("expires"),
            data.get("live", False),
        )
        require(
            type(live) is bool
            and (expires is None or type(expires) is int and now < expires < 2**53)
        )
        if collection is not None:
            identifier(data, "collection")
            require("asset" not in data)
            assets = [
                r[0]
                for r in db.execute(
                    """SELECT id FROM assets JOIN members ON asset=id
                WHERE collection=? AND disabled IS NULL""",
                    (collection,),
                )
            ]
            require(assets, "empty")
        else:
            require(not live)
            assets = [identifier(data, "asset")]
            require(
                db.execute(
                    "SELECT 1 FROM assets WHERE id=? AND disabled IS NULL", assets
                ).fetchone()
            )
        db.execute(
            "INSERT INTO grants VALUES(?,?,?,?,?,NULL)",
            (new, label(data), collection, live, expires),
        )
        if not live:
            db.executemany("INSERT INTO scope VALUES(?,?)", [(new, a) for a in assets])
    elif op == "invite":
        grant = identifier(data)
        ttl = data.get("ttl", 3600)
        require(type(ttl) is int and 60 <= ttl <= 604800)
        row = db.execute(
            "SELECT expires FROM grants WHERE id=? AND revoked IS NULL", (grant,)
        ).fetchone()
        require(row and (not row[0] or row[0] > now), "denied", 403)
        token = secrets.token_urlsafe(32)
        until = min(now + ttl, row[0] or now + ttl)
        frames = data.get("frames")
        if "frames" in data:
            require(data.get("standard") is True and frames is not None)
        db.execute(
            "INSERT INTO invites(id,grant_id,digest,expires,frame_origins) VALUES(?,?,?,?,?)",
            (
                new,
                grant,
                hashlib.sha256(token.encode()).digest(),
                until,
                json.dumps(frames) if frames is not None else None,
            ),
        )
        result = {
            "id": new,
            "expires": until,
            "invite": f"VEIL1 {store.issuer} {token}",
        }
        if data.get("standard") is True:
            info = deployment(db, store, grant, frames)
            public = b64(json.dumps(info, separators=(",", ":")).encode())
            require(len(public) <= 10000)
            # Both the future device ID and the optional video ID are 32 hex digits.
            preview = {"id": "0"*32, "grant": grant, "deployment": info,
                       "jellyfin": direct_items(db, grant)}
            if frames or preview["jellyfin"]:
                preview["asset"] = "0"*32
            fits_enrollment(preview)
            result["standard"] = f"veil://grant/v2#{public}!{token}"
        return result
    else:
        new = identifier(data)
        statement = {
            "disable": "UPDATE assets SET disabled=? WHERE id=? AND disabled IS NULL",
            "cancel": "UPDATE invites SET revoked=?,digest=NULL WHERE id=? AND revoked IS NULL AND used IS NULL",
            "revoke": "UPDATE grants SET revoked=? WHERE id=? AND revoked IS NULL",
            "disconnect": "UPDATE devices SET revoked=? WHERE id=? AND revoked IS NULL",
        }[op]
        require(db.execute(statement, (now, new)).rowcount, "conflict", 409)
        if op == "revoke":
            db.execute(
                "UPDATE invites SET revoked=?,digest=NULL WHERE grant_id=? AND used IS NULL AND revoked IS NULL",
                (now, new),
            )
    return {"id": new}


def enroll(db, issuer, data, now):
    token = data["token"]
    decode(token, 32)
    row = db.execute(
        """SELECT i.id,i.grant_id FROM invites i JOIN grants g ON g.id=i.grant_id
          WHERE i.digest=? AND i.used IS NULL AND i.revoked IS NULL AND i.expires>?
          AND g.revoked IS NULL AND (g.expires IS NULL OR g.expires>?)""",
        (hashlib.sha256(token.encode()).digest(), now, now),
    ).fetchone()
    require(row, "invite", 403)
    signing = decode(data["signing"], 32)
    wrapping = decode(data["wrapping"], 422)
    verify(
        signing,
        proof(issuer, "enroll", token, data["signing"], data["wrapping"]),
        data["signature"],
    )
    wrapping_key(wrapping)
    device = secrets.token_hex(16)
    db.execute(
        """INSERT INTO devices(id,grant_id,invite,signing,wrapping,created)
                  VALUES(?,?,?,?,?,?)""",
        (device, row["grant_id"], row["id"], signing, wrapping, now),
    )
    db.execute("UPDATE invites SET digest=NULL,used=? WHERE id=?", (now, row["id"]))
    # A direct grant can bootstrap Watch without a second paste. Collections
    # never disclose membership. Signed read URLs still require a new proof.
    result = {"id": device, "grant": row["grant_id"]}
    linked = db.execute(
        """SELECT s.asset FROM scope s JOIN grants g ON g.id=s.grant_id
        JOIN assets a ON a.id=s.asset
        WHERE g.id=? AND g.collection IS NULL AND g.live=0
        AND a.disabled IS NULL AND a.locator IS NOT NULL""",
        (row["grant_id"],),
    ).fetchone()
    if linked:
        result["asset"] = linked["asset"]
    return result


def recipient(db, store, op, data, now):
    issuer = store.issuer
    if op == "libraries":
        row = db.execute(
            """SELECT i.grant_id FROM invites i JOIN grants g ON g.id=i.grant_id
              WHERE i.digest=? AND i.used IS NULL AND i.revoked IS NULL AND i.expires>?
              AND g.revoked IS NULL AND (g.expires IS NULL OR g.expires>?)""",
            (decode(data["digest"], 32), now, now),
        ).fetchone()
        require(row, "invite", 403)
        return {
            "origins": sorted({p["origin"] for p in direct_items(db, row["grant_id"])})
        }
    if op == "enroll":
        result = enroll(db, issuer, data, now)
        frames = db.execute(
            "SELECT i.frame_origins FROM invites i JOIN devices d ON d.invite=i.id WHERE d.id=?",
            (result["id"],),
        ).fetchone()[0]
        # A frame invitation cannot be downgraded to an unscoped legacy
        # enrollment by reformatting its one-time code.
        require(not frames or "deployment" in data, "conflict", 409)
        if "deployment" in data:
            expected = deployment(
                db, store, result["grant"], json.loads(frames) if frames else None
            )
            require(
                data.get("jellyfin") == "direct-v1" and data["deployment"] == expected,
                "conflict",
                409,
            )
            result["deployment"] = expected
            if frames and "asset" not in result:
                # Imported offline objects may have no signed storage link.
                # Convey only the exact direct asset to the consenting client.
                result["asset"] = db.execute(
                    "SELECT asset FROM scope WHERE grant_id=?", (result["grant"],)
                ).fetchone()[0]
        if data.get("jellyfin") == "direct-v1":
            result["jellyfin"] = direct_items(db, result["grant"])
            require(
                data.get("origins")
                == sorted({p["origin"] for p in result["jellyfin"]}),
                "conflict",
                409,
            )
        # A changed library must not consume an invitation on a response
        # that the recipient cannot read. A refusal rolls back enrollment.
        fits_enrollment(result)
        return result
    device, asset = identifier(data, "device"), identifier(data, "asset")
    row = eligible(db, device, asset, now)
    if op == "challenge":
        db.execute("DELETE FROM challenges WHERE expires<=?", (now,))
        require(
            db.execute(
                "SELECT count(*) FROM challenges WHERE device=?", (device,)
            ).fetchone()[0]
            < 16,
            "busy",
            429,
        )
        nonce = secrets.token_urlsafe(32)
        db.execute(
            "INSERT INTO challenges VALUES(?,?,?,?)", (nonce, device, asset, now + 60)
        )
        return {"nonce": nonce}
    nonce = data["nonce"]
    decode(nonce, 32)
    # A publication is a discovery hint, never an authorization. Bind the
    # optional publication to this existing one-use proof and recheck it
    # under the same transaction as grant eligibility and key issuance.
    extra = ()
    if "transport" in data:
        # Request only the one wrapped key. The direct reader never needs a
        # signed storage URL and does not disclose which site is playing.
        require(data["transport"] == "frames-v1" and "jellyfin" not in data)
        require(
            db.execute(
                """SELECT 1 FROM devices d JOIN invites i ON i.id=d.invite
                JOIN grants g ON g.id=d.grant_id WHERE d.id=? AND g.collection IS NULL
                AND i.frame_origins IS NOT NULL""",
                (device,),
            ).fetchone(),
            "denied",
            403,
        )
        extra = ("frames-v1",)
    elif "jellyfin" in data:
        pair = data["jellyfin"]
        require(
            isinstance(pair, dict) and set(pair) == {"origin", "item", "durationMs"}
        )
        origin, item = jellyfin_origin(pair["origin"], issuer), identifier(pair, "item")
        ms = pair["durationMs"]
        require(type(ms) is int and 0 < ms < 2**53)
        require(
            db.execute(
                """SELECT 1 FROM jellyfin_items j JOIN devices d ON d.id=?
               JOIN grants g ON g.id=d.grant_id WHERE g.collection IS NULL
               AND j.origin=? AND j.item=? AND j.asset=? AND j.durationMs=?""",
                (device, origin, item, asset, ms),
            ).fetchone(),
            "denied",
            403,
        )
        extra = ("jellyfin-direct-v1", origin, item, ms)
    message = proof(issuer, "issue", device, asset, nonce, *extra)
    verify(row["signing"], message, data["signature"])
    require(
        db.execute(
            "DELETE FROM challenges WHERE nonce=? AND device=? AND asset=? AND expires>?",
            (nonce, device, asset, now),
        ).rowcount,
        "proof",
        403,
    )
    raw = unseal(store.key, issuer, asset, row["sealed"])
    wrapped = wrapping_key(row["wrapping"]).encrypt(
        raw,
        padding.OAEP(
            mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=message
        ),
    )
    db.execute("UPDATE devices SET last_issued=? WHERE id=?", (now, device))
    result = {"wrapped": b64(wrapped)}
    if row["locator"] and "transport" not in data:
        result["link"] = unseal(
            store.key, issuer, "link/" + asset, row["locator"]
        ).decode()
    return result


def execute(store, op, data):
    require(op in PUBLIC | OWNER and isinstance(data, dict))
    require(data.get("issuer") == store.issuer, "issuer", 403)
    with transaction(store.path) as db:
        store.verify(db)
        now = int(time.time())
        if op == "status":
            return status(db, store.issuer, now)
        db.execute("SAVEPOINT operation")
        failure = None
        try:
            if op in OWNER:
                result = manage(db, store, op, data, now)
            else:
                result = recipient(db, store, op, data, now)
        except Refused as exc:
            failure = exc
        except sqlite3.IntegrityError:
            failure = Refused("conflict", 409)
        except (ValueError, TypeError, KeyError, AttributeError, OverflowError):
            failure = Refused()
        if failure:
            db.execute("ROLLBACK TO operation")
        # Never audit supplied free text, credentials, links, tokens or proofs.
        target = None if failure else result.get("id")
        device = None
        if op in {"challenge", "issue"}:
            for field, table in (("asset", "assets"), ("device", "devices")):
                value = data.get(field)
                if (
                    isinstance(value, str)
                    and ID.fullmatch(value)
                    and db.execute(
                        f"SELECT 1 FROM {table} WHERE id=?", (value,)
                    ).fetchone()
                ):
                    if field == "asset":
                        target = value
                    else:
                        device = value
        if op != "challenge" or failure:
            db.execute(
                "INSERT INTO audit VALUES(?,?,?,?,?)",
                (now, op, target, failure.code if failure else "ok", device),
            )
            db.execute(
                "DELETE FROM audit WHERE rowid <= (SELECT max(rowid) FROM audit)-10000"
            )
    if failure:
        raise failure
    return result
