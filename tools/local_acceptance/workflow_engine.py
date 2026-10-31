"""Explicit owner-private Flowable REST settings for the local TEST API; never discovered."""

from __future__ import annotations

import json
import os
import stat
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

from .launch import ROOT
from .preflight import _unique_object

if TYPE_CHECKING:
    from agent_platform_api.runtime.local_runtime import WorkflowRuntimeConfiguration

SCHEMA_VERSION = "local-workflow-engine/1"
_MAX_BYTES = 4096
_STABLE = ("st_dev", "st_ino", "st_size", "st_mtime_ns", "st_ctime_ns", "st_mode", "st_nlink")


@dataclass(frozen=True, repr=False)
class WorkflowEngineSettings:
    base_url: str
    username: str
    password: str

    def __repr__(self) -> str:
        return "WorkflowEngineSettings(secret_material=REDACTED)"


def _text(value: object) -> str:
    if (
        not isinstance(value, str)
        or not 1 <= len(value) <= 256
        or any(ord(char) < 32 or ord(char) == 127 for char in value)
    ):
        raise ValueError()
    return value


def _loopback_url(value: object) -> str:
    text = _text(value)
    url = urlsplit(text)
    if (
        url.scheme not in ("http", "https")
        or url.hostname != "127.0.0.1"
        or url.username is not None
        or url.password is not None
        or url.port is None
        or not 1024 <= url.port <= 65535
        or url.netloc != f"127.0.0.1:{url.port}"
        or not url.path.startswith("/")
        or ".." in url.path.split("/")
        or url.query
        or url.fragment
        or "?" in text
        or "#" in text
        or "\\" in text
        or any(char.isspace() for char in text)
    ):
        raise ValueError()
    return text.rstrip("/")


def read_owner_private(path: Path, max_bytes: int = _MAX_BYTES) -> bytes:
    """Read one stable 0400/0600 single-link file in a 0700 owner directory outside ROOT."""
    if not path.is_absolute() or ".." in path.parts or path.is_relative_to(ROOT.resolve()):
        raise ValueError()
    directory = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
    descriptor = None
    try:
        for part in path.parent.parts[1:]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=directory)
            os.close(directory)
            directory = child
        parent = os.fstat(directory)
        if parent.st_uid != os.getuid() or stat.S_IMODE(parent.st_mode) != 0o700:
            raise ValueError()
        descriptor = os.open(
            path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory
        )
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_uid != os.getuid()
            or stat.S_IMODE(before.st_mode) not in (0o400, 0o600)
            or before.st_nlink != 1
            or not 1 <= before.st_size <= max_bytes
        ):
            raise ValueError()
        data = os.read(descriptor, max_bytes + 1)
        after = os.fstat(descriptor)
        if len(data) > max_bytes or any(getattr(before, f) != getattr(after, f) for f in _STABLE):
            raise ValueError()
        return data
    finally:
        if descriptor is not None:
            os.close(descriptor)
        os.close(directory)


def read_workflow_engine_file(path: Path) -> WorkflowEngineSettings:
    """Validate every byte before any engine, database or network access."""
    try:
        value = json.loads(read_owner_private(path), object_pairs_hook=_unique_object)
        if not isinstance(value, dict) or set(value) != {
            "schema_version",
            "base_url",
            "username",
            "password",
        }:
            raise ValueError()
        if value["schema_version"] != SCHEMA_VERSION:
            raise ValueError()
        return WorkflowEngineSettings(
            _loopback_url(value["base_url"]), _text(value["username"]), _text(value["password"])
        )
    except Exception:  # noqa: BLE001 - owner-private parsing failures must stay redacted
        raise ValueError("workflow_engine_configuration") from None


def workflow_runtime(dsn: str, settings: WorkflowEngineSettings) -> WorkflowRuntimeConfiguration:
    """One adapter supplies all engine ports; construction performs no network I/O."""
    adapter_root = str(ROOT / "services/workflow-adapter")
    if adapter_root not in sys.path:
        sys.path.insert(0, adapter_root)
    from agent_platform_api.runtime.local_runtime import WorkflowRuntimeConfiguration
    from workflow_adapter import WorkflowEngineAdapter

    engine = WorkflowEngineAdapter(settings.base_url, settings.username, settings.password)
    return WorkflowRuntimeConfiguration(dsn, engine, engine, engine, engine, engine)
