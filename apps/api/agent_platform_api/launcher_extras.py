"""Worker and API additions the local launcher (serve_agent.py) wires in; shipped with the package.

The launcher passes its own `event` recorder (kind, identity, outcome, **extra) and `finite` error
reducer, so the records are the ones it always wrote. Nothing here reads credentials or bodies."""

from __future__ import annotations

import json
import os
import stat
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from fastapi import FastAPI

from agent_platform_api.analytics.config import build_projection_loop
from agent_platform_api.analytics.model_port import ProviderAnalyticsModelPort
from agent_platform_api.analytics.model_worker import build_model_worker
from agent_platform_api.analytics.session_wiring import analytics_session_args
from agent_platform_api.browser.wiring import browser_session_args
from agent_platform_api.data_spaces.service import DataSpaceService
from agent_platform_api.data_spaces.store import DataSpaceStore
from agent_platform_api.data_spaces.tools import DataTableTools
from agent_platform_api.dataqa.model_port import ProviderDataQaModelPort
from agent_platform_api.dataqa.worker import build_dataqa_worker
from agent_platform_api.datasets.model_port import ProviderDatasetAnalysisPort
from agent_platform_api.datasets.repository import PostgresDatasetRepository
from agent_platform_api.datasets.sync_worker import build_sync_worker
from agent_platform_api.datasets.worker import DatasetWorker
from agent_platform_api.integrations.settings import IntegrationSettings
from agent_platform_api.provider_execution.analytics_model import RealAnalyticsModelProvider
from agent_platform_api.provider_execution.dataqa_model import RealDataQaModelProvider
from agent_platform_api.provider_execution.dataset_analysis import RealDatasetAnalysisProvider
from agent_platform_api.schedules.store import ScheduledTasks
from agent_platform_api.schedules.tools import ScheduleTools
from agent_platform_api.schedules.worker import ScheduleWorker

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
    _start_sync_worker(app, dsn, event, finite)
    _start_dataqa_worker(app, event, finite)
    _start_schedule_worker(app, dsn, event, finite)


def _start_schedule_worker(app: FastAPI, dsn: str, event: Event, finite: Finite) -> None:
    services = getattr(getattr(app, "state", None), "agent_runtime_services", None)
    worker = (
        ScheduleWorker(ScheduledTasks(dsn), services.turns)
        if services is not None and getattr(services, "turns", None) is not None
        else None
    )
    event("schedule_worker", "init", "enabled" if worker is not None else "disabled")
    if worker is not None:
        runner = worker

        def schedule_step() -> None:
            if handled := runner.run_once():
                event("schedule_worker", "tick", "ok", handled=handled)

        _loop("schedule_worker", schedule_step, event, finite)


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


def _start_dataqa_worker(app: FastAPI, event: Event, finite: Finite) -> None:
    worker = build_dataqa_worker(app)
    event("dataqa_worker", "init", "enabled" if worker is not None else "disabled")
    if worker is not None:
        runner = worker

        def dataqa_step() -> None:
            if runner.run_once(1):
                event("dataqa_worker", "tick", "ok")

        _loop("dataqa_worker", dataqa_step, event, finite)


def _start_sync_worker(app: FastAPI, dsn: str, event: Event, finite: Finite) -> None:
    worker = build_sync_worker(app, dsn)
    event("dataset_sync", "init", "enabled" if worker is not None else "disabled")
    if worker is not None:
        runner = worker

        def sync_step() -> None:
            if runner.run_once(1):
                event("dataset_sync", "tick", "ok")

        _loop("dataset_sync", sync_step, event, finite)


def session_extras(app: FastAPI, egress: object | None, dsn: str, event: Event) -> dict[str, Any]:
    """Extra agent-session worker arguments: process analytics and the browser sandbox if set up."""
    arguments = analytics_session_args(app, egress)
    arguments.update(browser_session_args(dsn))
    event("browser_sandbox", "init", "enabled" if "browser" in arguments else "disabled")
    arguments["schedules"] = ScheduleTools(ScheduledTasks(dsn))
    arguments["data_tables"] = data_table_tools(app, dsn)
    return arguments


def data_table_tools(app: FastAPI, dsn: str) -> DataTableTools:
    """The agent's data-table tools over the same store and external links as the API."""
    store = getattr(app.state, "data_space_store", None) or DataSpaceStore(dsn)
    service = DataSpaceService(
        store,
        None,
        lambda: getattr(app.state, "data_space_external", None),
        lambda table_id: (getattr(app.state, "data_space_on_change", None) or (lambda _t: None))(
            table_id
        ),
    )
    return DataTableTools(service, getattr(app.state, "data_space_external", None))


def attach_api_extras(app: FastAPI, runtime: Callable[[], Any], dsn: str) -> None:
    """The model port the analytics model worker and the API read lazily."""
    app.state.analytics_model_port = ProviderAnalyticsModelPort(
        RealAnalyticsModelProvider(runtime, dsn)
    )
    app.state.dataset_analysis_port = ProviderDatasetAnalysisPort(
        RealDatasetAnalysisProvider(runtime, dsn)
    )
    app.state.dataqa_model_port = ProviderDataQaModelPort(RealDataQaModelProvider(runtime, dsn))


OPERATOR_DIRECTORY = Path(".local/integrations")


class OperatorSettingsError(ValueError):
    """Stable operator-file failure; the message is a code, never file content."""


def _private_file(path: Path) -> Path | None:
    if not path.exists() and not path.is_symlink():
        return None
    status = path.lstat()
    if not stat.S_ISREG(status.st_mode):
        raise OperatorSettingsError("operator_file_not_regular")
    if status.st_mode & 0o077:
        raise OperatorSettingsError("operator_file_mode_not_owner_only")
    return path


def _discover(name: str, start: Path | None = None) -> Path | None:
    base = (start or Path(__file__)).resolve()
    for directory in (base, *base.parents):
        found = _private_file(directory / OPERATOR_DIRECTORY / name)
        if found is not None:
            return found
    return None


def _read(path: Path) -> dict[str, Any]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise OperatorSettingsError("operator_file_unreadable") from None
    if not isinstance(raw, dict):
        raise OperatorSettingsError("operator_file_invalid")
    return raw


def operator_integration_settings(
    base: IntegrationSettings | None, start: Path | None = None
) -> IntegrationSettings | None:
    """Merge `.local/integrations/operator-settings.json` (network permits and credential
    references) into the launcher's settings and export only the credential variables it names
    from `credential-material.json`. Without the file, `base` is returned unchanged."""
    settings_file = _discover("operator-settings.json", start)
    if settings_file is None:
        return base
    try:
        declared = IntegrationSettings.model_validate(_read(settings_file))
    except ValueError as error:
        if isinstance(error, OperatorSettingsError):
            raise
        raise OperatorSettingsError("operator_settings_invalid") from None
    material_file = _discover("credential-material.json", start)
    material = _read(material_file) if material_file is not None else {}
    values: dict[str, str] = {}
    for credential in declared.credentials:
        value = material.get(credential.variable)
        if not isinstance(value, str) or not value or "\x00" in value:
            raise OperatorSettingsError("operator_credential_material_missing")
        values[credential.variable] = value
    current = base or IntegrationSettings()
    known = {(c.id, c.environment) for c in current.credentials}
    if any((c.id, c.environment) in known for c in declared.credentials):
        raise OperatorSettingsError("operator_credential_duplicate")
    try:
        merged = IntegrationSettings(
            network_permits=(*current.network_permits, *declared.network_permits),
            credentials=(*current.credentials, *declared.credentials),
        )
    except ValueError:
        raise OperatorSettingsError("operator_settings_invalid") from None
    os.environ.update(values)
    return merged
