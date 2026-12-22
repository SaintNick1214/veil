"""Loopback-only administration and read-only activity snapshots for the owner app."""

from __future__ import annotations

import asyncio
import json
import os
import re
import secrets
import sqlite3
import time
from contextlib import closing
from pathlib import Path

import httpx
from fastapi import Request
from fastapi.responses import FileResponse

import stream
from admin_checks import (
    LOCAL,
    PRIVATE,
    SERVICES,
    SPECS,
    CheckError,
    clean,
    queue_document,
    verify,
)
from odrm.origins import origin

ASSETS = {"admin.css", "admin.js", "sharing.js", "icons.svg"}
PHASES = {"running", "pending", "retry", "completed", "failed", "skipped"}


def queue_status(settings):
    """Never use the normal queue opener. It creates folders, locks and schema."""
    empty = {"items": [], "totals": {}, "inbox": 0}
    if not settings:
        return {**empty, "state": "unconfigured"}
    if os.name != "posix":
        return {**empty, "state": "remote"}
    try:
        owner = Path(settings["owner"])
        inbox = Path(settings["inbox"])
        database = owner / "queue.sqlite3"
        if (
            owner.resolve() != owner
            or inbox.resolve() != inbox
            or database.is_symlink()
        ):
            return {**empty, "state": "unsafe"}
        if owner.is_dir() and owner.stat().st_mode & 0o077:
            return {**empty, "state": "unsafe"}
        if inbox.is_dir():
            empty["inbox"] = sum(
                1
                for p in inbox.glob("*.odrmjob")
                if re.fullmatch(r"[a-f0-9]{64}", p.stem)
            )
        if not database.is_file():
            return {**empty, "state": "waiting"}

        def writing():
            return any(
                Path(str(database) + suffix).exists()
                for suffix in ("-journal", "-wal", "-shm")
            )

        if writing():
            return {**empty, "state": "busy"}
        before = database.stat()
        with closing(
            sqlite3.connect(
                database.as_uri() + "?mode=ro&immutable=1", uri=True, timeout=0
            )
        ) as db:
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("PRAGMA query_only=ON")
            db.execute("PRAGMA temp_store=MEMORY")
            deadline = time.monotonic() + 2
            db.set_progress_handler(lambda: int(time.monotonic() > deadline), 1000)
            if db.execute(
                "SELECT type FROM sqlite_schema WHERE name='jobs'"
            ).fetchone() != ("table",):
                return {**empty, "state": "invalid"}
            counts = dict(db.execute("SELECT state,count(*) FROM jobs GROUP BY state"))
            rows = db.execute(
                "SELECT substr(id,1,8),source,state,attempts,due,issue FROM jobs ORDER BY rowid DESC LIMIT 50"
            ).fetchall()
        after = database.stat()
        if (
            writing()
            or not os.path.samestat(before, after)
            or before.st_mtime_ns != after.st_mtime_ns
        ):
            return {**empty, "state": "busy"}
        items = []
        for job, src, state, attempts, due, issue in rows:
            if (
                state not in PHASES
                or src not in (*SERVICES, "manual")
                or not re.fullmatch("[a-f0-9]{8}", job)
                or type(attempts) != int
                or type(due) != int
            ):
                return {**empty, "state": "invalid"}
            items.append(
                {
                    "id": job,
                    "source": src,
                    "state": state,
                    "attempts": attempts,
                    "due": due,
                    "issue": issue
                    if issue in ("filesystem", "source-or-authentication", "")
                    else "worker",
                }
            )
        return {
            **empty,
            "state": "available",
            "totals": {k: v for k, v in counts.items() if k in PHASES},
            "items": items,
        }
    except (sqlite3.Error, OSError, ValueError, TypeError, RuntimeError):
        return {**empty, "state": "unreadable"}


def comparison_status(jobs):
    result = []
    for job in reversed(list(jobs.values())):
        status = job.state
        phase = status["phase"]
        issue = (
            "connection"
            if status.get("deniedRevision")
            else "check"
            if status.get("error")
            else ""
        )
        result.append(
            {
                "source": "stream" if job.attempted else "comparison",
                "id": job.ident[:8],
                "state": phase
                if phase in ("working", "failed", "ready")
                else "unknown",
                "progress": int(status["progress"]),
                "repairFrames": getattr(job, "repair", None),
                "issue": issue,
            }
        )
    return result


SHARING = {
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


issuer_tls = True


async def grant_call(issuer, token, operation, payload, *, validate=False):
    # Only a loopback Admin session can choose the destination. Never use a
    # redirect, environment proxy, cookie, or path supplied by a remote service.
    async with httpx.AsyncClient(
        trust_env=False,
        verify=issuer_tls,
        follow_redirects=False,
        timeout=10,
        headers={"Accept-Encoding": "identity"},
    ) as client:

        async def read(method, path, **options):
            async with client.stream(method, issuer + path, **options) as res:
                if res.status_code in (401, 403):
                    raise CheckError(
                        "Access denied. Check the credential, issuer and grant status."
                    )
                if res.status_code == 409:
                    raise CheckError(
                        "Already registered or changed. Reload sharing to check."
                    )
                if res.status_code == 429:
                    raise CheckError(
                        "Too many requests. Wait one minute before retrying."
                    )
                if res.status_code >= 500:
                    raise CheckError(
                        "Grant service unreachable or unavailable. Check sharing status before retrying."
                    )
                if res.status_code != 200:
                    raise CheckError(
                        "Sharing request declined. Check the asset, membership, dates and service configuration."
                    )
                data = bytearray()
                async for piece in res.aiter_raw(8192):
                    data.extend(piece)
                    if len(data) > 4 * 1024 * 1024:
                        raise CheckError("Response too large. Check the grant service.")
                return json.loads(data)

        if validate:
            info = await read("GET", "/v1/info")
            if info != {"v": 1, "issuer": issuer}:
                raise CheckError("The service version or issuer does not match.")
            client.cookies.clear()
        result = await read(
            "POST",
            "/v1/admin/" + operation,
            headers={"Authorization": "Bearer " + token},
            json={**payload, "issuer": issuer},
        )
        if operation == "status" and (
            result.get("issuer") != issuer or result.get("v") != 1
        ):
            raise CheckError("Wrong grant service.")
        return result


class Console:
    def __init__(self, lock, jobs, busy):
        self.lock, self.jobs, self.busy = lock, jobs, busy
        self.local_defaults = LOCAL.copy()
        self.sharing = None
        self.media = None
        self.pinned_issuer = None
        self.can_manage = False
        self.desktop_folder = None
        self.startup_check = None
        self.profiles = {"local": self.local_defaults.copy()}
        self.checks = {}
        self.changed = secrets.token_hex(12)

    def desktop_start(self, profile, directory, note):
        """Called once by the desktop launcher before accepting owner requests."""
        self.local_defaults = profile.copy()
        self.desktop_folder = directory
        self.startup_check = {
            "status": "verified" if directory else "error",
            "note": note,
            "checked": int(time.time()),
        }
        self.profiles["local"] = profile.copy()
        self.checks["local"] = self.startup_check.copy()

    @property
    def revision(self):
        return self.changed + "." + stream.revision

    def current(self, kind):
        if kind == "stream":
            return (
                {"account": stream.account(), "token": stream._token()}
                if stream.enabled()
                else None
            )
        return self.profiles.get(kind)

    def last_check(self, kind):
        last = self.checks.get(kind, {})
        if kind == "stream" and last.get("version") != stream.revision:
            return {}
        return last

    def view(self):
        statuses = {}
        connection = stream.settings()
        for kind in SPECS:
            # A status request never needs the Stream account or token.
            values = self.profiles.get(kind)
            if kind == "stream" and connection["enabled"]:
                values = {}
            last = self.last_check(kind)
            public = {k: v for k, v in (values or {}).items() if k not in PRIVATE}
            statuses[kind] = {
                "configured": values is not None,
                "instance": last.get("instance"),
                "fields": public,
                "status": last.get(
                    "status", "configured" if values is not None else "none"
                ),
                "checked": last.get("checked"),
                "note": last.get("note", ""),
            }
        local = statuses["local"]
        if self.desktop_folder and all(
            local["fields"].get(k) == self.local_defaults[k]
            for k in ("watch", "storage")
        ):
            local["desktop"] = {
                "folder": self.desktop_folder,
                "alternate": self.local_defaults != LOCAL,
            }
        statuses["stream"].update(source=connection["source"], hint=connection["hint"])
        return {
            "revision": self.revision,
            "issuer": self.sharing[0] if self.sharing else None,
            "media": self.media is not None and self.can_manage,
            "profiles": statuses,
            "comparisons": comparison_status(self.jobs),
        }

    async def share(self, body, error):
        op = body.get("operation")
        payload = body.get("payload", {})
        if not isinstance(payload, dict) or not isinstance(op, str):
            return error("Invalid sharing request.")
        with self.lock:
            revision = self.revision
            if body.get("revision") != revision:
                return error("Settings changed. Refresh Admin.", 409)
            profile = self.sharing
            if op == "clear":
                self.sharing = None
                self.can_manage = False
                self.changed = secrets.token_hex(12)
                return self.view()
        connecting = op == "connect"
        if connecting:
            try:
                issuer = origin(payload["issuer"])
                if self.pinned_issuer and issuer != self.pinned_issuer:
                    return error("This portal is configured for a different issuer.", 403)
                token = payload["token"]
                if not re.fullmatch("[A-Za-z0-9_-]{43}", token):
                    raise ValueError
            except (ValueError, KeyError, TypeError, AttributeError):
                return error("Supply an exact HTTPS issuer and the Admin token.")
            op, payload = "status", {}
        elif profile and op in (SHARING | {"renew-local"}):
            issuer, token = profile
            if op != "status" and not self.can_manage:
                return error("This credential is read-only.", 403)
            if op == "renew-local":
                ident = payload.get("id")
                if not self.media or not self.media.owns(issuer, ident):
                    return error("Check the local object and its issuer receipt.", 409)
                op, payload = (
                    "locator",
                    {"id": ident, "link": self.media.renewal(issuer, ident)},
                )
        else:
            return error("Connect a grant service first.")
        try:
            result = await asyncio.wait_for(
                grant_call(issuer, token, op, payload, validate=connecting), 15
            )
        except (httpx.HTTPError, asyncio.TimeoutError, ValueError) as exc:
            if isinstance(exc, CheckError):
                raise
            return error(
                "Grant service unreachable or incompatible. Check sharing status before retrying.",
                502,
            )
        if op == "status":
            # Only locally issued URLs may become preview links in the portal.
            local = self.media if result.get("canManage") is True else None
            result["exports"] = local.available(issuer) if local else {}
            result["renewable"] = []
            if local:
                result["renewable"] = await asyncio.to_thread(
                    lambda: [
                        a["id"] for a in result["assets"] if local.owns(issuer, a["id"])
                    ]
                )
        if connecting:
            with self.lock:
                if self.revision != revision:
                    return error("Settings changed. Refresh Admin.", 409)
                self.sharing = (issuer, token)
                self.can_manage = result.get("canManage") is True
                self.changed = secrets.token_hex(12)
                return {"view": self.view(), "sharing": result}
        return result

    async def handle(self, body, error):
        action, kind = body.get("action"), body.get("kind")
        if action == "sharing":
            return await self.share(body, error)
        if not isinstance(action, str):
            return error("Choose an admin action.")
        with self.lock:
            if action == "status":
                return self.view()
            if action == "jobs":
                cfg = self.profiles.get("queue")
                activity = comparison_status(self.jobs)
            elif body.get("revision") != self.revision:
                return error(
                    "Settings changed in another tab. Refresh Admin before continuing.",
                    409,
                )
            elif action == "export":
                return queue_document(self.profiles)
            elif not isinstance(kind, str) or kind not in SPECS:
                return error("Unknown connection.")
            elif action == "clear":
                if kind == "stream":
                    if self.busy():
                        return error(
                            "Wait for the current Stream operation to finish.", 409
                        )
                    stream.configure(None)
                elif kind == "local":
                    self.profiles[kind] = self.local_defaults.copy()
                else:
                    self.profiles.pop(kind, None)
                self.checks.pop(kind, None)
                if kind == "local" and self.startup_check:
                    self.checks[kind] = self.startup_check.copy()
                self.changed = secrets.token_hex(12)
                return self.view()
            elif action in ("save", "test", "recheck"):
                current = action == "recheck"
                raw = self.current(kind) if current else body.get("fields")
                instance = self.last_check(kind).get("instance") if current else None
                if raw is None:
                    return error("Set up this connection before testing it.")
                values = clean(kind, raw)
                profiles = dict(self.profiles)
                revision = self.revision
                if kind == "stream" and action == "save" and self.busy():
                    return error(
                        "Wait for the current Stream operation to finish.", 409
                    )
            else:
                return error("Unknown admin action.")
        if action == "jobs":
            return {
                "comparisons": activity,
                "queue": await asyncio.to_thread(queue_status, cfg),
            }
        try:
            state, note = await asyncio.to_thread(
                verify, kind, values, profiles, probe=action != "save"
            )
        except CheckError as exc:
            # Candidate tests never affect the saved configuration or its health.
            if not current:
                raise
            state, note = "error", str(exc)
        with self.lock:
            if self.revision != revision:
                return error(
                    "Settings changed during the check. Refresh Admin and try again.",
                    409,
                )
            if action == "test":
                return {"status": state, "note": note}
            if action == "save":
                if kind == "stream":
                    if self.busy():
                        return error(
                            "Wait for the current Stream operation to finish.", 409
                        )
                    stream.configure((values["account"], values["token"]))
                else:
                    self.profiles[kind] = values
                self.changed = secrets.token_hex(12)
            self.checks[kind] = {
                "instance": self.changed if action == "save" else instance,
                "status": state,
                "note": note,
                "checked": int(time.time()),
                "version": stream.revision,
            }
            return self.view()


def allowed(request, port, hosted):
    return (
        not hosted
        and request.client is not None
        and request.client.host in ("127.0.0.1", "::1")
        and request.headers.get("host") in (f"127.0.0.1:{port}", f"localhost:{port}")
        and not any(
            k in request.headers
            for k in (
                "forwarded",
                "x-forwarded-for",
                "x-forwarded-host",
                "x-forwarded-proto",
                "x-real-ip",
            )
        )
        and request.headers.get("sec-fetch-site", "none") in ("none", "same-origin")
    )


def install(app, *, base, port, hosted, controller, error):
    @app.get("/admin")
    @app.get("/admin/{asset}")
    async def admin_page(request: Request, asset: str = ""):
        if (
            not allowed(request, port, hosted)
            or request.url.query
            or (asset and asset not in ASSETS)
        ):
            return error("Unknown page.", 404)
        path = base / "admin" / (asset or "index.html")
        return FileResponse(path)

    @app.post("/api/admin")
    async def admin_action(request: Request):
        # The owner server guard also enforces same-origin POST and its CSRF token.
        if (
            not allowed(request, port, hosted)
            or request.url.query
            or request.headers.get("origin")
            != request.url.scheme + "://" + request.headers.get("host", "")
        ):
            return error("Admin is available in the local owner app only.", 403)
        if request.headers.get("content-type", "").split(";")[0] != "application/json":
            return error("Use the Admin form.", 415)
        data = bytearray()
        async for chunk in request.stream():
            if len(data) + len(chunk) > 131072:
                return error(
                    "This configuration exceeds the supported record size.", 413
                )
            data.extend(chunk)
        try:
            body = json.loads(data)
            if not isinstance(body, dict):
                return error("Invalid admin request.")
        except (ValueError, UnicodeError, RecursionError):
            return error("Invalid admin request.")
        try:
            return await controller.handle(body, error)
        except CheckError as exc:
            return error(str(exc), 422)
        except Exception:  # noqa: BLE001 - never reflect provider errors or submitted configuration
            return error(
                "The check could not finish. Verify the selected service and try again.",
                502,
            )

    @app.post("/api/admin/media")
    async def create_media(request: Request):
        if (
            not allowed(request, port, hosted)
            or request.url.query
            or request.headers.get("origin")
            != request.url.scheme + "://" + request.headers.get("host", "")
        ):
            return error("Open the local Admin portal.", 403)
        revision = request.headers.get("x-veil-revision")

        def current():
            return revision == controller.revision and session == controller.sharing

        session = controller.sharing
        if (
            not session
            or not controller.can_manage
            or not controller.media
            or not current()
        ):
            return error(
                "Reload Sharing and connect your service in the desktop app.", 409
            )
        try:
            return await controller.media.register(
                request, session, current, grant_call
            )
        except CheckError as exc:
            return error(str(exc), 422)
        except (ValueError, KeyError, TypeError):
            return error(
                "Check your MP4, short label, storage space and service connection. Only one encryption can run at a time.",
                422,
            )
        except Exception:  # noqa: BLE001 - never expose local paths or provider responses
            return error(
                "Could not finish encryption or registration. Reload Sharing before retrying. Check the local encoder, disk space and service.",
                502,
            )

    @app.get("/api/admin/exports/{ident}.mp4")
    async def export_media(request: Request, ident: str):
        if (
            not allowed(request, port, hosted)
            or request.url.query
            or request.headers.get("sec-fetch-site") != "same-origin"
            or not controller.sharing
            or not controller.can_manage
            or not controller.media
            or not re.fullmatch("[0-9a-f]{32}", ident)
        ):
            return error("Unknown export.", 404)
        issuer, path = controller.media.exports.get(ident, (None, None))
        if (
            issuer != controller.sharing[0]
            or not path
            or path.is_symlink()
            or not path.is_file()
        ):
            return error("Unknown export.", 404)
        return FileResponse(path, filename=path.name, media_type="video/mp4")
