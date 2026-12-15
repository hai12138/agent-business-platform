"""Knowledge setup service: admin-only, unavailable states, restart scheduling, error codes."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest
from fastapi import FastAPI
from tools.deploy import init_content

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.knowledge_setup import api as setup_api
from agent_platform_api.knowledge_setup.api import KnowledgeSetup, SetupError
from agent_platform_api.model_governance.service import ModelGovernanceService

ADMIN = Subject(id=uuid4(), kind=SubjectKind.HUMAN)
OTHER = Subject(id=uuid4(), kind=SubjectKind.HUMAN)


class Governance:
    def __init__(self) -> None:
        self.calls: list[tuple[Any, ...]] = []

    def require(
        self, subject: Subject, kind: str, action: str, identity: Any, env: str, trace: Any
    ) -> None:
        self.calls.append((subject.id, kind, action, identity))
        if subject.id != ADMIN.id:
            raise AccessDeniedError()


def ready(tmp_path: Path) -> Path:
    content = tmp_path / "content"
    content.mkdir()
    (content / "ragflow-service.json").write_text('{"provider_id":"p","tenant_id":"t","email":"e"}')
    (content / "engine-token").write_text("token")
    return tmp_path


def make(tmp_path: Path, phase: Any = None) -> tuple[KnowledgeSetup, list[str], Governance]:
    restarts: list[str] = []
    governance = Governance()
    setup = KnowledgeSetup(
        "postgresql://unused",
        governance,  # type: ignore[arg-type]
        secrets_dir=tmp_path,
        restart=lambda: restarts.append("restart"),
        phase=phase,
    )
    return setup, restarts, governance


def test_state_is_unavailable_until_the_engine_phase_is_done_then_ready_then_enabled(
    tmp_path: Path,
) -> None:
    setup, _, _ = make(tmp_path)
    assert setup.state().state == "unavailable"
    ready(tmp_path)
    assert setup.state().state == "ready"
    (tmp_path / "content" / "enabled.json").write_text('{"model":"向量","model_id":"abc"}')
    state = setup.state()
    assert state.state == "enabled" and state.embedding_model is not None
    assert (state.embedding_model.id, state.embedding_model.name) == ("abc", "向量")


def test_only_a_model_administrator_may_read_or_enable(tmp_path: Path) -> None:
    ready(tmp_path)
    setup, restarts, governance = make(tmp_path, phase=lambda *a, **k: [])
    with pytest.raises(AccessDeniedError):
        setup.read(OTHER)
    with pytest.raises(AccessDeniedError):
        setup.enable(OTHER, uuid4())
    assert restarts == []
    assert {call[2] for call in governance.calls} == {"create", "update"}


def test_enabling_runs_the_phase_as_the_caller_and_schedules_one_restart(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ready(tmp_path)
    seen: dict[str, Any] = {}

    def phase(dsn: str, secrets: Path, **kwargs: Any) -> list[str]:
        seen.update(kwargs)
        return ["created"]

    setup, restarts, _ = make(tmp_path, phase=phase)
    model = uuid4()
    tenant = uuid4()

    class Connection:
        def __enter__(self) -> Connection:
            return self

        def __exit__(self, *exc: object) -> None:
            return None

    import psycopg

    monkeypatch.setattr(psycopg, "connect", lambda dsn: Connection())
    monkeypatch.setattr(init_content, "admin_identity", lambda connection, user: ("李四", tenant))
    assert setup.enable(ADMIN, model).state == "restarting"
    assert restarts == ["restart"]
    assert seen["admin"] == ADMIN.id and seen["tenant"] == tenant and seen["login"] == "李四"
    assert seen["model_key"] == str(model)
    assert seen["reason"] == "知识库启用：平台管理员 李四 在模型配置页面确认"


def test_refusals_carry_stable_codes_and_never_restart(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    setup, restarts, _ = make(tmp_path, phase=lambda *a, **k: [])
    with pytest.raises(SetupError) as unavailable:
        setup.enable(ADMIN, uuid4())
    assert unavailable.value.code == "knowledge_setup_unavailable"
    ready(tmp_path)

    def failing(*a: Any, **k: Any) -> list[str]:
        raise init_content.InitError("no key", "model_no_credential")

    failing_setup, restarts2, _ = make(tmp_path, phase=failing)

    class Connection:
        def __enter__(self) -> Connection:
            return self

        def __exit__(self, *exc: object) -> None:
            return None

    import psycopg

    monkeypatch.setattr(psycopg, "connect", lambda dsn: Connection())
    monkeypatch.setattr(init_content, "admin_identity", lambda connection, user: ("a", uuid4()))
    with pytest.raises(SetupError) as refused:
        failing_setup.enable(ADMIN, uuid4())
    assert (refused.value.code, refused.value.status) == ("model_no_credential", 409)
    (tmp_path / "content" / "enabled.json").write_text("{}")
    with pytest.raises(SetupError) as again:
        failing_setup.enable(ADMIN, uuid4())
    assert again.value.code == "knowledge_already_enabled"
    assert restarts == [] and restarts2 == []


def test_restart_signals_this_process_and_a_local_runtime_gets_no_service(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sent: list[tuple[int, int]] = []
    timers: list[Any] = []

    class Timer:
        def __init__(self, delay: float, function: Any) -> None:
            self.delay, self.function, self.daemon = delay, function, False

        def start(self) -> None:
            timers.append(self)

    monkeypatch.setattr(setup_api.threading, "Timer", Timer)
    monkeypatch.setattr(setup_api.os, "kill", lambda pid, sig: sent.append((pid, sig)))
    setup_api.graceful_exit()
    assert sent == [] and timers[0].delay == setup_api.RESTART_DELAY
    timers[0].function()
    assert sent == [(setup_api.os.getpid(), setup_api.signal.SIGTERM)]
    assert timers[1].delay == setup_api.FORCE_EXIT_DELAY

    app = FastAPI()
    app.state.model_governance = SimpleNamespace()
    setup_api.install_knowledge_setup(app, "postgresql://unused", container=False)
    assert getattr(app.state, "knowledge_setup", None) is None
    assert getattr(app.state, "knowledge_setup_dsn", None) is None
    container = FastAPI()
    setup_api.install_knowledge_setup(container, "postgresql://unused", container=True)
    assert container.state.knowledge_setup_dsn == "postgresql://unused"
    assert "/v1/knowledge-setup" in app.openapi()["paths"]
    assert ModelGovernanceService  # the container wiring needs a real governance service


def test_an_engine_that_is_still_starting_is_a_stable_refusal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from agent_platform_api.knowledge_engine.domain import KnowledgeEngineError

    ready(tmp_path)

    def starting(*a: Any, **k: Any) -> list[str]:
        raise KnowledgeEngineError("rc2_provisioning_outcome_unknown")

    setup, restarts, _ = make(tmp_path, phase=starting)

    class Connection:
        def __enter__(self) -> Connection:
            return self

        def __exit__(self, *exc: object) -> None:
            return None

    import psycopg

    monkeypatch.setattr(psycopg, "connect", lambda dsn: Connection())
    monkeypatch.setattr(init_content, "admin_identity", lambda connection, user: ("a", uuid4()))
    with pytest.raises(SetupError) as refused:
        setup.enable(ADMIN, uuid4())
    assert (refused.value.code, refused.value.status) == ("knowledge_engine_unready", 409)
    assert restarts == []


class _Raising:
    def __init__(self, error: Exception) -> None:
        self.error = error

    def enable(self, subject: Any, model: Any) -> Any:
        raise self.error


@pytest.mark.parametrize(
    "code",
    [
        "model_not_found", "model_not_embedding", "model_no_dimensions", "model_no_credential",
        "model_credential_changed", "model_address_invalid", "knowledge_engine_unready",
        "knowledge_already_enabled", "knowledge_setup_busy", "knowledge_setup_failed",
    ],
)  # fmt: skip
def test_the_route_answers_a_refusal_with_a_top_level_finite_code(code: str) -> None:
    import json

    response = setup_api.enable_setup(
        setup_api.EnableBody(embedding_model_id=uuid4()),
        _Raising(SetupError(code, 409, "详细说明")),  # type: ignore[arg-type]
        ADMIN,
    )
    assert response.status_code == 409  # type: ignore[union-attr]
    assert json.loads(response.body) == {"code": code}  # type: ignore[union-attr]


def test_an_unexpected_failure_is_a_logged_class_name_and_a_stable_code(
    caplog: pytest.LogCaptureFixture,
) -> None:
    import json

    with caplog.at_level("WARNING"):
        response = setup_api.enable_setup(
            setup_api.EnableBody(embedding_model_id=uuid4()),
            _Raising(RuntimeError("secret detail")),  # type: ignore[arg-type]
            ADMIN,
        )
    assert response.status_code == 500  # type: ignore[union-attr]
    assert json.loads(response.body) == {"code": "knowledge_setup_failed"}  # type: ignore[union-attr]
    assert "RuntimeError" in caplog.text and "secret detail" not in caplog.text
