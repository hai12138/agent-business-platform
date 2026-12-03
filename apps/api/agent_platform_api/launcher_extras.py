"""Worker and API additions the local launcher (serve_agent.py) wires in; shipped with the package.

The launcher passes its own `event` recorder (kind, identity, outcome, **extra) and `finite` error
reducer, so the records are the ones it always wrote. Nothing here reads credentials or bodies."""

from __future__ import annotations

import os
import threading
import time
from collections.abc import Callable
from typing import Any

from fastapi import FastAPI

from agent_platform_api.analytics.config import build_projection_loop
from agent_platform_api.analytics.model_port import ProviderAnalyticsModelPort
from agent_platform_api.analytics.model_worker import build_model_worker
from agent_platform_api.analytics.session_wiring import analytics_session_args
from agent_platform_api.browser.wiring import browser_session_args
from agent_platform_api.datasets.model_port import ProviderDatasetAnalysisPort
from agent_platform_api.datasets.repository import PostgresDatasetRepository
from agent_platform_api.datasets.worker import DatasetWorker
from agent_platform_api.provider_execution.analytics_model import RealAnalyticsModelProvider
from agent_platform_api.provider_execution.dataset_analysis import RealDatasetAnalysisProvider

Event = Callable[..., None]
Finite = Callable[[Exception], str]
TICK_SECONDS = 1.0


def _loop(name: str, step: Callable[[], None], event: Event, finite: Finite) -> None:
    def run() -> None:
        while True:
            try:
                step()
            except Exception as error:  # noqa: BLE001 -- finite record, retried next tick
                event(name, "tick", finite(error))
            time.sleep(TICK_SECONDS)

    threading.Thread(target=run, daemon=True, name=name.replace("_", "-")).start()


def start_worker_extras(app: FastAPI, dsn: str, event: Event, finite: Finite) -> None:
    """The analytics model worker and the process-data projection, each in its own daemon thread."""
    model_worker = build_model_worker(app)
    event("analytics_model_worker", "init", "enabled" if model_worker is not None else "disabled")
    if model_worker is not None:
        worker = model_worker

        def model_step() -> None:
            if worker.run_once(1):
                event("analytics_model_worker", "tick", "ok")

        _loop("analytics_model_worker", model_step, event, finite)
    environment = os.environ | {"PLATFORM_DATABASE_URL": dsn}
    projection = build_projection_loop(environment)
    event(
        "analytics_projection",
        "init",
        "enabled" if projection is not None else "disabled",
        keys=",".join(
            sorted(k for k in os.environ if "ANALYTICS" in k or k.startswith("PLATFORM"))
        ),
    )
    if projection is not None:
        loop = projection

        def projection_step() -> None:
            projected = loop.run_once()
            failures = getattr(loop, "_failures", 0)
            if projected or failures:
                event(
                    "analytics_projection",
                    "tick",
                    "ok" if not failures else "failed",
                    projected=projected,
                    failures=failures,
                )

        _loop("analytics_projection", projection_step, event, finite)
    _start_dataset_worker(app, dsn, event, finite)


def _start_dataset_worker(app: FastAPI, dsn: str, event: Event, finite: Finite) -> None:
    services = getattr(getattr(app, "state", None), "capability_services", None)
    worker = (
        DatasetWorker(
            PostgresDatasetRepository(dsn),
            services.providers,
            port=lambda: getattr(app.state, "dataset_analysis_port", None),
        )
        if services is not None
        else None
    )
    event("dataset_worker", "init", "enabled" if worker is not None else "disabled")
    if worker is not None:
        runner = worker

        def dataset_step() -> None:
            if runner.run_once(1):
                event("dataset_worker", "tick", "ok")

        _loop("dataset_worker", dataset_step, event, finite)


def session_extras(app: FastAPI, egress: object | None, dsn: str, event: Event) -> dict[str, Any]:
    """Extra agent-session worker arguments: process analytics and the browser sandbox if set up."""
    arguments = analytics_session_args(app, egress)
    arguments.update(browser_session_args(dsn))
    event("browser_sandbox", "init", "enabled" if "browser" in arguments else "disabled")
    return arguments


def attach_api_extras(app: FastAPI, runtime: Callable[[], Any], dsn: str) -> None:
    """The model port the analytics model worker and the API read lazily."""
    app.state.analytics_model_port = ProviderAnalyticsModelPort(
        RealAnalyticsModelProvider(runtime, dsn)
    )
    app.state.dataset_analysis_port = ProviderDatasetAnalysisPort(
        RealDatasetAnalysisProvider(runtime, dsn)
    )
