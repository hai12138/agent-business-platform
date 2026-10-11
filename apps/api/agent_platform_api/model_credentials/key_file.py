"""Read an explicitly configured, owner-private key. Never create or repair one."""

import base64
import json
import os
import stat
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from .domain import CredentialError


@dataclass(frozen=True, repr=False)
class MasterKey:
    id: UUID
    key: bytes


class MasterKeyFile:
    def __init__(self, path: Path):
        self.path = path

    def read(self) -> MasterKey:
        descriptor = None
        try:
            path = self.path
            if not path.is_absolute() or ".." in path.parts or path.resolve() != path:
                raise ValueError()
            # Production keys must be outside this repository, even its ignored directories.
            root = Path(__file__).resolve().parents[4]
            if path.is_relative_to(root):
                raise ValueError()
            parent = path.parent.stat()
            if parent.st_uid != os.getuid() or stat.S_IMODE(parent.st_mode) != 0o700:
                raise ValueError()
            descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
            before = os.fstat(descriptor)
            if (
                not stat.S_ISREG(before.st_mode)
                or before.st_uid != os.getuid()
                or stat.S_IMODE(before.st_mode) not in (0o400, 0o600)
                or before.st_nlink != 1
                or not 1 <= before.st_size <= 4096
            ):
                raise ValueError()
            data = os.read(descriptor, 4097)
            after = os.fstat(descriptor)
            if (before.st_ino, before.st_size, before.st_mtime_ns) != (
                after.st_ino,
                after.st_size,
                after.st_mtime_ns,
            ) or path.stat().st_ino != before.st_ino:
                raise ValueError()
            pairs = json.loads(data, object_pairs_hook=lambda items: items)
            if not isinstance(pairs, list) or len(pairs) != 3:
                raise ValueError()
            value = dict(pairs)
            if (
                set(value) != {"schema_version", "key_id", "key"}
                or value["schema_version"] != "model-master-key/1"
            ):
                raise ValueError()
            key = base64.b64decode(value["key"], validate=True)
            if len(key) != 32:
                raise ValueError()
            return MasterKey(UUID(value["key_id"]), key)
        except Exception:
            raise CredentialError("credential_store_configuration") from None
        finally:
            if descriptor is not None:
                os.close(descriptor)

    def __repr__(self) -> str:
        return "MasterKeyFile(secret_material=REDACTED)"
