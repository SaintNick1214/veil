"""Shared filesystem primitives for owner tools and credential-free submitters."""

from __future__ import annotations

import os
import stat
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import BinaryIO


class Invalid(ValueError):
    """An expected input or format error safe to report to the operator."""


@contextmanager
def output(path: Path) -> Iterator[BinaryIO]:
    """Stage in the destination directory. Atomically publish without clobber."""
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if path.exists() or path.is_symlink():
        raise Invalid("Destination exists. Choose a new output.")
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".odrm-")
    try:
        with os.fdopen(fd, "w+b") as f:
            yield f
            f.flush()
            os.fsync(f.fileno())
        os.link(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)


def save_private(path: Path, data: bytes) -> None:
    with output(path) as dest:
        dest.write(data)


def regular(path: Path) -> os.stat_result:
    st = path.stat(follow_symlinks=False)
    if not stat.S_ISREG(st.st_mode) or not st.st_size:
        raise Invalid("Choose a regular, nonempty, non-symlink file.")
    return st
