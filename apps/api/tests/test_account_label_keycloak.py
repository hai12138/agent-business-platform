"""Synthetic exact-user projection and cumulative batch budget tests."""

from types import SimpleNamespace
from typing import Any
from urllib.parse import parse_qs

import pytest

from agent_platform_api.account_labels import keycloak
from agent_platform_api.account_labels.keycloak import KeycloakAccountReader

ISSUER = "https://trusted.invalid/auth/realms/test"


@pytest.fixture
def wire(monkeypatch: pytest.MonkeyPatch) -> Any:
    state = SimpleNamespace(now=10.0, calls=[], timers=[], response={}, token="synthetic",
                            failure=0, delay=0.0, origins=[])

    class Timer:
        def __init__(self, seconds: float) -> None:
            self.expires, self.closed = state.now + seconds, False
            state.timers.append(self)

        def limit(self, expires: float) -> None:
            self.expires = min(self.expires, expires)
            self.remaining()

        def remaining(self) -> float:
            if state.now >= self.expires:
                raise TimeoutError
            return float(self.expires - state.now)

        def close(self) -> None:
            self.closed = True

    class Transport:
        def __init__(self, host: str, port: int, *, plain_http: bool = False) -> None:
            state.origins.append((host, port))
            state.plain = plain_http

        def exchange(self, method: str, path: str, body: object,
                     headers: object, deadline: object) -> dict[str, object]:
            state.calls.append((method, path, body, headers, deadline))
            state.now += state.delay
            if len(state.calls) == state.failure:
                raise ValueError("synthetic private upstream detail")
            return ({"access_token": state.token, "token_type": "Bearer"}
                    if method == "POST" else dict(state.response))

    monkeypatch.setattr(keycloak, "monotonic", lambda: state.now)
    monkeypatch.setattr(keycloak, "NetworkDeadline", Timer)
    monkeypatch.setattr(keycloak, "AccountLabelTransport", Transport)
    state.reader = KeycloakAccountReader(ISSUER, "dedicated-reader", "synthetic-secret")
    state.response = {"id": "one", "enabled": True, "username": "用戶Admin",
                      "email": "synthetic-private", "attributes": {"private": "discard"}}
    return state


def test_exact_projection_one_token_and_same_deadline_for_whole_batch(wire: Any) -> None:
    result = wire.reader.read(("one", "two"), 15.0)
    assert result == {"one": "用戶Admin", "two": None}
    assert wire.origins == [("trusted.invalid", 443)]
    assert [(call[0], call[1]) for call in wire.calls] == [
        ("POST", "/auth/realms/test/protocol/openid-connect/token"),
        ("GET", "/auth/admin/realms/test/users/one"),
        ("GET", "/auth/admin/realms/test/users/two"),
    ]
    assert parse_qs(wire.calls[0][2].decode()) == {
        "grant_type": ["client_credentials"], "client_id": ["dedicated-reader"],
        "client_secret": ["synthetic-secret"],
    }
    assert len({id(call[4]) for call in wire.calls}) == 1
    assert wire.timers[0].expires == 15 and wire.timers[0].closed
    assert "synthetic-secret" not in repr(wire.reader)


@pytest.mark.parametrize("changes", [
    {"id": 1}, {"id": "other"}, {"enabled": 1}, {"enabled": False},
    {"serviceAccountClientId": "service"}, {"serviceAccountClientId": ""},
    {"username": " padded"}, {"username": "x\u202e"}, {"username": 123},
    {"username": "x\ud800"}, {"username": "x" * 257},
])
def test_invalid_user_representation_is_unavailable(wire: Any, changes: Any) -> None:
    wire.response.update(changes)
    assert wire.reader.read(("one",), 15.0) == {"one": None}
    assert len(wire.calls) == 2 and wire.timers[0].closed


def test_service_null_is_human_and_username_case_is_unchanged(wire: Any) -> None:
    wire.response.update(serviceAccountClientId=None, username="Alice.ADMIN")
    assert wire.reader.read(("one",), 15.0) == {"one": "Alice.ADMIN"}
    assert wire.calls[-1][3] == {"Authorization": "Bearer synthetic"}


@pytest.mark.parametrize("subject", [".", "..", "a/b", "a\\b", "a%2f..", "a?x", "a#x", ""])
def test_unsafe_subject_never_becomes_directory_or_query(wire: Any, subject: str) -> None:
    assert wire.reader.read((subject,), 15.0) == {}
    assert wire.calls == []


def test_opaque_id_is_one_encoded_path_segment(wire: Any) -> None:
    wire.response["id"] = "f:provider:用戶@example.invalid"
    assert wire.reader.read((wire.response["id"],), 15.0)[wire.response["id"]] == "用戶Admin"
    assert wire.calls[-1][1].endswith("/f%3Aprovider%3A%E7%94%A8%E6%88%B6%40example.invalid")


@pytest.mark.parametrize("expires", [10.0, 9.0, float("nan"), float("inf")])
def test_invalid_deadline_has_zero_network(wire: Any, expires: float) -> None:
    assert wire.reader.read(("one",), expires) == {}
    assert wire.calls == [] and wire.timers == []


@pytest.mark.parametrize("delay,count", [(5.0, 1), (2.6, 2)])
def test_cumulative_budget_stops_unfinished_lookups(wire: Any, delay: float, count: int) -> None:
    wire.delay = delay
    assert wire.reader.read(("one", "two"), 100.0) == {}
    assert len(wire.calls) == count and wire.timers[0].closed
    assert wire.timers[0].expires == 15.0


@pytest.mark.parametrize("failure,count", [(1, 1), (2, 3)])
def test_upstream_failure_never_refreshes_token_or_retries(
    wire: Any, failure: int, count: int
) -> None:
    wire.failure = failure
    result = wire.reader.read(("one", "two"), 15.0)
    assert not result or result == {"one": None, "two": None}
    assert len(wire.calls) == count
    assert sum(call[0] == "POST" for call in wire.calls) == 1
    assert wire.timers[0].closed


@pytest.mark.parametrize("token", [None, 123, "", "x\r\ny", "x" * 16385])
def test_invalid_token_never_reaches_user_lookup(wire: Any, token: Any) -> None:
    wire.token = token
    assert wire.reader.read(("one",), 15.0) == {}
    assert len(wire.calls) == 1 and wire.timers[0].closed


@pytest.mark.parametrize("issuer", [
    "http://trusted.invalid/realms/test", "https://other@trusted.invalid/realms/test",
    "https://trusted.invalid/realms/test?x=1", "https://trusted.invalid/realms/test/extra",
    "https://trusted.invalid/auth/../realms/test", "https://trusted.invalid/realms/..",
])
def test_invalid_issuer_never_constructs_transport(wire: Any, issuer: str) -> None:
    with pytest.raises(ValueError, match="^account_reader_configuration$"):
        KeycloakAccountReader(issuer, "reader", "synthetic-secret")
    assert wire.origins == [("trusted.invalid", 443)]


def test_internal_base_url_uses_the_internal_origin_and_paths(wire: Any) -> None:
    reader = KeycloakAccountReader(
        ISSUER, "dedicated-reader", "synthetic-secret", internal_base_url="http://keycloak:8080/auth"
    )
    assert wire.origins[-1] == ("keycloak", 8080) and wire.plain is True
    assert reader._token_path == "/auth/realms/test/protocol/openid-connect/token"
    assert reader._users_path == "/auth/admin/realms/test/users/"
    with pytest.raises(ValueError):
        KeycloakAccountReader(ISSUER, "dedicated-reader", "synthetic-secret", internal_base_url="ftp://x")


def test_without_an_internal_base_url_the_public_https_origin_is_used(wire: Any) -> None:
    KeycloakAccountReader(ISSUER, "dedicated-reader", "synthetic-secret")
    assert wire.origins[-1] == ("trusted.invalid", 443) and wire.plain is False
