"""Synthetic Keycloak and durable-journal ports; no network or real password."""

from dataclasses import replace
from uuid import uuid4

import pytest
from pydantic import SecretStr

from agent_platform_api.authorization.default_admin import DefaultAdminInitializer
from agent_platform_api.persistence.installation_admin import AdminSetup

ISSUER = "https://identity.invalid/realms/deployment"


class Journal:
    def __init__(self):
        self.state = AdminSetup(uuid4(), ISSUER, "TEST", "admin", None, None, "reserved")
        self.fail = False

    def reserve(self, issuer, environment):
        assert (issuer, environment) == (ISSUER, "TEST")
        return self.state

    def record_identity(self, setup, subject):
        self.state = replace(setup, external_subject=subject, stage="identity_created")
        return self.state

    def complete(self, setup):
        if self.fail:
            raise RuntimeError("synthetic database unavailable")
        if self.state.stage != "complete":
            self.state = replace(setup, platform_user_id=uuid4(), stage="complete")
        return self.state


class Keycloak:
    def __init__(self):
        self.users = []
        self.posts = []
        self.unknown = False

    def request(self, method, path, body=None, *, expected=200):
        if method == "GET":
            return self.users if "/users?" in path else {"realm": "deployment", "enabled": True}
        assert method == "POST" and path.endswith("/users") and expected == 201
        self.posts.append(body)
        self.users = [{k: v for k, v in body.items() if k != "credentials"} | {"id": str(uuid4())}]
        if self.unknown:
            raise RuntimeError("synthetic password must never escape")


def initialize(journal, keycloak, password=lambda: SecretStr("synthetic-password-only")):
    return DefaultAdminInitializer(journal, keycloak).initialize(
        issuer=ISSUER, realm="deployment", environment="TEST", password=password
    )


def test_first_login_change_and_repeat_never_resets_password_or_recreates():
    journal, keycloak = Journal(), Keycloak()
    result = initialize(journal, keycloak)
    assert result.stage == "complete"
    assert keycloak.posts[0]["requiredActions"] == ["UPDATE_PASSWORD"]
    assert keycloak.posts[0]["credentials"] == [
        {"type": "password", "value": "synthetic-password-only", "temporary": True}
    ]
    assert (
        initialize(journal, keycloak, lambda: pytest.fail("must not request password again"))
        == result
    )
    assert len(keycloak.posts) == 1
    assert "password" not in repr(journal.state)


@pytest.mark.parametrize("unknown", [False, True])
def test_partial_setup_resumes_only_owned_identity_without_password_reset(unknown):
    journal, keycloak = Journal(), Keycloak()
    keycloak.unknown, journal.fail = unknown, not unknown
    with pytest.raises(
        ValueError, match="^default_admin_setup_not_confirmed_inspect_before_retry$"
    ):
        initialize(journal, keycloak)
    assert len(keycloak.posts) == 1
    keycloak.unknown = journal.fail = False
    assert (
        initialize(journal, keycloak, lambda: pytest.fail("no password reset")).stage == "complete"
    )
    assert len(keycloak.posts) == 1


def test_preexisting_unowned_admin_is_never_overwritten():
    journal, keycloak = Journal(), Keycloak()
    keycloak.users = [{"username": "admin", "id": str(uuid4()), "enabled": True}]
    with pytest.raises(ValueError):
        initialize(journal, keycloak, lambda: pytest.fail("collision before password"))
    assert keycloak.posts == [] and journal.state.stage == "reserved"


def test_recorded_missing_or_changed_identity_does_not_recreate():
    journal, keycloak = Journal(), Keycloak()
    initialize(journal, keycloak)
    for rows in ([], [keycloak.users[0] | {"id": str(uuid4())}]):
        keycloak.users = rows
        with pytest.raises(ValueError):
            initialize(journal, keycloak, lambda: pytest.fail("no reset"))
    assert len(keycloak.posts) == 1
