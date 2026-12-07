# ruff: noqa: E501
"""Private opt-in finite metadata sink; never stores exceptions or model payloads."""

import fcntl
import json
import os
import stat
import threading
from pathlib import Path

MAX_BYTES = 262144
KEEP = 8
_LOCK = threading.RLock()


class BoundedObserver:
    def __init__(self, path: Path):
        self.path = path

    def observe(self, event):
        with _LOCK:
            self._observe(event)

    def _observe(self, event):
        from agent_platform_api.provider_execution.observer import ProviderStageEvent

        if type(event) is not ProviderStageEvent:
            return
        rotate = False
        data = (json.dumps(event.projection(), separators=(",", ":")) + "\n").encode()
        descriptor = os.open(
            self.path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600
        )
        try:
            metadata = os.fstat(descriptor)
            if (
                not stat.S_ISREG(metadata.st_mode)
                or metadata.st_uid != os.getuid()
                or stat.S_IMODE(metadata.st_mode) != 0o600
                or metadata.st_nlink != 1
            ):
                return
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if os.fstat(descriptor).st_size + len(data) > MAX_BYTES:
                rotate = True
            else:
                rotate = False
                os.write(descriptor, data)
        finally:
            os.close(descriptor)
        if rotate:
            self._rotate()
            self._observe(event)

    def _rotate(self):
        """Keep the last KEEP full files (name.1 newest) instead of silently stopping at the cap."""
        for index in range(KEEP - 1, 0, -1):
            older = self.path.with_name(f"{self.path.name}.{index}")
            if older.exists():
                os.replace(older, self.path.with_name(f"{self.path.name}.{index + 1}"))
        os.replace(self.path, self.path.with_name(f"{self.path.name}.1"))
