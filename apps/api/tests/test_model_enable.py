"""Synthetic repository, real service/Casbin/HTTP contract; no credential or Provider port."""

from contextlib import nullcontext
from dataclasses import replace
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import cast
from uuid import uuid4

import pytest
from fastapi import FastAPI
from test_model_credentials_api import request
from test_model_credentials_authority import fixture as access_fixture
from test_model_governance_domain import model

from agent_platform_api.authorization.domain import (
    DataScope,
    ModelAdvisoryFacts,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.authorization.model_advisory import intersections, restrict
from agent_platform_api.model_governance.api import get_service, get_subject, metadata_error, router
from agent_platform_api.model_governance.domain import MetadataError, MetadataRecord
from agent_platform_api.model_governance.service import ModelGovernanceService
from agent_platform_api.persistence.model_governance_repository import (
    PostgresModelGovernanceRepository,
)


def setup():
    authority, state, engine, subject = access_fixture()
    identity, trace = uuid4(), uuid4()
    now = datetime.now(UTC)
    row = MetadataRecord(
        id=identity,
        revision=2,
        selected_revision=2,
        disabled=True,
        configuration=model(),
        actor_id=subject.id,
        trace_id=trace,
        reason="synthetic",
        created_at=now,
        updated_at=now,
    )
    repo = SimpleNamespace(dsn="synthetic", row=row, calls=[], ready=True)
    repo.transaction = nullcontext
    repo.get = lambda *_args: repo.row

    def ready():
        if not repo.ready:
            raise MetadataError("model_enable_migration_required")

    repo.require_enable_migration = ready

    def save(*args, **kwargs):
        repo.calls.append((args, kwargs))
        repo.row = repo.row.model_copy(
            update={"revision": 3, "selected_revision": 3, "disabled": False}
        )
        return repo.row

    repo.save = save
    base = state.policies[0]
    state.policies = tuple(
        replace(
            base,
            id=uuid4(),
            action=action,
            scope=DataScope.EXPLICIT_RESOURCES,
            resource_ids=(identity,),
        )
        for action in ("read", "enable")
    )
    service = ModelGovernanceService(
        cast(PostgresModelGovernanceRepository, repo), authority.access
    )
    return service, repo, state, engine, subject, trace


def test_exact_current_authority_and_configuration_preserved():
    service, repo, state, engine, subject, trace = setup()
    before = repo.row
    result = service.enable(before.id, 2, "Human confirmation", subject, trace)
    assert not result.disabled and result.revision == 3 and not result.runtime_eligible
    assert (
        result.configuration == before.configuration and result.verification_status == "unverified"
    )
    assert [x.action for x in engine.contexts] == ["read", "enable"]
    assert all(x.resource.id == before.id and x.resource.owner is None for x in engine.contexts)
    assert repo.calls[0][1] == {"identity": before.id, "expected": 2, "enable": True}
    assert all(a.allowed and a.trace_id == str(trace) for a in state.audits)


@pytest.mark.parametrize(
    "case",
    [
        "no_enable",
        "no_read",
        "wrong_id",
        "revoked",
        "deny",
        "service",
        "disabled_user",
        "uninitialized",
    ],
)
def test_current_permission_denials_never_write(case):
    service, repo, state, _engine, subject, trace = setup()
    if case in ("no_enable", "no_read"):
        state.policies = tuple(p for p in state.policies if p.action != case.removeprefix("no_"))
    elif case == "wrong_id":
        state.policies = tuple(replace(p, resource_ids=(uuid4(),)) for p in state.policies)
    elif case == "revoked":
        state.policies = ()
    elif case == "deny":
        from agent_platform_api.authorization.domain import DecisionEffect

        state.policies += (replace(state.policies[-1], id=uuid4(), effect=DecisionEffect.DENY),)
    elif case == "service":
        subject = Subject(subject.id, SubjectKind.SERVICE)
    elif case == "disabled_user":
        state.principal = replace(state.principal, enabled=False)
    else:
        state.initialized = False
    with pytest.raises(AccessDeniedError):
        service.enable(repo.row.id, 2, "synthetic", subject, trace)
    assert repo.calls == []


@pytest.mark.parametrize(
    "case,code",
    [
        ("prod", "model_enable_test_only"),
        ("stale", "metadata_revision_conflict"),
        ("active", "model_already_enabled"),
        ("migration", "model_enable_migration_required"),
    ],
)
def test_rejects_invalid_state_without_write(case, code):
    service, repo, state, _engine, subject, trace = setup()
    if case == "prod":
        repo.row = repo.row.model_copy(
            update={"configuration": model().model_copy(update={"environment": "PROD"})}
        )
        state.policies = tuple(replace(p, environment="PROD") for p in state.policies)
    if case == "active":
        repo.row = repo.row.model_copy(update={"disabled": False})
    if case == "migration":
        repo.ready = False
    with pytest.raises(MetadataError, match=code):
        service.enable(repo.row.id, 1 if case == "stale" else 2, "synthetic", subject, trace)
    assert repo.calls == []


def test_advisory_independent_permission_intersects_read_only():
    service, repo, _state, engine, subject, trace = setup()
    service.enable(repo.row.id, 2, "synthetic", subject, trace)
    resource = replace(
        engine.contexts[-1].resource, model_advisory=ModelAdvisoryFacts(True, None, None)
    )
    assert restrict(resource, "enable", subject).facts_complete
    assert [action for action, _ in intersections(resource, "enable")] == ["read"]
    assert not restrict(replace(resource, environment="PROD"), "enable", subject).facts_complete
    assert not restrict(
        replace(resource, model_advisory=ModelAdvisoryFacts(False, None, None)), "enable", subject
    ).facts_complete


@pytest.mark.parametrize(
    "change",
    [
        {"confirmed": False},
        {"confirmed": 1},
        {"confirmed": "true"},
        {"expected_revision": True},
        {"disabled": False},
        {"reason": " "},
    ],
)
def test_closed_http_explicit_confirmation(change):
    service, repo, _state, _engine, subject, _trace = setup()
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_service] = lambda: service
    app.dependency_overrides[get_subject] = lambda: subject
    response = request(
        app,
        "POST",
        f"/v1/model-registry/{repo.row.id}/enable",
        {"expected_revision": 2, "reason": "synthetic", "confirmed": True, **change},
    )
    assert response.status == 422
    assert repo.calls == []


def test_http_enable_success_noop_and_migration_not_loaded():
    service, repo, _state, _engine, subject, _trace = setup()
    app = FastAPI()
    app.include_router(router)
    app.add_exception_handler(MetadataError, metadata_error)
    app.dependency_overrides[get_service] = lambda: service
    app.dependency_overrides[get_subject] = lambda: subject
    body = {"expected_revision": 2, "reason": "synthetic", "confirmed": True}
    path = f"/v1/model-registry/{repo.row.id}/enable"
    repo.ready = False
    assert request(app, "POST", path, body).status == 503
    repo.ready = True
    assert request(app, "POST", path, body).body["disabled"] is False
    assert request(app, "POST", path, body).status == 409
    assert (
        request(app, "POST", path, {**body, "expected_revision": 3}).body["code"]
        == "model_already_enabled"
    )
    assert len(repo.calls) == 1


def test_enable_revision_does_not_reactivate_existing_credential_generation():
    from test_model_credentials import Fixture

    from agent_platform_api.model_credentials.domain import CredentialError

    fixture = Fixture()
    binding = fixture.provision()
    record = fixture.repository.record
    fixture.repository.record = record.model_copy(
        update={"revision": record.revision + 1, "disabled": True}
    )
    assert fixture.service.state(record.id, fixture.actor, uuid4()).status == "unavailable"
    fixture.repository.record = record.model_copy(
        update={"revision": record.revision + 2, "disabled": False}
    )
    assert fixture.repository.record.configuration == record.configuration
    assert fixture.repository.binding == binding
    assert fixture.service.state(record.id, fixture.actor, uuid4()).status == "unavailable"
    with pytest.raises(CredentialError):
        fixture.accept()
    assert fixture.transport.calls == 0
