"""Synthetic credential material only; no live database, Key or Provider request."""

from dataclasses import replace
from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi import FastAPI
from pydantic import ValidationError
from test_model_credentials import MATERIAL, Fixture
from test_model_credentials_api import request

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.model_credentials.api import get_service, get_subject, router
from agent_platform_api.model_credentials.domain import CredentialError, RevealCredential
from agent_platform_api.model_credentials.service import ModelCredentialService


def setup(enabled=True):
    f = Fixture(synthetic=False)
    binding = f.provision()
    service = ModelCredentialService(f.repository, f.authority, f.store, reveal_enabled=enabled)
    command = RevealCredential(
        expected_revision=binding.registry_revision, generation=binding.generation, confirmed=True
    )
    return f, service, command


@pytest.mark.parametrize("enabled", [True, False])
def test_reveal_status_never_allows_and_status_never_resolves_material(enabled):
    f, s, c = setup(enabled)
    with patch.object(f.store, "resolve", side_effect=AssertionError("must not resolve")):
        status = s.reveal_status(f.registry_id, f.actor, uuid4())
        assert (
            status.status == "stored"
            and status.feature_enabled is enabled
            and not status.reveal_allowed
        )
        assert MATERIAL not in status.model_dump_json()
        with pytest.raises(CredentialError, match="credential_denied"):
            s.reveal(f.registry_id, c, f.actor, uuid4())


def test_reveal_denied_for_custodian_without_serialization_or_side_effects():
    f, s, c = setup()
    before = list(f.repository.persisted)
    commands = dict(f.repository.commands)
    assert not s.reveal_status(f.registry_id, f.actor, uuid4()).reveal_allowed
    with patch.object(f.store, "resolve", side_effect=AssertionError("must not resolve")):
        with pytest.raises(CredentialError, match="credential_denied"):
            s.reveal(f.registry_id, c, f.actor, uuid4())
    assert MATERIAL not in repr(c) and f.transport.calls == 0
    assert (
        f.repository.persisted == before
        and f.repository.commands == commands
    )


@pytest.mark.parametrize(
    "permission",
    [
        ("model_registry", "read"),
        ("model_registry", "update"),
        ("model_credential", "read"),
        ("model_credential", "use"),
    ],
)
def test_reveal_denied_before_any_permission_check(permission):
    f, s, c = setup()
    f.authority.calls.clear()
    f.authority.denied.add(permission)
    with patch.object(f.store, "resolve", side_effect=AssertionError("must not resolve")):
        with pytest.raises(CredentialError, match="credential_denied"):
            s.reveal(f.registry_id, c, f.actor, uuid4())
    assert f.authority.calls == []


@pytest.mark.parametrize("kind", [SubjectKind.HUMAN, SubjectKind.SERVICE])
def test_foreign_owner_or_service_cannot_reveal(kind):
    f, s, c = setup()
    actor = Subject(uuid4(), kind)
    with patch.object(f.store, "resolve", side_effect=AssertionError("must not resolve")):
        with pytest.raises(CredentialError, match="credential_denied"):
            s.reveal(f.registry_id, c, actor, uuid4())


@pytest.mark.parametrize(
    "fault",
    [
        "revision",
        "generation",
        "revoked",
        "expired",
        "disabled",
        "uncommitted",
        "changed reference",
    ],
)
def test_current_state_fail_closed(fault):
    f, s, c = setup()
    if fault == "revision":
        c = c.model_copy(update={"expected_revision": c.expected_revision + 1})
    if fault == "generation":
        c = c.model_copy(update={"generation": uuid4()})
    if fault == "revoked":
        f.repository.binding = replace(f.repository.binding, revoked=True)
    if fault == "expired":
        f.clock.now += timedelta(minutes=31)
    if fault == "disabled":
        f.repository.record = f.repository.record.model_copy(update={"disabled": True})
    if fault == "uncommitted":
        f.repository.committed = None
    if fault == "changed reference":
        f.repository.record = f.repository.record.model_copy(
            update={
                "configuration": f.repository.record.configuration.model_copy(
                    update={"credential_reference": None}
                )
            }
        )
    with pytest.raises(CredentialError):
        s.reveal(f.registry_id, c, f.actor, uuid4())


@pytest.mark.parametrize("change", ["permission", "binding"])
def test_rechecks_after_resolution(change):
    f, s, c = setup()
    resolve = f.store.resolve

    def changing(binding):
        secret = resolve(binding)
        if change == "permission":
            f.authority.denied.add(("model_registry", "update"))
        else:
            f.repository.binding = replace(binding, revoked=True)
        return secret

    with patch.object(f.store, "resolve", side_effect=changing):
        with pytest.raises((CredentialError, AccessDeniedError)):
            s.reveal(f.registry_id, c, f.actor, uuid4())


def app_for(f, s):
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_service] = lambda: s
    app.dependency_overrides[get_subject] = lambda: f.actor
    return app


def test_HTTP_status_reports_stored_without_plaintext_and_reveal_is_denied():
    f, s, c = setup()
    app = app_for(f, s)
    path = f"/v1/model-registry/{f.registry_id}/credential"
    for suffix in ("", "/reveal-status"):
        result = request(app, "GET", path + suffix)
        assert result.status == 200
        assert MATERIAL not in str(result.body)
    status = request(app, "GET", path + "/reveal-status")
    assert status.status == 200 and status.body["reveal_allowed"] is False
    result = request(app, "POST", path + "/reveal", c.model_dump(mode="json"))
    assert result.status == 403 and result.body == {"code": "credential_denied"}
    assert MATERIAL not in str(result.body)
    assert (
        result.headers[b"cache-control"] == b"no-store"
        and result.headers[b"x-content-type-options"] == b"nosniff"
    )
    assert f.transport.calls == 0


@pytest.mark.parametrize(
    "fault", ["off", "owner", "permission", "stale", "false", "integer", "extra", "HTTP", "GET"]
)
def test_HTTP_failures_never_echo_material(fault):
    f, s, c = setup(fault != "off")
    payload = c.model_dump(mode="json")
    method = "POST"
    scheme = "https"
    if fault == "owner":
        f.actor = Subject(uuid4(), SubjectKind.HUMAN)
    if fault == "permission":
        f.authority.denied.add(("model_registry", "update"))
    if fault == "stale":
        payload["expected_revision"] += 1
    if fault == "false":
        payload["confirmed"] = False
    if fault == "integer":
        payload["confirmed"] = 1
    if fault == "extra":
        payload["secret"] = MATERIAL
    if fault == "HTTP":
        scheme = "http"
    if fault == "GET":
        method = "GET"
    result = request(
        app_for(f, s),
        method,
        f"/v1/model-registry/{f.registry_id}/credential/reveal",
        payload,
        scheme=scheme,
    )
    assert result.status in (400, 403, 405, 409, 422, 503)
    assert MATERIAL not in str(result.body)
    # Method rejection is FastAPI's route matcher; credential-route responses are always private.
    if result.status != 405:
        assert result.headers[b"cache-control"] == b"no-store"
    assert f.transport.calls == 0


def test_literal_true_only_and_safe_failure_representation():
    f, s, c = setup()
    for v in (False, 1, "true"):
        with pytest.raises(ValidationError):
            RevealCredential.model_validate(c.model_dump() | {"confirmed": v})
    with pytest.raises(CredentialError):
        s.reveal(f.registry_id, c.model_copy(update={"confirmed": False}), f.actor, uuid4())
