"""KeycloakUserAdmin against an injected fake opener; no network or secrets."""

import io
import json
from urllib.error import HTTPError, URLError
from urllib.request import Request

import pytest
from pydantic import SecretStr

from agent_platform_api.accounts.errors import (
    AccountConflictError,
    AccountNotFoundError,
    IdentityAdminUnavailableError,
)
from agent_platform_api.accounts.keycloak_admin import KeycloakUser, KeycloakUserAdmin

ISSUER = "https://identity.invalid/realms/test"
SECRET = "synthetic-client-secret"
PASSWORD = "synthetic-password-123"


class FakeHeaders:
    def __init__(self, values):
        self._values = {key.lower(): value for key, value in values.items()}

    def get_content_type(self):
        return self._values.get("content-type", "text/plain")


class FakeResponse:
    def __init__(
        self, status=200, payload=None, content_type="application/json", raw=None, headers=None
    ):
        self.status = status
        self._raw = raw if raw is not None else json.dumps(payload).encode()
        values = dict(headers or {})
        if content_type is not None:
            values["content-type"] = content_type
        self.headers = FakeHeaders(values)

    def read(self, limit=-1):
        return self._raw[:limit] if limit >= 0 else self._raw

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class FakeOpener:
    """Routes canned responses by method+path suffix; records every request."""

    def __init__(self):
        self.requests = []
        self.routes = {}
        self.failure = None

    def open(self, request: Request, timeout: float):
        assert isinstance(request, Request) and timeout > 0
        self.requests.append(request)
        if self.failure is not None:
            raise self.failure
        url = request.full_url
        for (method, marker), outcome in self.routes.items():
            if request.get_method() == method and marker in url:
                if isinstance(outcome, Exception):
                    raise outcome
                return outcome(request) if callable(outcome) else outcome
        raise AssertionError(f"unrouted {request.get_method()} {url}")


def http_error(code):
    return HTTPError("https://identity.invalid/x", code, "err", {}, io.BytesIO(b"{}"))


def token_response(_request):
    return FakeResponse(
        payload={"access_token": "synthetic-token", "token_type": "Bearer", "expires_in": 300}
    )


def admin(**kwargs):
    opener = FakeOpener()
    opener.routes[("POST", "/protocol/openid-connect/token")] = token_response
    instance = KeycloakUserAdmin(ISSUER, "platform-identity-admin", SECRET, opener=opener)
    return instance, opener


def user_row(**overrides):
    row = {
        "id": "subject-1",
        "username": "person1",
        "enabled": True,
        "attributes": {"platform_managed": ["true"]},
    }
    row.update(overrides)
    return row


def test_find_by_username_exact_and_attributes():
    instance, opener = admin()
    opener.routes[("GET", "/users?")] = FakeResponse(payload=[user_row()])
    user = instance.find_by_username("person1")
    assert user == KeycloakUser(
        id="subject-1",
        username="person1",
        enabled=True,
        attributes={"platform_managed": ("true",)},
        service_account_client_id=None,
    )
    url = opener.requests[-1].full_url
    assert "username=person1" in url and "exact=true" in url and "max=2" in url


def test_find_by_username_ambiguity_and_mismatch():
    instance, opener = admin()
    opener.routes[("GET", "/users?")] = FakeResponse(payload=[user_row(), user_row(id="s2")])
    with pytest.raises(AccountConflictError):
        instance.find_by_username("person1")
    opener.routes[("GET", "/users?")] = FakeResponse(payload=[user_row(username="other")])
    with pytest.raises(AccountConflictError):
        instance.find_by_username("person1")
    service = user_row(serviceAccountClientId="client-1")
    opener.routes[("GET", "/users?")] = FakeResponse(payload=[service])
    assert instance.find_by_username("person1") is None


def test_create_user_body_and_readback():
    instance, opener = admin()
    created = []

    def post(request):
        created.append(json.loads(request.data or b""))
        return FakeResponse(status=201, raw=b"")

    opener.routes[("POST", "/users")] = post
    opener.routes[("GET", "/users?")] = FakeResponse(
        payload=[user_row(attributes={"platform_managed": ["true"], "team": ["a"]})]
    )
    subject = instance.create_user(
        "person1", SecretStr(PASSWORD), {"platform_managed": ["true"], "team": ["a"]}
    )
    assert subject == "subject-1"
    body = created[0]
    assert body["enabled"] is True and "requiredActions" not in body
    assert body["credentials"] == [{"type": "password", "value": PASSWORD, "temporary": False}]
    assert body["attributes"] == {"platform_managed": ["true"], "team": ["a"]}


def test_create_user_conflict_and_no_secret_leakage():
    instance, opener = admin()
    opener.routes[("POST", "/users")] = http_error(409)
    with pytest.raises(AccountConflictError) as error:
        instance.create_user("person1", SecretStr(PASSWORD), {})
    assert PASSWORD not in str(error.value) and SECRET not in str(error.value)
    assert PASSWORD not in repr(error.value)


def test_reset_password_body():
    instance, opener = admin()
    bodies = []

    def put(request):
        bodies.append(json.loads(request.data or b""))
        return FakeResponse(status=204, raw=b"")

    opener.routes[("PUT", "/reset-password")] = put
    instance.reset_password("subject-1", SecretStr(PASSWORD))
    assert "/users/subject-1/reset-password" in opener.requests[-1].full_url
    assert bodies[0] == {"type": "password", "value": PASSWORD, "temporary": False}


def test_set_enabled_merges_representation():
    instance, opener = admin()
    opener.routes[("GET", "/users/subject-1")] = FakeResponse(
        payload=user_row() | {"email": "a@b.c", "firstName": "A"}
    )
    puts = []

    def put(request):
        puts.append(json.loads(request.data or b""))
        return FakeResponse(status=204, raw=b"")

    opener.routes[("PUT", "/users/subject-1")] = put
    instance.set_enabled("subject-1", False)
    assert puts[0]["enabled"] is False and puts[0]["username"] == "person1"
    opener.routes[("GET", "/users/subject-1")] = http_error(404)
    with pytest.raises(AccountNotFoundError):
        instance.set_enabled("subject-1", True)


def test_transport_and_status_errors_map_to_unavailable():
    for failure in (
        URLError("down"),
        http_error(401),
        http_error(403),
        http_error(500),
        FakeResponse(payload={"not": "a list"}, content_type="text/html"),
    ):
        instance, opener = admin()
        opener.routes[("GET", "/users?")] = failure
        with pytest.raises(IdentityAdminUnavailableError):
            instance.find_by_username("person1")


def test_bad_json_and_oversized_body_unavailable():
    instance, opener = admin()
    opener.routes[("GET", "/users?")] = FakeResponse(raw=b"{not json")
    with pytest.raises(IdentityAdminUnavailableError):
        instance.find_by_username("person1")
    instance, opener = admin()
    opener.routes[("GET", "/users?")] = FakeResponse(raw=b"x" * (256 * 1024 + 1))
    with pytest.raises(IdentityAdminUnavailableError):
        instance.find_by_username("person1")


def test_create_user_accepts_realm_201_without_body():
    """Real Keycloak answers POST /users with 201 + Location + empty body, no JSON type."""
    instance, opener = admin()
    opener.routes[("POST", "/users")] = FakeResponse(
        status=201,
        raw=b"",
        content_type=None,
        headers={
            "location": ISSUER + "/admin/realms/test/users/0de09f2d-9522-4241-a800-2cdefc2c17ce",
            "content-length": "0",
        },
    )
    opener.routes[("GET", "/users?")] = FakeResponse(
        payload=[user_row(attributes={"platform_managed": ["true"], "team": ["a"]})]
    )
    subject = instance.create_user(
        "person1", SecretStr(PASSWORD), {"platform_managed": ["true"], "team": ["a"]}
    )
    assert subject == "subject-1"
    assert "/users" in opener.requests[-2].full_url


def test_admin_port_post_201_empty_body_accepted():
    """DefaultAdminInitializer's POST .../users (expected=201) tolerates the empty 201."""
    instance, opener = admin()
    opener.routes[("POST", "/users")] = FakeResponse(
        status=201,
        raw=b"",
        content_type=None,
        headers={"location": ISSUER + "/admin/realms/test/users/abc", "content-length": "0"},
    )
    result = instance.request(
        "POST",
        "/realms/test/admin/realms/test/users",
        {"username": "admin"},
        expected=201,
    )
    assert result is None


def test_empty_body_responses_accepted_without_content_type():
    instance, opener = admin()
    opener.routes[("GET", "/users/subject-1")] = FakeResponse(
        status=200, raw=b"", content_type=None, headers={"content-length": "0"}
    )
    assert instance.request("GET", "/realms/test/admin/realms/test/users/subject-1") is None
    opener.routes[("PUT", "/reset-password")] = FakeResponse(status=204, raw=b"", content_type=None)
    instance.reset_password("subject-1", SecretStr(PASSWORD))


def test_nonempty_non_json_body_still_rejected():
    instance, opener = admin()
    opener.routes[("POST", "/users")] = FakeResponse(
        status=201, raw=b"<html>created</html>", content_type="text/html"
    )
    with pytest.raises(IdentityAdminUnavailableError):
        instance.create_user("person1", SecretStr(PASSWORD), {})
    instance, opener = admin()
    opener.routes[("GET", "/users?")] = FakeResponse(
        raw=b"<html>no</html>", content_type="text/html"
    )
    with pytest.raises(IdentityAdminUnavailableError):
        instance.find_by_username("person1")


def test_token_failure_unavailable():
    opener = FakeOpener()
    opener.routes[("POST", "/protocol/openid-connect/token")] = http_error(400)
    instance = KeycloakUserAdmin(ISSUER, "platform-identity-admin", SECRET, opener=opener)
    with pytest.raises(IdentityAdminUnavailableError):
        instance.find_by_username("person1")
    opener.routes[("POST", "/protocol/openid-connect/token")] = FakeResponse(
        payload={"access_token": "bad token!", "token_type": "Bearer", "expires_in": 300}
    )
    instance._token = None
    with pytest.raises(IdentityAdminUnavailableError):
        instance.find_by_username("person1")


def _create_body_capture(opener):
    bodies = []

    def post(request):
        bodies.append(json.loads(request.data or b""))
        return FakeResponse(status=201, raw=b"")

    opener.routes[("POST", "/users")] = post
    opener.routes[("GET", "/users?")] = FakeResponse(payload=[user_row()])
    return bodies


@pytest.mark.parametrize(
    ("display_name", "email", "first", "last"),
    [
        ("Mary Jane Watson", None, "Mary Jane", "Watson"),
        ("张三", None, "三", "张"),
        ("王", None, "王", "王"),
        ("Single", "a@example.com", "ingle", "S"),
    ],
)
def test_create_user_profile_fields_and_name_split(display_name, email, first, last):
    instance, opener = admin()
    bodies = _create_body_capture(opener)
    kwargs = {"display_name": display_name}
    if email is not None:
        kwargs["email"] = email
    instance.create_user("person1", SecretStr(PASSWORD), {}, **kwargs)
    body = bodies[0]
    assert body["firstName"] == first and body["lastName"] == last
    if email is None:
        assert "email" not in body and "emailVerified" not in body
    else:
        assert body["email"] == email and body["emailVerified"] is False
    assert "requiredActions" not in body


def test_create_user_without_profile_fields_unchanged():
    instance, opener = admin()
    bodies = _create_body_capture(opener)
    instance.create_user("person1", SecretStr(PASSWORD), {})
    body = bodies[0]
    assert "firstName" not in body and "lastName" not in body
    assert "email" not in body and "emailVerified" not in body


def test_internal_base_url_routes_calls_internally_with_the_public_realm():
    opener = FakeOpener()
    opener.routes[("POST", "/protocol/openid-connect/token")] = token_response
    opener.routes[("GET", "/users")] = lambda _r: FakeResponse(payload=[])
    instance = KeycloakUserAdmin(
        "https://public.example.test/auth/realms/abp",
        "platform-identity-admin",
        SECRET,
        opener=opener,
        internal_base_url="http://keycloak:8080/auth",
    )
    instance.request("GET", "/admin/realms/abp/users")
    urls = [r.full_url for r in opener.requests]
    assert urls[0] == "http://keycloak:8080/auth/realms/abp/protocol/openid-connect/token"
    assert urls[1] == "http://keycloak:8080/auth/admin/realms/abp/users"


def test_without_an_internal_base_url_the_public_issuer_is_used():
    opener = FakeOpener()
    opener.routes[("POST", "/protocol/openid-connect/token")] = token_response
    opener.routes[("GET", "/users")] = lambda _r: FakeResponse(payload=[])
    instance = KeycloakUserAdmin(
        "https://public.example.test/auth/realms/abp",
        "platform-identity-admin",
        SECRET,
        opener=opener,
    )
    instance.request("GET", "/auth/admin/realms/abp/users")
    assert (
        opener.requests[0].full_url
        == "https://public.example.test/auth/realms/abp/protocol/openid-connect/token"
    )
