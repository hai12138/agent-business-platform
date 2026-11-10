"""Authority adapter unit checks; shared catalog installation remains a separate gate."""

from dataclasses import replace
from types import SimpleNamespace
from typing import cast
from uuid import uuid4

import pytest
from pydantic import SecretStr
from test_model_credentials import Authority, Repository

from agent_platform_api.authorization import catalog
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
from agent_platform_api.authorization.domain import (
    AuthorizationContext,
    DataScope,
    DecisionEffect,
    EngineVerdict,
    PermissionDomain,
    PermissionPolicy,
    PrincipalFacts,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.authorization.service import AuthorizationService
from agent_platform_api.model_credentials.authority import PlatformCredentialAuthority
from agent_platform_api.model_credentials.domain import ProvisionCredential, RevokeCredential
from agent_platform_api.model_credentials.service import ModelCredentialService
from agent_platform_api.model_credentials.store import MemoryCredentialStore


class Engine:
    def __init__(self) -> None:
        self.contexts: list[AuthorizationContext] = []
        self.delegate = CasbinAuthorizationEngine()

    def evaluate(
        self, context: AuthorizationContext, policies: tuple[PermissionPolicy, ...]
    ) -> EngineVerdict:
        self.contexts.append(context)
        return self.delegate.evaluate(context, policies)


def fixture() -> tuple[PlatformCredentialAuthority, SimpleNamespace, Engine, Subject]:
    subject = Subject(uuid4(), SubjectKind.HUMAN)
    role = uuid4()
    state = SimpleNamespace(
        initialized=True,
        version=1,
        policies=(
            PermissionPolicy(
                uuid4(),
                role,
                PermissionDomain.PLATFORM,
                "update",
                "model_registry",
                DecisionEffect.ALLOW,
                scope=DataScope.ALL,
                environment="TEST",
            ),
        ),
        audits=[],
        principal=PrincipalFacts(subject, True, platform_roles=(role,)),
    )
    engine = Engine()
    access = cast(
        AccessApplication,
        SimpleNamespace(
            repository=SimpleNamespace(
                policy_snapshot=lambda: state, append_audit=state.audits.append,
                append_audits=state.audits.extend
            ),
            directory=SimpleNamespace(principal=lambda _subject: state.principal),
            authorization=AuthorizationService(engine),
        ),
    )
    return PlatformCredentialAuthority(access), state, engine, subject


def test_maps_exact_ownerless_test_parent_and_reloads_current_policy() -> None:
    authority, state, engine, subject = fixture()
    registry, trace = uuid4(), uuid4()
    authority.require(subject, "model_registry", "update", registry, subject.id, trace)
    resource = engine.contexts[-1].resource
    assert (resource.id, resource.owner, resource.environment, resource.domain) == (
        registry,
        None,
        "TEST",
        PermissionDomain.PLATFORM,
    )
    assert state.audits[-1].trace_id == str(trace)
    state.policies = ()
    state.version += 1
    with pytest.raises(AccessDeniedError):
        authority.require(subject, "model_registry", "update", registry, subject.id, trace)
    assert state.audits[-1].policy_version == 2
    assert not state.audits[-1].allowed


@pytest.mark.parametrize("action", ["read", "update"])
def test_registry_self_scope_cannot_inherit_a_credential_owner(action: str) -> None:
    authority, state, engine, subject = fixture()
    state.policies = (replace(state.policies[0], action=action, scope=DataScope.SELF_OWNED),)
    with pytest.raises(AccessDeniedError):
        authority.require(subject, "model_registry", action, uuid4(), subject.id, uuid4())
    assert not engine.contexts
    assert state.audits[-1].decision_code == "facts_unavailable"
    assert not state.audits[-1].allowed


@pytest.mark.parametrize("operation", ["provision", "revoke"])
def test_owned_child_grants_do_not_replace_parent_update_authority(
    monkeypatch: pytest.MonkeyPatch, operation: str
) -> None:
    monkeypatch.setattr(
        catalog,
        "ACTION_CATALOG",
        catalog.ACTION_CATALOG
        + tuple(
            catalog.ActionDefinition(PermissionDomain.PLATFORM, "model_credential", action)
            for action in ("read", "provision", "use", "revoke")
        ),
    )
    authority, state, engine, subject = fixture()
    parent = state.policies[0]
    state.policies = (
        replace(parent, id=uuid4(), action="read"),
        replace(parent, id=uuid4(), scope=DataScope.SELF_OWNED),
        *(
            replace(
                parent,
                id=uuid4(),
                action=action,
                resource_type="model_credential",
                scope=DataScope.ALL,
            )
            for action in ("read", "provision", "use", "revoke")
        ),
    )
    repository, store = Repository(subject.id), MemoryCredentialStore()
    request = ProvisionCredential(
        expected_revision=1,
        secret=SecretStr("synthetic-parent-authority-only"),
        reason="parent authorization test",
        idempotency_key=uuid4(),
    )
    if operation == "revoke":
        ModelCredentialService(repository, Authority(), store).provision(
            repository.record.id, request, subject, uuid4()
        )
    before = (repository.record, repository.binding, dict(repository.commands))
    service = ModelCredentialService(repository, authority, store)
    with pytest.raises(AccessDeniedError):
        if operation == "provision":
            service.provision(repository.record.id, request, subject, uuid4())
        else:
            assert repository.binding is not None
            service.revoke(
                repository.record.id,
                RevokeCredential(
                    expected_revision=repository.record.revision,
                    generation=repository.binding.generation,
                    reason="parent authorization test",
                    idempotency_key=uuid4(),
                ),
                subject,
                uuid4(),
            )
    assert (repository.record, repository.binding, repository.commands) == before
    child = next(c for c in engine.contexts if c.resource.resource_type == "model_credential")
    assert child.resource.owner is None
    assert state.audits[-1].action == "update"
    assert state.audits[-1].resource_type == "model_registry"
    assert state.audits[-1].decision_code == "facts_unavailable"
    assert not state.audits[-1].allowed


@pytest.mark.parametrize("failure", ["service", "disabled", "uninitialized"])
def test_no_service_owner_or_disabled_administrator_shortcut(failure: str) -> None:
    authority, state, _engine, subject = fixture()
    owner = subject.id
    if failure == "service":
        subject = Subject(subject.id, SubjectKind.SERVICE)
    elif failure == "disabled":
        state.principal = replace(state.principal, enabled=False)
    else:
        state.initialized = False
    with pytest.raises(AccessDeniedError):
        authority.require(subject, "model_registry", "update", uuid4(), owner, uuid4())


def test_custodian_mismatch_is_not_an_authorization_input() -> None:
    authority, _state, engine, subject = fixture()
    authority.require(subject, "model_registry", "update", uuid4(), uuid4(), uuid4())
    assert engine.contexts[-1].resource.owner is None


def test_unregistered_new_right_fails_closed_until_integrator_catalog_change(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        catalog,
        "ACTION_CATALOG",
        tuple(item for item in catalog.ACTION_CATALOG if item.resource_type != "model_credential"),
    )
    authority, state, engine, subject = fixture()
    with pytest.raises(AccessDeniedError):
        authority.require(subject, "model_credential", "use", uuid4(), subject.id, uuid4())
    assert not engine.contexts
    assert state.audits[-1].decision_code == "unknown_action"


@pytest.mark.parametrize("action", ["use", "revoke", "export", "*"])
def test_unknown_or_ownerless_secret_use_is_rejected_before_engine(action: str) -> None:
    authority, _state, engine, subject = fixture()
    with pytest.raises(AccessDeniedError):
        authority.require(subject, "model_credential", action, uuid4(), None, uuid4())
    assert not engine.contexts


@pytest.mark.parametrize(
    "scope", [DataScope.SELF_OWNED, DataScope.ALL, DataScope.EXPLICIT_RESOURCES]
)
def test_first_use_grant_never_borrows_prospective_owner(scope: DataScope) -> None:
    authority, state, engine, subject = fixture()
    registry = uuid4()
    state.policies = (
        replace(
            state.policies[0],
            action="use",
            resource_type="model_credential",
            scope=scope,
            resource_ids=(registry,) if scope is DataScope.EXPLICIT_RESOURCES else (),
        ),
    )
    if scope is DataScope.SELF_OWNED:
        with pytest.raises(AccessDeniedError):
            authority.require(
                subject, "model_credential", "use", registry, None, uuid4(), initial_provision=True
            )
        assert not engine.contexts
    else:
        authority.require(
            subject, "model_credential", "use", registry, None, uuid4(), initial_provision=True
        )
        assert engine.contexts[-1].resource.owner is None
    with pytest.raises(AccessDeniedError):
        authority.require(subject, "model_credential", "use", registry, None, uuid4())
    with pytest.raises(AccessDeniedError):
        authority.require(
            subject,
            "model_credential",
            "use",
            registry,
            subject.id,
            uuid4(),
            initial_provision=True,
        )
