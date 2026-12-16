"""Validate origins without importing media encoders or optional crypto packages."""

import re
from urllib.parse import urlsplit

from .files import Invalid


def origin(url: str) -> str:
    """Origins are deployment settings. Never accept userinfo, paths or grants."""
    url = url.removesuffix("/")
    if not re.fullmatch(r"https?://[a-zA-Z0-9.-]+(?::\d{1,5})?", url):
        raise Invalid("Supply an HTTPS origin or an HTTP loopback origin.")
    parsed = urlsplit(url)
    if parsed.port == 0 or (
        parsed.scheme != "https" and parsed.hostname not in ("127.0.0.1", "localhost")
    ):
        raise Invalid("Use HTTPS outside loopback.")
    return url.lower()
