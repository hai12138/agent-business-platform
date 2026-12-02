"""Production wiring of the browser tools: enabled only when a sandbox endpoint is configured."""

from __future__ import annotations

import os
from collections.abc import Mapping
from typing import Any

from .ledger import PostgresBrowserLedger
from .session import BrowserSessions
from .tools import BrowserTools


def browser_session_args(dsn: str, environ: Mapping[str, str] | None = None) -> dict[str, Any]:
    """Extra DshAgentSessionWorker arguments; empty when the sandbox is not configured."""
    env = os.environ if environ is None else environ
    endpoint = (env.get("BROWSER_SANDBOX_ENDPOINT") or "").strip()
    if not endpoint:
        return {}
    own = tuple(h.strip() for h in (env.get("BROWSER_OWN_HOSTS") or "").split(",") if h.strip())
    return {
        "browser": BrowserTools(
            BrowserSessions(endpoint, own_hosts=own), PostgresBrowserLedger(dsn)
        )
    }
