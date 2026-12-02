"""Production wiring of the browser tools: enabled only when a sandbox endpoint is configured.

The endpoint comes from the environment, or from `.local/browser/sandbox.json` (found under the
repository or one of its parents, like the analytics DSN files):
`{"endpoint": "ws://127.0.0.1:19460/", "own_hosts": "localhost,127.0.0.1"}`."""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from . import site_key
from .actions_worker import BrowserActionWorker
from .grants import TaskGrants
from .ledger import PostgresBrowserLedger
from .pending import PendingActions
from .session import BrowserSessions
from .site_accounts import SiteAccountStore
from .takeover import Takeovers
from .takeover_worker import TakeoverWorker
from .tools import BrowserTools
from .uploads import AttachmentFiles

CONFIG_NAME = Path(".local/browser/sandbox.json")


def discover_config(start: Path | None = None) -> dict[str, str]:
    base = (start or Path(__file__)).resolve()
    for directory in (base, *base.parents):
        candidate = directory / CONFIG_NAME
        if candidate.is_file():
            try:
                raw = json.loads(candidate.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return {}
            if isinstance(raw, dict):
                return {
                    "BROWSER_SANDBOX_ENDPOINT": str(raw.get("endpoint", "")),
                    "BROWSER_OWN_HOSTS": str(raw.get("own_hosts", "")),
                }
    return {}


def site_key_path() -> Path | None:
    return site_key.discover()


def browser_session_args(dsn: str, environ: Mapping[str, str] | None = None) -> dict[str, Any]:
    """Extra DshAgentSessionWorker arguments; empty when the sandbox is not configured."""
    env = dict(discover_config()) if environ is None else dict(environ)
    for name in ("BROWSER_SANDBOX_ENDPOINT", "BROWSER_OWN_HOSTS"):
        if environ is None and os.environ.get(name):
            env[name] = os.environ[name]
    endpoint = (env.get("BROWSER_SANDBOX_ENDPOINT") or "").strip()
    if not endpoint:
        return {}
    own = tuple(h.strip() for h in (env.get("BROWSER_OWN_HOSTS") or "").split(",") if h.strip())
    key_path = site_key_path()
    pending = PendingActions(dsn, key_path)
    ledger = PostgresBrowserLedger(dsn)
    uploads = AttachmentFiles(dsn)
    takeovers = Takeovers(dsn, key_path)
    grants = TaskGrants(dsn)

    def reclaimed(conversation: Any) -> None:
        pending.invalidate_conversation(conversation)
        takeovers.end_conversation(conversation)
        grants.end_conversation(conversation)

    sessions = BrowserSessions(endpoint, own_hosts=own, on_close=reclaimed)
    accounts = SiteAccountStore(dsn, key_path) if key_path is not None else None
    BrowserActionWorker(sessions, pending, ledger, uploads).start()
    TakeoverWorker(sessions, takeovers, ledger).start()
    return {
        "browser": BrowserTools(sessions, ledger, accounts, pending, uploads, takeovers, grants)
    }
