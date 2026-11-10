"""Real middleware and Router together; authentication/store ports are synthetic only."""

import socket
from collections.abc import Iterator
from contextlib import contextmanager
from typing import NoReturn, cast
from uuid import uuid4

import pytest
from fastapi import FastAPI
from test_model_credentials import MATERIAL, Fixture
from test_model_credentials_api import HttpResult, request

from agent_platform_api.authentication import AuthenticationError
from agent_platform_api.authorization.application import AccessApplication, Operation
from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.authorization.http import AccessMiddleware
from agent_platform_api.model_credentials.api import get_service, get_subject, router
from agent_platform_api.model_credentials.domain import RevealCredential
from agent_platform_api.model_credentials.service import ModelCredentialService


class SyntheticAccess:
    """Only the test token authenticates; unknown outer operations always deny."""

    @contextmanager
    def authenticated(self, token: str) -> Iterator[None]:
        if token != "synthetic-token":
            raise AuthenticationError()
        yield

    def require(self, _operation: Operation) -> NoReturn:
        raise AccessDeniedError()


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def denied(*_args: object, **_kwargs: object) -> NoReturn:
        pytest.fail("ingress regression must not use DNS/socket/Provider")

    monkeypatch.setattr(socket, "getaddrinfo", denied)
    monkeypatch.setattr(socket, "create_connection", denied)
    monkeypatch.setattr(socket.socket, "connect", denied)
    monkeypatch.setattr(socket.socket, "connect_ex", denied)


def configured(enabled: bool = True) -> tuple[Fixture, ModelCredentialService, FastAPI]:
    fixture = Fixture(synthetic=False)
    fixture.provision()
    service = ModelCredentialService(
        fixture.repository, fixture.authority, fixture.store, reveal_enabled=enabled
    )
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_service] = lambda: service
    app.dependency_overrides[get_subject] = lambda: fixture.actor
    app.add_middleware(AccessMiddleware, access=cast(AccessApplication, SyntheticAccess()))
    return fixture, service, app


def read(
    fixture: Fixture, app: FastAPI, method: str, suffix: str, token: bool = True
) -> HttpResult:
    binding = fixture.repository.binding
    assert binding is not None
    payload = (
        RevealCredential(
            expected_revision=fixture.repository.record.revision,
            generation=binding.generation,
            confirmed=True,
        ).model_dump(mode="json")
        if method == "POST"
        else None
    )
    return request(
        app,
        method,
        f"/v1/model-registry/{fixture.registry_id}/credential/{suffix}",
        payload,
        headers=[(b"content-type", b"application/json")]
        + ([(b"authorization", b"Bearer synthetic-token")] if token else []),
    )


@pytest.mark.parametrize("method,suffix", [("GET", "reveal-status"), ("POST", "reveal")])
def test_exact_reveal_routes_reach_existing_owner_service(method: str, suffix: str) -> None:
    fixture, _service, app = configured()
    before = list(fixture.repository.persisted)
    result = read(fixture, app, method, suffix)
    if method == "GET":
        assert result.status == 200
        assert result.body["reveal_allowed"] is False and MATERIAL not in str(result.body)
    else:
        assert result.status == 403 and result.body == {"code": "credential_denied"}
        assert MATERIAL not in str(result.body)
    assert result.headers[b"cache-control"] == b"no-store"
    assert result.headers[b"pragma"] == b"no-cache"
    assert fixture.repository.persisted == before and fixture.transport.calls == 0


@pytest.mark.parametrize("method,suffix", [("GET", "reveal-status"), ("POST", "reveal")])
def test_missing_session_still_rejects_before_inner_service(
    method: str, suffix: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture, service, app = configured()
    monkeypatch.setattr(service, "reveal_status", lambda *_: pytest.fail("must authenticate"))
    monkeypatch.setattr(service, "reveal", lambda *_: pytest.fail("must authenticate"))
    result = read(fixture, app, method, suffix, token=False)
    assert result.status == 401 and result.body == {"code": "authentication_required"}
    assert result.headers[b"cache-control"] == b"no-store"


@pytest.mark.parametrize("fault", ["foreign_owner", "service", "read_denied", "feature_off"])
def test_existing_owner_action_and_feature_boundaries_remain(
    fault: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture, _service, app = configured(enabled=fault != "feature_off")
    if fault in {"foreign_owner", "service"}:
        fixture.actor = Subject(
            uuid4(), SubjectKind.SERVICE if fault == "service" else SubjectKind.HUMAN
        )
    if fault == "read_denied":
        fixture.authority.denied.add(("model_credential", "read"))
    monkeypatch.setattr(fixture.store, "resolve", lambda *_: pytest.fail("must not resolve"))
    result = read(fixture, app, "GET", "reveal-status")
    assert result.status == (403 if fault in {"service", "read_denied"} else 200)
    if result.status == 200:
        assert result.body["reveal_allowed"] is False
        assert result.body["feature_enabled"] is (fault != "feature_off")
    assert MATERIAL not in str(result.body) and fixture.transport.calls == 0


@pytest.mark.parametrize(
    "method,suffix",
    [("POST", "reveal-status"), ("GET", "reveal"), ("GET", "reveal-status/extra")],
)
def test_wrong_methods_or_suffixes_still_deny(method: str, suffix: str) -> None:
    fixture, _service, app = configured()
    result = read(fixture, app, method, suffix)
    assert result.status == 403 and result.body == {"code": "access_denied"}
    assert result.headers[b"cache-control"] == b"no-store"
    assert fixture.transport.calls == 0
