"""Pin a read-only input descriptor beneath a trusted, non-symlinked POSIX root."""

from __future__ import annotations

import os
import stat
from contextlib import contextmanager
from pathlib import Path

from .format import Invalid
from .imports import DOWNLOADERS, MEDIA, stamp, validate


@contextmanager
def opened(root, path, *, directory=False):
    if not hasattr(os, "O_NOFOLLOW") or root.resolve() != root:
        raise Invalid("Use a physical POSIX input root.")
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    components = path.relative_to(root).parts
    fd = os.open(root, flags | os.O_DIRECTORY)
    try:
        for i, part in enumerate(components):
            if part in (".", ".."):
                raise Invalid("Unsafe path component.")
            mode = os.O_DIRECTORY if directory or i < len(components) - 1 else 0
            child = os.open(part, flags | mode, dir_fd=fd)
            os.close(fd)
            fd = child
        if not directory and not stat.S_ISREG(os.fstat(fd).st_mode):
            raise Invalid("Input must be a regular file.")
        yield fd
    finally:
        os.close(fd)


class Pinned:
    """Minimal read-only source for the original encoder and SHA-256 pass."""

    def __init__(self, fd, path):
        self.fd, self.path, self.suffix = fd, path, path.suffix

    def stat(self, *, follow_symlinks=False):
        return os.fstat(self.fd)

    def open(self, mode):
        if mode != "rb":
            raise Invalid("Inputs are read-only.")
        os.lseek(self.fd, 0, os.SEEK_SET)
        return os.fdopen(os.dup(self.fd), "rb")


def folder_files(fd, files):
    if files is not None:
        yield from (Path(item) for item in sorted(set(files)))
        return

    def failed(exc):
        raise exc

    for base, dirs, names, sub in os.fwalk(
        ".", dir_fd=fd, follow_symlinks=False, onerror=failed
    ):
        dirs.sort()
        for name in sorted(names):
            if stat.S_ISREG(os.stat(name, dir_fd=sub, follow_symlinks=False).st_mode):
                yield Path(base) / name


def inputs(cfg, event):
    root, path = validate(cfg, event)
    folder = event["source"] in DOWNLOADERS
    with opened(root, path, directory=folder) as fd:
        if stamp(os.fstat(fd)) != event["stamp"]:
            raise Invalid("Completed item changed. Submit its new import event.")
        if folder:
            for relative in folder_files(fd, event["files"]):
                if relative.suffix.lower() not in MEDIA:
                    continue
                # A replaced job directory must not redirect the original event.
                if stamp(path.lstat()) != event["stamp"]:
                    raise Invalid("Job directory changed.")
                with opened(root, path / relative) as src:
                    before = stamp(os.fstat(src))
                    yield Pinned(src, path / relative)
                    with opened(root, path / relative) as now:
                        if before != stamp(os.fstat(now)):
                            raise Invalid("Job file changed.")
        elif path.suffix.lower() in MEDIA:
            yield Pinned(fd, path)
        with opened(root, path, directory=folder) as now:
            if stamp(os.fstat(now)) != event["stamp"]:
                raise Invalid("Input replaced during processing.")
