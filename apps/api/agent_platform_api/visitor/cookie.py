"""The signed visitor cookie: HMAC-SHA256 over the visitor id and the issue time."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
from pathlib import Path
from uuid import UUID

COOKIE_NAME = "abp_visitor"
MAX_AGE_SECONDS = 30 * 24 * 3600
KEY_SCHEMA = "visitor-cookie-key/1"
KEY_ENV = "PLATFORM_VISITOR_KEY_FILE"
KEY_NAME = Path(".local/visitor/cookie.key")


def discover_key_file(start: Path | None = None) -> Path | None:
    """The explicit env path, else `.local/visitor/cookie.key` under the repository or a parent."""
    explicit = os.environ.get(KEY_ENV)
    if explicit and start is None:
        path = Path(explicit)
        return path if path.is_file() else None
    base = (start or Path(__file__)).resolve()
    for directory in (base, *base.parents):
        candidate = directory / KEY_NAME
        if candidate.is_file():
            return candidate
    return None


def generate_key_file(path: Path) -> None:
    """Writes a new key file (0600); refuses to overwrite an existing one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    body = json.dumps({"schema": KEY_SCHEMA, "key": base64.b64encode(os.urandom(32)).decode()})
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, "w") as handle:
        handle.write(body)


def read_key_file(path: Path) -> bytes:
    status = path.stat()
    if status.st_mode & 0o077:
        raise ValueError("visitor_key_file_permissions")
    document = json.loads(path.read_text())
    if document.get("schema") != KEY_SCHEMA:
        raise ValueError("visitor_key_file_schema")
    key = base64.b64decode(document["key"], validate=True)
    if len(key) != 32:
        raise ValueError("visitor_key_file_length")
    return key


class VisitorCookies:
    def __init__(self, key: bytes, clock: object = time.time) -> None:
        if len(key) != 32:
            raise ValueError("visitor_key_length")
        self._key, self._clock = key, clock

    def _now(self) -> int:
        return int(self._clock())  # type: ignore[operator]

    def _mac(self, payload: str) -> str:
        digest = hmac.new(self._key, payload.encode(), hashlib.sha256).digest()
        return base64.urlsafe_b64encode(digest).decode().rstrip("=")

    def issue(self, visitor: UUID) -> str:
        payload = f"{visitor.hex}.{self._now()}"
        return f"{payload}.{self._mac(payload)}"

    def read(self, value: str | None) -> UUID | None:
        """The visitor id of a genuine, unexpired cookie; otherwise None."""
        if not value or len(value) > 200:
            return None
        parts = value.split(".")
        if len(parts) != 3:
            return None
        payload = f"{parts[0]}.{parts[1]}"
        if not hmac.compare_digest(self._mac(payload), parts[2]):
            return None
        try:
            issued = int(parts[1])
            visitor = UUID(hex=parts[0])
        except ValueError:
            return None
        if not 0 <= self._now() - issued <= MAX_AGE_SECONDS:
            return None
        return visitor


def main() -> int:
    """Setup tool: `python -m agent_platform_api.visitor.cookie [path]` (default KEY_NAME)."""
    import sys

    path = Path(sys.argv[1]) if len(sys.argv) > 1 else KEY_NAME
    path.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    if path.exists():
        print("exists")
        return 0
    generate_key_file(path)
    print(f"created {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
