"""Explicit owner-private, non-secret connection policy; reads never activate work."""

import json
import os
import stat
from datetime import UTC, datetime
from pathlib import Path

from .probe_confirmation import ConnectionProbePolicy
from .snapshot import _unique


class ConnectionProbePolicyReader:
    policy_type: type[ConnectionProbePolicy] = ConnectionProbePolicy

    def __init__(self, path: Path) -> None:
        if not path.is_absolute() or ".." in path.parts:
            raise ValueError("connection_probe_policy_path")
        self.path = path

    def read(self) -> ConnectionProbePolicy | None:
        directory = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
        descriptor = None
        try:
            for part in self.path.parent.parts[1:]:
                next_directory = os.open(
                    part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=directory
                )
                os.close(directory)
                directory = next_directory
            parent = os.fstat(directory)
            if parent.st_uid != os.getuid() or stat.S_IMODE(parent.st_mode) != 0o700:
                return None
            descriptor = os.open(
                self.path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory
            )
            before = os.fstat(descriptor)
            if (
                not stat.S_ISREG(before.st_mode)
                or before.st_uid != os.getuid()
                or stat.S_IMODE(before.st_mode) != 0o600
                or before.st_nlink != 1
                or before.st_size > 65536
            ):
                return None
            data = bytearray()
            while len(data) <= 65536:
                chunk = os.read(descriptor, 65537 - len(data))
                if not chunk:
                    break
                data.extend(chunk)
            after = os.fstat(descriptor)
            fields = (
                "st_dev",
                "st_ino",
                "st_size",
                "st_mtime_ns",
                "st_ctime_ns",
                "st_mode",
                "st_nlink",
            )
            if len(data) > 65536 or any(getattr(before, f) != getattr(after, f) for f in fields):
                return None
            policy = self.policy_type.model_validate(json.loads(data, object_pairs_hook=_unique))
            now = datetime.now(UTC)
            if min(policy.expires_at, policy.deepseek.price_valid_until) <= now:
                return None
            return policy
        except (OSError, ValueError):
            return None
        finally:
            if descriptor is not None:
                os.close(descriptor)
            os.close(directory)
