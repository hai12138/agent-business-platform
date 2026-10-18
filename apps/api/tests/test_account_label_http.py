"""Socketless account API tests with the actual authenticated transaction boundary."""

import os
import socket
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from uuid import UUID

import psycopg
import pytest
from fastapi import FastAPI
from test_access_configuration import configure_synthetic_environment
from test_account_label_service import OTHER, Harness
from test_model_credentials_api import HttpResult, request
from test_security_directory_service import ACTOR

from agent_platform_api import main
from agent_platform_api.account_labels.api import router
from agent_platform_api.account_labels.service import AccountLabels
from agent_platform_api.authorization.configuration import BootstrapConfiguration
from agent_platform_api.authorization.development import PlatformAccessMode
from agent_platform_api.authorization.http import AccessMiddleware
from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory
from agent_platform_api.persistence.access_repository import PostgresAccessRepository
from agent_platform_api.persistence.account_label_repository import PostgresAccountLabelRepository

PATH = "/v1/platform-user-account-labels"
QUERY = f"user_id={ACTOR}".encode()


@pytest.fixture
def api(monkeypatch: pytest.MonkeyPatch) -> tuple[FastAPI, Harness]:
    h = Harness(monkeypatch)
    app = FastAPI()
    app.state.account_labels = h.service
    app.include_router(router)
    app.add_middleware(AccessMiddleware, access=h.facts.access)
    return app, h


def call(app: FastAPI, token: str = "human", **kwargs: Any) -> HttpResult:
    kwargs.setdefault("query", QUERY)
    result = request(app, kwargs.pop("method", "GET"), kwargs.pop("path", PATH),
                     headers=[(b"authorization", ("Bearer " + token).encode())], **kwargs)
    assert result.headers[b"cache-control"] == b"no-store"
    assert result.headers[b"pragma"] == b"no-cache"
    if result.status != 200:
        assert set(result.body) == {"code"} and len(result.body["code"]) < 64
    return result


def test_self_and_ordered_batch_use_original_transaction(
    api: tuple[FastAPI, Harness], monkeypatch: pytest.MonkeyPatch
) -> None:
    app, h = api
    seen = []
    original = h.source.subject

    def source(target: UUID) -> str | None:
        seen.append((h.facts.store.in_transaction, h.facts.access.current_subject().id))
        return original(target)

    monkeypatch.setattr(h.source, "subject", source)
    reader = h.reader.read
    reader_context = []

    def read(subjects: tuple[str, ...], deadline: float) -> dict[str, str | None]:
        reader_context.append((h.facts.store.in_transaction, h.facts.access.current_subject().id))
        return reader(subjects, deadline)

    monkeypatch.setattr(h.reader, "read", read)
    assert call(app).body == {"items": [{"platform_user_id": str(ACTOR),
                                       "username": "用戶Admin", "status": "available"}]}
    h.facts.grant("platform_user")
    result = call(app, query=f"user_id={OTHER}&user_id={ACTOR}".encode())
    assert result.status == 200
    assert [row["platform_user_id"] for row in result.body["items"]] == [str(OTHER), str(ACTOR)]
    assert seen == [(True, ACTOR)] * 3 and h.facts.store.committed == 2
    assert reader_context == [(True, ACTOR)] * 2
    assert not h.facts.store.in_transaction


@pytest.mark.parametrize(("token", "query", "status", "code"), [
    ("invalid", QUERY, 401, "authentication_required"),
    ("machine", QUERY, 403, "human_required"),
    ("human", f"user_id={ACTOR}&user_id={OTHER}".encode(), 403, "access_denied"),
    ("human", f"user_id={UUID(int=999)}".encode(), 403, "access_denied"),
])
def test_denial_precedes_all_sources(api: Any, token: str, query: bytes,
                                   status: int, code: str) -> None:
    app, h = api
    result = call(app, token, query=query)
    assert (result.status, result.body) == (status, {"code": code})
    assert h.source.calls == h.reader.calls == []
    assert h.facts.store.committed == 0
    assert h.facts.store.rolled_back == (0 if status == 401 else 1)


@pytest.mark.parametrize("query", [
    b"", b"user_id=", b"user_id=x", QUERY + b"&actor=x", QUERY + b"&" + QUERY,
    b"user_id=" + str(UUID(int=255)).upper().encode(), b"user_id=%zz", b"user_id=\xff",
    b"user_id", QUERY + b"&", b"x" * 2049,
    b"&".join(f"user_id={UUID(int=i)}".encode() for i in range(11)),
])
def test_closed_query_errors_have_no_echo_or_sources(api: Any, query: bytes) -> None:
    app, h = api
    assert call(app, query=query).status == 422
    assert h.source.calls == h.reader.calls == []
    assert h.facts.store.rolled_back == 1


def test_nonempty_body_is_bounded_and_bad_token_still_unauthenticated(api: Any) -> None:
    app, h = api
    result = call(app, chunks=[b"private" * 200000, b"never consumed"])
    assert result.status == 422 and result.receives == 1
    assert call(app, "invalid", raw=b"private").status == 401
    assert h.source.calls == h.reader.calls == []


def test_missing_bearer_disconnect_and_unconfigured_access_stay_private(api: Any) -> None:
    app, h = api
    result = request(app, "GET", PATH, query=QUERY)
    assert result.status == 401 and result.body == {"code": "authentication_required"}
    assert result.headers[b"cache-control"] == b"no-store"
    assert result.headers[b"pragma"] == b"no-cache"
    assert call(app, chunks=[]).status == 401
    unavailable = FastAPI()
    unavailable.add_middleware(AccessMiddleware, access=None)
    assert call(unavailable).status == 503
    assert h.source.calls == h.reader.calls == []


def test_ten_distinct_canonical_ids_parse_without_changing_order() -> None:
    from agent_platform_api.account_labels.api import _ids

    ids = tuple(UUID(int=i) for i in reversed(range(10)))
    assert _ids(b"&".join(f"user_id={value}".encode() for value in ids)) == ids


@pytest.mark.parametrize(("method", "suffix"), [("POST", ""), ("GET", "/"),
                                                ("GET", "/private")])
def test_unadmitted_methods_and_suffixes_still_private(api: Any, method: str, suffix: str) -> None:
    app, h = api
    assert call(app, method=method, path=PATH + suffix).status == 403
    assert h.source.calls == h.reader.calls == []


def test_disabled_reader_is_available_service_without_source_calls(api: Any) -> None:
    app, h = api
    h.service.reader = None
    assert call(app).body == {"items": [{"platform_user_id": str(ACTOR),
                                       "username": None, "status": "unavailable"}]}
    assert h.source.calls == h.reader.calls == []


@pytest.mark.parametrize("failure", ["missing", "storage", "engine", "commit"])
def test_unavailable_never_releases_buffered_names(api: Any, monkeypatch: pytest.MonkeyPatch,
                                                 failure: str) -> None:
    app, h = api
    query = QUERY
    if failure == "missing":
        del app.state.account_labels
    elif failure == "storage":
        def failed(target: UUID) -> None:
            raise ValueError("private storage error")
        monkeypatch.setattr(h.source, "subject", failed)
    elif failure == "engine":
        def failed_engine(*args: object, **kwargs: object) -> None:
            raise RuntimeError("private engine error")
        monkeypatch.setattr(h.facts.access.authorization, "authorize", failed_engine)
        query = f"user_id={OTHER}".encode()
    else:
        original = h.facts.store.transaction

        @contextmanager
        def failed_commit() -> Iterator[None]:
            with original():
                yield
                raise RuntimeError("private commit detail")

        monkeypatch.setattr(h.facts.store, "transaction", failed_commit)
    result = call(app, query=query)
    assert result.status == 503 and result.body == {"code": "access_unavailable"}
    assert h.facts.store.rolled_back == 1 and h.facts.store.committed == 0
    if failure == "commit":
        assert len(h.reader.calls) == 1


def composition_harness(monkeypatch: pytest.MonkeyPatch) -> Harness:
    configure_synthetic_environment(monkeypatch)
    monkeypatch.setenv("PLATFORM_AUTHORIZATION_ENVIRONMENT", "TEST")
    monkeypatch.delenv("PLATFORM_ACCOUNT_LABEL_READER_FILE", raising=False)
    monkeypatch.delenv("PLATFORM_CAPABILITY_RUNTIME", raising=False)
    h = Harness(monkeypatch)
    dsn = os.environ["PLATFORM_DATABASE_URL"]  # Set by the synthetic fixture above.
    monkeypatch.setattr(h.facts.store, "_dsn", dsn, raising=False)
    monkeypatch.setattr(h.facts.access.directory, "_dsn", dsn, raising=False)
    return h


@pytest.mark.parametrize("development", [False, True])
def test_factories_construct_one_graph_without_startup_io(
    monkeypatch: pytest.MonkeyPatch, development: bool
) -> None:
    composition_harness(monkeypatch)
    monkeypatch.delenv("SSLKEYLOGFILE", raising=False)
    observations: list[object] = []

    def forbidden(*args: object, **kwargs: object) -> Any:
        observations.append("unexpected I/O")
        raise OSError("synthetic forbidden startup I/O")

    def reader(issuer: str | None) -> None:
        observations.append(issuer)

    monkeypatch.setattr(psycopg, "connect", forbidden)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(PostgresAccessRepository, "trust_configuration", forbidden)
    monkeypatch.setattr(main, "build_account_reader", reader)
    app = (
        main.create_development_app(development_platform_access=True)
        if development else main.create_production_app()
    )
    labels, access = app.state.account_labels, app.state.access_application
    assert isinstance(labels, AccountLabels)
    assert isinstance(labels.source, PostgresAccountLabelRepository)
    assert labels.access is labels.source._access is access
    assert isinstance(access.repository, PostgresAccessRepository)
    assert isinstance(access.directory, PostgresPrincipalDirectory)
    assert labels.source._dsn == access.repository._dsn == access.directory._dsn
    assert [middleware.kwargs.get("access") for middleware in app.user_middleware] == [access]
    expected = PlatformAccessMode.DEVELOPMENT if development else PlatformAccessMode.ENFORCED
    assert access.authorization.platform_access_mode is expected
    assert observations == ["https://issuer.example.test/realms/synthetic"]
    assert labels.reader is None


def test_composed_default_reader_is_unavailable_without_reading_bindings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    h = composition_harness(monkeypatch)
    app = main.create_app(access_application=h.facts.access)
    seen: list[object] = []

    def forbidden(target: UUID) -> None:
        seen.append(target)
        raise OSError("disabled reader must not read bindings")

    monkeypatch.setattr(app.state.account_labels.source, "subject", forbidden)
    result = call(app)
    assert result.status == 200
    assert result.body == {
        "items": [{"platform_user_id": str(ACTOR), "username": None, "status": "unavailable"}]
    }
    assert app.state.account_labels.reader is None and seen == []


@pytest.mark.parametrize("missing", ["dsn", "repository", "directory"])
def test_unconfigured_or_mismatched_source_has_no_fallback(
    monkeypatch: pytest.MonkeyPatch, missing: str
) -> None:
    h = composition_harness(monkeypatch)
    if missing == "dsn":
        monkeypatch.delenv("PLATFORM_DATABASE_URL")
    else:
        monkeypatch.setattr(getattr(h.facts.access, missing), "_dsn", "other-database")
    app = main.create_app(access_application=h.facts.access)
    result = call(app)
    assert result.status == 503 and result.body == {"code": "access_unavailable"}
    assert not hasattr(app.state, "account_labels")
    assert h.source.calls == h.reader.calls == []


@pytest.mark.parametrize("mismatch", ["dsn", "environment", "missing"])
def test_reader_needs_matching_bootstrap_graph(
    monkeypatch: pytest.MonkeyPatch, mismatch: str
) -> None:
    h = composition_harness(monkeypatch)
    configuration = BootstrapConfiguration(
        "other" if mismatch == "dsn" else os.environ["PLATFORM_DATABASE_URL"],
        "https://untrusted.invalid/realms/other",
        "other" if mismatch == "environment" else "TEST",
    )
    monkeypatch.setattr(
        main, "read_bootstrap_configuration_from_environment",
        lambda: None if mismatch == "missing" else configuration,
    )
    issuers: list[str | None] = []

    def reader(issuer: str | None) -> None:
        issuers.append(issuer)

    monkeypatch.setattr(main, "build_account_reader", reader)
    app = main.create_app(access_application=h.facts.access)
    assert app.state.account_labels.reader is None
    assert issuers == [None]
    assert call(app).status == 200


def test_injected_labels_must_share_the_exact_access_application(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    h = composition_harness(monkeypatch)
    other = Harness(monkeypatch)
    for access in (None, other.facts.access):
        with pytest.raises(ValueError):
            main.create_app(access_application=access, account_labels=h.service)
    app = main.create_app(access_application=h.facts.access, account_labels=h.service)
    assert app.state.account_labels is h.service
    assert call(app).body["items"][0]["username"] == "用戶Admin"


@pytest.mark.parametrize("issuer", [None, "https://different.invalid/realms/other"])
def test_auto_reader_cannot_cross_the_existing_verifier_issuer(
    monkeypatch: pytest.MonkeyPatch, issuer: str | None,
) -> None:
    h = composition_harness(monkeypatch)
    monkeypatch.setattr(h.facts.access.verifier, "_issuer", issuer, raising=False)
    seen: list[str | None] = []

    def reader(value: str | None) -> None:
        seen.append(value)

    monkeypatch.setattr(main, "build_account_reader", reader)
    app = main.create_app(access_application=h.facts.access)
    assert seen == [None] and app.state.account_labels.reader is None
    assert call(app).body["items"][0]["username"] is None
    assert h.source.calls == h.reader.calls == []


def test_production_without_access_keeps_account_route_private(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("PLATFORM_DATABASE_URL", raising=False)
    monkeypatch.setattr(main, "build_access_application_from_environment", lambda: None)
    result = call(main.create_production_app())
    assert result.status == 503 and result.body == {"code": "access_unavailable"}
