"""Owner-only connection checks. No upload, asset listing, reservation or installation."""

from __future__ import annotations

import copy
import json
import logging
import os
import re
import time
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

import httpx

import stream
from odrm import imports
from odrm.files import Invalid
from odrm.origins import origin
from transport import Problem

DESTINATIONS = ("local", "stream", "s3", "mux", "peertube")
SERVICES = imports.SERVICES
SPECS = {
    "local": "watch storage ttl",
    "stream": "account token",
    "s3": "endpoint bucket region access_id access_secret watch",
    "mux": "token_id token_secret signing_id signing_pem",
    "peertube": "endpoint channel token",
    "queue": "owner inbox store root attempts delay",
    "jellyfin": "endpoint maps watch storage ttl",
    "companion": "watch storage ttl",
    "sonarr": "root labels endpoint token",
    "radarr": "root labels endpoint token",
    "sabnzbd": "root labels standalone endpoint token",
    "nzbget": "root labels standalone endpoint username password",
}
PRIVATE = {
    "token",
    "account",
    "token_id",
    "token_secret",
    "signing_id",
    "signing_pem",
    "access_id",
    "access_secret",
    "username",
    "password",
}
LOCAL = {
    "watch": "http://127.0.0.1:8910",
    "storage": "http://127.0.0.1:8911",
    "ttl": "3600",
}
for logger in ("httpx", "httpcore", "botocore", "boto3", "urllib3", "s3transfer"):
    logging.getLogger(logger).setLevel(logging.CRITICAL)


class CheckError(ValueError):
    """Fixed messages only. Never interpolate provider output or user input."""


def clean(kind, fields):
    allowed = SPECS[kind].split()
    if not isinstance(fields, dict) or set(fields) - set(allowed):
        raise CheckError("Unexpected settings. Reopen the editor.")
    config = {}
    optional = (
        {"endpoint", "token", "password", "username"} if kind in SERVICES else set()
    )
    for field in allowed:
        val = fields.get(field, "")
        if field == "standalone":
            if val is not True:
                raise CheckError(
                    "Enable standalone mode only when another app does not import these files."
                )
            config[field] = True
            continue
        if not isinstance(val, str) or any(
            ord(c) < 32 for c in val if not (field == "signing_pem" and c in "\r\n")
        ):
            raise CheckError("Use plain text in each field without control characters.")
        if field != "password":
            val = val.strip()
        if not val and field not in optional:
            raise CheckError(
                "Complete all required fields before checking this profile."
            )
        if field in ("watch", "storage", "endpoint") and val:
            try:
                val = origin(val)
            except ValueError:
                raise CheckError(
                    "Enter an HTTPS origin without a path, login or query. HTTP is allowed on loopback."
                ) from None
        if field in ("ttl", "channel", "attempts", "delay"):
            if not re.fullmatch(r"[1-9][0-9]*", val):
                raise CheckError("Enter a whole number greater than zero.")
            if len(val) > 19 or int(val) > 2**63 - 1:
                raise CheckError(
                    "Choose an integer within the worker's supported range."
                )
            if field == "delay" and int(val) > (2**63 - 1 - int(time.time())) // 1024:
                raise CheckError("Choose a retry delay within the worker's time range.")
            if field == "ttl" and int(val) + int(time.time()) >= 10**16:
                raise CheckError("Choose an expiry within the signed link format.")
        if field in ("owner", "store", "inbox", "root", "maps"):
            try:
                val = imports.absolute(val).as_posix()
            except Invalid:
                raise CheckError(
                    "Use a dedicated absolute POSIX directory with no parent traversal."
                ) from None
        if field == "labels":
            parts = [x.strip() for x in val.split(",")]
            if not all(parts) or any("|" in s for s in parts):
                raise CheckError(
                    "Separate tags or categories with commas. Remove blank entries and vertical bars."
                )
            val = ", ".join(dict.fromkeys(parts))
        config[field] = val
    if kind in SERVICES:
        required = ("username", "password") if kind == "nzbget" else ("token",)
        if any(bool(config[field]) != bool(config["endpoint"]) for field in required):
            raise CheckError(
                "For a server check, supply its origin and credentials together. Leave both empty for a rule-only check."
            )
    if kind == "stream":
        config["account"] = config["account"].lower()
        if not re.fullmatch("[a-f0-9]{32}", config["account"]) or not re.fullmatch(
            r"[!-~]{12,512}", config["token"]
        ):
            raise CheckError(
                "Enter a 32-character account ID and a valid Stream token."
            )
    if kind == "s3" and (urlsplit(config["endpoint"]).hostname or "").rstrip(
        "."
    ).endswith(".r2.cloudflarestorage.com"):
        raise CheckError(
            "Use the R2 CLI with --r2-env after checking bucket privacy. The S3 editor requires ACL and policy checks."
        )
    return config


def source_rule(name, values):
    rule = {"root": values["root"]}
    if name in imports.DOWNLOADERS:
        rule.update(
            standalone=values["standalone"], categories=values["labels"].split(", ")
        )
    else:
        rule["tags"] = values["labels"].split(", ")
    return rule


def queue_document(profiles):
    q = profiles.get("queue")
    if not q:
        raise CheckError("Set up the local queue paths first.")
    sources = {"manual": {"root": q["root"]}}
    for name in SERVICES:
        if name in profiles:
            sources[name] = source_rule(name, profiles[name])
    doc = {
        "owner": q["owner"],
        "store": q["store"],
        "inbox": q["inbox"],
        "attempts": int(q["attempts"]),
        "delay": int(q["delay"]),
        "sources": sources,
    }
    try:
        imports.config_value(copy.deepcopy(doc))
    except (Invalid, TypeError, ValueError):
        raise CheckError(
            "Keep the owner, inbox and encrypted folders separate from one another and every source."
        ) from None
    for name in imports.DOWNLOADERS:
        if name in sources:
            src = Path(sources[name]["root"])
            for other in ("sonarr", "radarr"):
                if other in sources:
                    dest = Path(sources[other]["root"])
                    if src.is_relative_to(dest) or dest.is_relative_to(src):
                        raise CheckError(
                            "Keep standalone completion folders separate from the importer's library, or use just its import hook."
                        )
    if len(json.dumps(doc, ensure_ascii=False, indent=2).encode()) > 65536:
        raise CheckError(
            "The worker accepts 64 KiB of configuration. Shorten the rules before exporting."
        )
    return doc


def check_hook(name, values):
    rule = source_rule(name, values)
    label = (rule.get("tags") or rule.get("categories"))[0]
    path = str(
        PurePosixPath(values["root"])
        / ("fixture" if name in imports.DOWNLOADERS else "fixture.mp4")
    )
    if name == "nzbget":
        env = {
            "NZBPP_TOTALSTATUS": "SUCCESS",
            "NZBPP_CATEGORY": label,
            "NZBPP_DIRECTORY": path,
        }
    elif name == "sabnzbd":
        env = {
            "SAB_PP_STATUS": "0",
            "SAB_CAT": label,
            "SAB_COMPLETE_DIR": path,
            "SAB_FILES": '["fixture.mp4"]',
        }
    else:
        target = "episodefile" if name == "sonarr" else "moviefile"
        tag = "series" if name == "sonarr" else "movie"
        env = {
            name + "_eventtype": "Download",
            name + "_" + target + "_path": path,
            name + "_" + tag + "_tags": label,
        }
    event = imports.hook_input(name, rule, environ=env)
    if not event or event[:2] != (label, path):
        raise CheckError(
            "The completion event did not match this scope. Check the rule."
        )
    if values["endpoint"]:
        with httpx.Client(
            trust_env=False, follow_redirects=False, timeout=10
        ) as client:
            base = values["endpoint"]
            if name in ("sonarr", "radarr"):
                data = read(
                    client,
                    base + "/api/v3/system/status",
                    headers={"X-Api-Key": values["token"]},
                )
                valid = data.get("appName", "").lower() == name and data.get("version")
            elif name == "sabnzbd":
                # Form body keeps credentials out of URLs. This is a read operation.
                data = read(
                    client,
                    base + "/api",
                    method="POST",
                    data={
                        "mode": "get_scripts",
                        "output": "json",
                        "apikey": values["token"],
                    },
                )
                scripts = data.get("scripts", []) if isinstance(data, dict) else data
                if not isinstance(scripts, list) or "sabnzbd.sh" not in scripts:
                    raise CheckError(
                        "SABnzbd did not list sabnzbd.sh. Check the API key and script directory."
                    )
                valid = True
            else:
                data = read(
                    client,
                    base + "/jsonrpc",
                    method="POST",
                    auth=httpx.BasicAuth(values["username"], values["password"]),
                    json={"method": "version", "params": [], "id": 1},
                )
                valid = isinstance(data.get("result"), str) and bool(data["result"])
            if not valid:
                raise CheckError(
                    "Unexpected service response. Check the origin and credentials."
                )
        return (
            "verified",
            "Server responded and the scoped event matched. No hook was installed.",
        )
    return (
        "rule",
        "Synthetic event matched this rule. Server access and hook installation were not checked.",
    )


def read(client, url, method="GET", **kwargs):
    with client.stream(
        method, url, follow_redirects=False, timeout=10, **kwargs
    ) as reply:
        if reply.status_code in (401, 403):
            raise CheckError(
                "Access denied. Check the selected account and its scoped credential."
            )
        if reply.status_code == 429:
            raise CheckError("The service is rate limiting requests. Try again later.")
        if reply.status_code != 200:
            raise CheckError(
                "Unexpected HTTP response. Check the service origin and API access."
            )
        body = bytearray()
        for part in reply.iter_bytes(65536):
            body.extend(part)
            if len(body) > 1024 * 1024:
                raise CheckError(
                    "The status response was too large. Check the service origin."
                )
        data = json.loads(body)
        if not isinstance(data, (dict, list)):
            raise CheckError("Check the service address. It did not return API status.")
        return data


def bucket_check(cfg):
    from contextlib import closing

    from botocore.exceptions import BotoCoreError, ClientError

    from odrm import s3

    try:
        sdk, bucket, _ = s3.client(cfg)
        with closing(sdk):
            s3.private_bucket(sdk, bucket)
            rules = sdk.get_bucket_cors(Bucket=bucket).get("CORSRules", [])
            for rule in rules:

                def matches(key, required, rule=rule):
                    values = {v.lower() for v in rule.get(key, [])}
                    return required in values or "*" in values

                if (
                    cfg["watch"] in rule.get("AllowedOrigins", [])
                    and "GET" in rule.get("AllowedMethods", [])
                    and matches("AllowedHeaders", "range")
                    and matches("ExposeHeaders", "content-range")
                ):
                    return (
                        "verified",
                        "Owner-only bucket and Watch CORS verified. Write access and signed playback still require a delivery test.",
                    )
    except (ClientError, BotoCoreError, Invalid):
        raise CheckError(
            "Could not verify S3 policy, owner-only ACL and CORS. Check the bucket, region and scoped read permissions."
        ) from None
    raise CheckError(
        "Allow the exact Watch origin, GET and Range, and expose Content-Range in bucket CORS."
    )


def check_store(cfg):
    """Probe only public configuration and a CORS preflight. Never request an object."""
    watch, store = cfg["watch"], cfg["storage"]
    with httpx.Client(trust_env=False, follow_redirects=False, timeout=8) as client:
        with client.stream("GET", watch + "/stores.js") as response:
            if response.status_code != 200:
                raise CheckError(
                    "Watch did not return stores.js. Start the player and check its origin."
                )
            data = bytearray()
            for chunk in response.iter_bytes(8192):
                data.extend(chunk)
                if len(data) > 65536:
                    raise CheckError(
                        "Expected the static Watch configuration at this origin."
                    )
            line = bytes(data).partition(b"\n")[0]
            if not line.startswith(b"const ODRM_STORES=") or not line.endswith(b";"):
                raise CheckError(
                    "This origin did not return VEIL Watch settings. Check the player build."
                )
            trusted = json.loads(line[len(b"const ODRM_STORES=") : -1])
            if not isinstance(trusted, list) or (
                store != watch and store not in trusted
            ):
                raise CheckError(
                    "Rebuild Watch with the selected storage origin before sharing links."
                )
        headers = {
            "Origin": watch,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "Range",
        }
        with client.stream(
            "OPTIONS", store + "/objects/" + "0" * 32 + ".odrb", headers=headers
        ) as response:
            cors = response.headers
            if (
                response.status_code != 204
                or cors.get("Access-Control-Allow-Origin") != watch
                or "get"
                not in {
                    x.strip().lower()
                    for x in cors.get("Access-Control-Allow-Methods", "").split(",")
                }
                or "range"
                not in {
                    x.strip().lower()
                    for x in cors.get("Access-Control-Allow-Headers", "").split(",")
                }
                or "content-range"
                not in {
                    x.strip().lower()
                    for x in cors.get("Access-Control-Expose-Headers", "").split(",")
                }
            ):
                raise CheckError(
                    "Check the signed store and its exact Watch origin. The Range preflight failed."
                )
    return (
        "verified",
        "Watch trusts this store and the Range preflight passed. No media or signing key was read.",
    )


def verify(kind, config, profiles, *, probe=True):
    """Only the selected service may receive a request. This never publishes media."""
    try:
        if kind == "stream":
            stream.verify_connection(config["account"], config["token"])
            return (
                "verified",
                "Stream read access verified. No asset was reserved. Uploads also need edit access.",
            )
        if kind == "s3":
            return bucket_check(config)
        if kind == "mux":
            from destinations.adapters import Mux

            mux = Mux(config)
            try:
                data = read(
                    mux.client, "https://api.mux.com/system/v1/whoami", auth=mux.auth
                )["data"]
                permissions = data["permissions"]
                if (
                    not isinstance(permissions, list)
                    or "video:read" not in permissions
                    or "video:write" not in permissions
                ):
                    raise CheckError(
                        "This token needs Mux video read and write access for private delivery."
                    )
            finally:
                mux.close()
            return (
                "verified",
                "Video token permissions checked. The signing key parsed locally. Key pairing and playback still need a delivery test.",
            )
        if kind == "peertube":
            from destinations.adapters import PeerTube

            peer = PeerTube(config)
            try:
                me = read(
                    peer.client, peer.base + "/api/v1/users/me", headers=peer.auth
                )
                # The channel detail route takes a name. The authenticated
                # account already lists its own numeric upload channel IDs.
                channels = me.get("videoChannels")
                if not isinstance(channels, list) or not any(
                    isinstance(item, dict)
                    and type(item.get("id")) is int
                    and item["id"] == peer.channel
                    for item in channels
                ):
                    raise CheckError(
                        "The selected channel must belong to the signed-in PeerTube account."
                    )
            finally:
                peer.close()
            return (
                "verified",
                "Channel ownership verified. Private delivery still depends on the instance's transcode settings.",
            )
        if kind == "jellyfin":
            with httpx.Client(
                trust_env=False, follow_redirects=False, timeout=10
            ) as client:
                info = read(client, config["endpoint"] + "/System/Info/Public")
                product = info.get("productName", info.get("ProductName", ""))
                version = info.get("version", info.get("Version"))
                if "jellyfin" not in product.lower() or not version:
                    raise CheckError(
                        "Expected Jellyfin server info. Check the server origin."
                    )
            return (
                "verified",
                "Jellyfin responded. Check the Watch plugin and its read-only map mount separately.",
            )
        if kind == "queue":
            queue_document({**profiles, kind: config})
            if os.name != "posix":
                return (
                    "rule",
                    "Valid POSIX configuration. Use the Linux container for the worker.",
                )
            for field in ("owner", "inbox", "store", "root"):
                p = Path(config[field])
                if p.is_symlink() or (
                    p.exists() and (not p.is_dir() or p.resolve() != p)
                ):
                    raise CheckError(
                        "Use physical directories. Queue paths cannot follow symbolic links."
                    )
                if p.exists() and field == "owner" and p.stat().st_mode & 0o077:
                    raise CheckError(
                        "Restrict the owner folder to the worker account with mode 0700."
                    )
            ready = all(
                Path(config[key]).is_dir()
                for key in ("owner", "inbox", "store", "root")
            )
            return (
                (
                    "verified",
                    "Queue paths found and owner directory private. No files were created.",
                )
                if ready
                else (
                    "rule",
                    "Valid configuration for a worker. Some folders do not exist on this computer.",
                )
            )
        if kind in SERVICES:
            if "queue" in profiles:
                queue_document({**profiles, kind: config})
            return check_hook(kind, config)
        if probe:
            return check_store(config)
        return (
            "rule",
            "Signed link settings are valid. Use Check connection to test both origins.",
        )
    except CheckError:
        raise
    except stream.AccessDenied:
        raise CheckError(
            "Cloudflare declined access. Check the account ID and Stream read permission."
        ) from None
    except ImportError:
        raise CheckError(
            "This build lacks a provider dependency. Install the provider extras from the source setup."
        ) from None
    except (Problem, httpx.HTTPError, OSError):
        raise CheckError(
            "Could not reach the selected service. Check the origin, TLS certificate and network."
        ) from None
    except (Invalid, ValueError, TypeError, AttributeError, KeyError, OverflowError):
        raise CheckError(
            "Unexpected provider response or invalid fields. Check the selected destination and credentials."
        ) from None
