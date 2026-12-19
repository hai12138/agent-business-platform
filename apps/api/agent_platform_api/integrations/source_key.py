"""The master key of data source credentials: its own file, never the model or site key.

Found through PLATFORM_SOURCE_CREDENTIAL_KEY_FILE (or `.local/integrations/source-credentials.key`
under the repository or a parent), a regular 0600/0400 file owned by the process user in a 0700
directory. Created only by the setup and upgrade tooling, never by the running platform."""

from __future__ import annotations

import base64
import json
import os
import stat
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID, uuid4

SCHEMA = "source-credential-key/1"
KEY_NAME = Path(".local/integrations/source-credentials.key")


class SourceKeyError(Exception):
    pass


@dataclass(frozen=True, repr=False)
class SourceKey:
    id: UUID
    key: bytes

    def __repr__(self) -> str:
        return "SourceKey(secret_material=REDACTED)"


ENVIRONMENT_FILE = "PLATFORM_SOURCE_CREDENTIAL_KEY_FILE"


def discover(start: Path | None = None) -> Path | None:
    explicit = os.environ.get(ENVIRONMENT_FILE)
    if explicit and start is None:
        path = Path(explicit)
        return path if path.is_file() else None
    base = (start or Path(__file__)).resolve()
    for directory in (base, *base.parents):
        candidate = directory / KEY_NAME
        if candidate.is_file():
            return candidate
    return None


def create(path: Path) -> SourceKey:
    """Write a new key file (setup tool only); refuses to overwrite an existing one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    key = SourceKey(uuid4(), os.urandom(32))
    body = json.dumps(
        {"schema_version": SCHEMA, "key_id": str(key.id), "key": base64.b64encode(key.key).decode()}
    )
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, "w") as handle:
        handle.write(body)
    return key


def read(path: Path) -> SourceKey:
    descriptor = None
    try:
        parent = path.parent.stat()
        if parent.st_uid != os.getuid() or stat.S_IMODE(parent.st_mode) != 0o700:
            raise ValueError("directory")
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
        info = os.fstat(descriptor)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) not in (0o400, 0o600)
            or info.st_nlink != 1
            or not 1 <= info.st_size <= 4096
        ):
            raise ValueError("file")
        value = json.loads(os.read(descriptor, 4097))
        if (
            not isinstance(value, dict)
            or set(value) != {"schema_version", "key_id", "key"}
            or value["schema_version"] != SCHEMA
        ):
            raise ValueError("content")
        key = base64.b64decode(value["key"], validate=True)
        if len(key) != 32:
            raise ValueError("length")
        return SourceKey(UUID(value["key_id"]), key)
    except Exception:
        raise SourceKeyError("source_credential_key_configuration") from None
    finally:
        if descriptor is not None:
            os.close(descriptor)
