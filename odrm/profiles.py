"""Open the owner app's passphrase-encrypted provider exports for CLI use."""

from __future__ import annotations

import getpass
import json
import re
import warnings

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from .files import Invalid

FORMAT = "odrm-admin-1"
STREAM = "odrm-stream-connection-1"


def decode(record, password):
    """Match the Web Crypto format in static/keys.js. No fallback to plaintext."""
    try:
        legacy = record["format"] == STREAM
        kind = "stream" if legacy else record["kind"]
        if not legacy and (
            record["format"] != FORMAT or kind not in ("mux", "s3", "peertube")
        ):
            raise ValueError
        keys = {"salt", "iv", "sealed", "format"}
        if set(record) != (keys if legacy else keys | {"kind"}):
            raise ValueError
        salt, iv, sealed = (bytes.fromhex(record[k]) for k in ("salt", "iv", "sealed"))
        if len(salt) != 16 or len(iv) != 12 or not 16 <= len(sealed) <= 30000:
            raise ValueError
        aad = STREAM if legacy else FORMAT + "/" + kind
        key = PBKDF2HMAC(
            algorithm=hashes.SHA256(), length=32, salt=salt, iterations=600000
        ).derive(password.encode())
        data = json.loads(AESGCM(key).decrypt(iv, sealed, aad.encode("ascii")))
        if legacy:
            if (
                not isinstance(data, list)
                or len(data) != 2
                or not re.fullmatch(r"[a-f0-9]{32}", data[0])
                or not re.fullmatch(r"[!-~]{12,512}", data[1])
            ):
                raise ValueError
            return {"provider": "cloudflare", "account": data[0], "token": data[1]}
        fields = {
            "s3": ("endpoint", "region", "bucket", "access_id", "access_secret"),
            "mux": ("token_id", "token_secret", "signing_id", "signing_pem"),
            "peertube": ("endpoint", "channel", "token"),
        }
        if not isinstance(data, dict) or not all(
            isinstance(data.get(k), str) and data[k] for k in fields[kind]
        ):
            raise ValueError
        out = {k: data[k] for k in fields[kind]}
        if kind != "s3":
            out["provider"] = kind
        return out
    except (
        InvalidTag,
        TypeError,
        AttributeError,
        ValueError,
        KeyError,
        RecursionError,
    ):
        raise Invalid(
            "Cannot unlock this provider profile. Check its type and passphrase."
        ) from None


def unlock(record):
    if record.get("format") not in (FORMAT, STREAM):
        raise Invalid("Unknown encrypted provider profile.")
    # Never let getpass fall back to an echoing pipe or a command-line flag.
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            password = getpass.getpass("Provider passphrase: ")
    except (getpass.GetPassWarning, EOFError, OSError):
        raise Invalid(
            "Open the encrypted provider profile in an interactive terminal."
        ) from None
    return decode(record, password)
