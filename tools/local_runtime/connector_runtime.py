# ruff: noqa: E501, F841
"""Current-server local specimen. Actual HTTP, synthetic data; not a customer integration."""

import asyncio
import hmac
import json
import os
import threading
from contextlib import asynccontextmanager
from pathlib import Path


def configuration(
    certificate, *, here: Path, api_port: int, postgres_port: int, postgres_database: str
):
    from agent_platform_api.integrations.settings import IntegrationSettings

    HERE = here
    facts = json.loads((HERE / "connector-facts.json").read_bytes())
    material = json.loads((HERE / "connector-material.json").read_bytes())
    names = {
        "bearer": "本地验收 API 令牌",
        "database_password": "本地验收数据库",
        "callback_secret": "本地验收回调签名",
    }
    credentials = []
    for kind, reference in facts["credentials"].items():
        variable = "LOCAL_L06_" + kind.upper()
        if kind in material:
            os.environ[variable] = material[kind]
        credentials.append(
            {
                "id": reference,
                "environment": "TEST",
                "kind": kind,
                "variable": variable,
                "name": names[kind],
            }
        )
    permits = [
        {
            "source_id": facts["source_id"],
            "environment": "TEST",
            "host": "localhost",
            "port": api_port,
            "addresses": ["127.0.0.1"],
        }
    ]
    if facts.get("postgres_source_id"):
        permits.append(
            {
                "source_id": facts["postgres_source_id"],
                "environment": "TEST",
                "host": "localhost",
                "port": postgres_port,
                "addresses": ["127.0.0.1"],
                "database": postgres_database,
            }
        )
    return IntegrationSettings.model_validate(
        {"credentials": credentials, "network_permits": permits}
    )


def install(app, *, here: Path):
    HERE = here
    from fastapi import HTTPException, Request

    from agent_platform_api.persistence.capability_test_repository import (
        PostgresCapabilityTestRepository,
    )

    facts = json.loads((HERE / "connector-facts.json").read_bytes())
    sources = {facts["source_id"]}
    if facts.get("postgres_source_id"):
        sources.add(facts["postgres_source_id"])
    counter_lock = threading.Lock()

    @app.get("/local-l06/health", include_in_schema=False)
    def health(request: Request):
        actual = request.headers.get("authorization", "")
        if not hmac.compare_digest(actual, "Bearer " + os.environ["LOCAL_L06_BEARER"]):
            raise HTTPException(401, "local specimen authentication required")
        with counter_lock:
            path = HERE / "http-observations.json"
            current = json.loads(path.read_bytes()) if path.exists() else {"health_reads": 0}
            current["health_reads"] += 1
            temporary = path.with_suffix(".pending")
            temporary.write_text(json.dumps(current))
            os.chmod(temporary, 0o600)
            os.replace(temporary, path)
        return {"status": "ok"}

    # One explicit current-local fault: discard only the selected Action response after commit.
    # Normal provider dispatch, authentication, SQL and read-back remain unchanged.
    from agent_platform_api.capability.provider import ProviderResult

    factory = app.state.capability_runtime.providers
    original_resolve = factory.resolve

    def resolve_with_selected_loss(contract):
        provider = original_resolve(contract)
        arm_path = HERE / "pg-action-loss-arm.json"
        if not arm_path.exists():
            return provider
        arm = json.loads(arm_path.read_bytes())
        if contract.kind != "Action" or contract.digest() != arm["contract_digest"]:
            return provider

        class SelectedLoss:
            def execute(self, selected_contract, request):
                if request.input != arm["input"]:
                    return provider.execute(selected_contract, request)
                claim = HERE / "pg-action-loss-claimed.json"
                try:
                    with claim.open("x") as file:
                        json.dump(
                            {
                                "invocation": str(request.invocation_id),
                                "trace": str(request.trace_id),
                                "fault": "local-l06-action-loss",
                            },
                            file,
                        )
                except FileExistsError:
                    # If the product incorrectly repeats this dispatch, count it and keep its response.
                    with (HERE / "pg-action-loss-unexpected-repeat.jsonl").open("a") as file:
                        file.write(json.dumps({"invocation": str(request.invocation_id)}) + "\n")
                    return provider.execute(selected_contract, request)
                result = provider.execute(selected_contract, request)
                if result.outcome == "response":
                    (HERE / "pg-action-loss-observed.json").write_text(
                        json.dumps(
                            {
                                "invocation": str(request.invocation_id),
                                "actual_outcome": result.outcome,
                                "observed_code": result.code,
                            }
                        )
                    )
                    return ProviderResult(outcome="result_unknown", code="provider_response_lost")
                return result

        return SelectedLoss()

    factory.resolve = resolve_with_selected_loss

    services = app.state.capability_services
    queue = PostgresCapabilityTestRepository(os.environ["PLATFORM_DATABASE_URL"])
    stop = threading.Event()
    previous = app.router.lifespan_context

    def worker():
        while not stop.is_set():
            try:
                for job in services.discovery_jobs.repository.pending(100):
                    if str(job.binding.source_id) in sources:
                        services.discovery_jobs.dispatch(job.id)
                for run in queue.pending(100):
                    if str(run.contract.provider.source_id) in sources:
                        services.testing.dispatch(run.id)
            except Exception as exc:
                # No credentials, request bodies or provider response bodies in operational output.
                (HERE / "worker-last-failure.json").write_text(
                    json.dumps({"class": type(exc).__name__})
                )
            stop.wait(0.5)

    @asynccontextmanager
    async def lifespan(application):
        async with previous(application):
            thread = threading.Thread(target=worker, name="local-l06-candidate-worker", daemon=True)
            thread.start()
            try:
                yield
            finally:
                stop.set()
                await asyncio.to_thread(thread.join, 5)

    app.router.lifespan_context = lifespan
