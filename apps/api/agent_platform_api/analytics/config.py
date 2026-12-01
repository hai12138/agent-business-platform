"""Optional wiring of the projection loop; disabled when the analytics DSNs are absent."""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path

from .projection import Projection, ProjectionLoop
from .views import AnalyticsViews

WRITER_DSN = "PLATFORM_ANALYTICS_WRITER_DSN"
READER_DSN = "PLATFORM_ANALYTICS_READER_DSN"
SOURCE_DSN = "PLATFORM_ANALYTICS_SOURCE_DSN"
PLATFORM_DSN = "PLATFORM_DATABASE_URL"


def _dsn(env: Mapping[str, str], name: str) -> str:
    """`NAME` holds the DSN; `NAME_FILE` names a private file holding it (no secret in profiles)."""
    direct = env.get(name, "").strip()
    if direct:
        return direct
    path = env.get(name + "_FILE", "").strip()
    return Path(path).read_text(encoding="utf-8").strip() if path else ""


def reader_dsn(environ: Mapping[str, str] | None = None) -> str:
    return _dsn(os.environ if environ is None else environ, READER_DSN)


def writer_dsn(environ: Mapping[str, str] | None = None) -> str:
    return _dsn(os.environ if environ is None else environ, WRITER_DSN)


def build_projection_loop(environ: Mapping[str, str] | None = None) -> ProjectionLoop | None:
    """The loop needs the writer DSN; the read-only source defaults to the platform database."""
    env = os.environ if environ is None else environ
    writer = _dsn(env, WRITER_DSN)
    source = (env.get(SOURCE_DSN) or env.get(PLATFORM_DSN) or "").strip()
    if not writer or not source:
        return None
    return ProjectionLoop(Projection(source, writer), AnalyticsViews(source, writer))
