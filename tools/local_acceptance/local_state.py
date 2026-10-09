"""Bounded private local state I/O. No secret values or paths in diagnostics."""

from __future__ import annotations

import os
import stat
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def private_directory(path: Path) -> Iterator[int]:
    if not path.is_absolute() or ".." in path.parts:
        raise ValueError("private_local_state_required")
    directory = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in path.parts[1:]:
            following = os.open(
                part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=directory
            )
            os.close(directory)
            directory = following
        info = os.fstat(directory)
        if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
            raise ValueError("private_local_state_required")
        yield directory
    finally:
        os.close(directory)


def read_private(path: Path, limit: int = 16384) -> bytes:
    with private_directory(path.parent) as directory:
        descriptor = os.open(
            path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory
        )
        try:
            before = os.fstat(descriptor)
            if (
                not stat.S_ISREG(before.st_mode)
                or before.st_uid != os.getuid()
                or stat.S_IMODE(before.st_mode) != 0o600
                or before.st_nlink != 1
                or before.st_size > limit
            ):
                raise ValueError("private_local_state_required")
            data = bytearray()
            while len(data) <= limit:
                chunk = os.read(descriptor, limit + 1 - len(data))
                if not chunk:
                    break
                data.extend(chunk)
            after = os.fstat(descriptor)
            fields = (
                "st_size",
                "st_mtime_ns",
                "st_ctime_ns",
                "st_mode",
                "st_uid",
                "st_nlink",
            )
            if len(data) > limit or any(
                getattr(before, k) != getattr(after, k) for k in fields
            ):
                raise ValueError("private_local_state_changed")
            return bytes(data)
        finally:
            os.close(descriptor)


def require_absent(path: Path) -> None:
    with private_directory(path.parent) as directory:
        try:
            os.stat(path.name, dir_fd=directory, follow_symlinks=False)
        except FileNotFoundError:
            return
        raise ValueError("fresh_local_state_required")


def write_new_private(path: Path, data: bytes) -> None:
    if len(data) > 16384:
        raise ValueError("bounded_local_state_required")
    with private_directory(path.parent) as directory:
        descriptor = os.open(
            path.name,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
            0o600,
            dir_fd=directory,
        )
        # Retain any incomplete file on failure; never retry or overwrite uncertain state.
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
