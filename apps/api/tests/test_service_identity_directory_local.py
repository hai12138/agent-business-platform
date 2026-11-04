"""Service directory uses the existing current-authority paging and HTTP boundary."""

from uuid import UUID

import pytest
from test_security_directory_http import composed_app, response
from test_security_directory_service import NOW, Fixture

from agent_platform_api.authorization.domain import DataScope, Subject, SubjectKind
from agent_platform_api.identity.domain import LifecycleStatus, ServiceIdentity


@pytest.fixture
def setup(monkeypatch):
    f = Fixture(monkeypatch)
    rows = tuple(
        ServiceIdentity(UUID(int=i), f"Service {i}", LifecycleStatus.ENABLED, NOW, NOW)
        for i in (21, 22, 23)
    )
    original = f.source.rows_for
    monkeypatch.setattr(
        f.source,
        "rows_for",
        lambda target: rows if target.resource == "service_identity" else original(target),
    )
    for row in rows:
        f.fact("service_identity", row.id, owner=Subject(row.id, SubjectKind.SERVICE))
    return f, rows, composed_app(f.access, f.service, monkeypatch)


def test_current_service_owner_projection_and_paging(setup):
    f, rows, app = setup
    f.grant("service_identity", scope=DataScope.EXPLICIT_RESOURCES, ids=(rows[1].id, rows[2].id))
    status, body, headers = response(app, "/v1/service-identities?limit=1&offset=0")
    assert status == 200
    assert [r["id"] for r in body["items"]] == [str(rows[1].id)]
    assert body["next_offset"] == 1
    assert body["items"][0]["principal_kind"] == "service"
    assert headers[b"cache-control"] == b"no-store"
    status, body, _ = response(app, "/v1/service-identities?limit=1&offset=1")
    assert status == 200 and body["next_offset"] is None
    assert body["items"][0]["id"] == str(rows[2].id)


@pytest.mark.parametrize(
    "query", ["?limit=1&limit=2", "?offset=-1", "?query=Service", "?limit=101"]
)
def test_malformed_service_directory_queries(setup, query):
    f, _, app = setup
    f.grant("service_identity")
    status, _, headers = response(app, "/v1/service-identities" + query)
    assert status == 422 and headers[b"cache-control"] == b"no-store"


def test_ungranted_human_and_machine_do_not_disclose_service_names(setup):
    _, _, app = setup
    for token in ("human", "machine"):
        status, body, headers = response(app, "/v1/service-identities", token=token)
        assert status == 403
        assert "Service 21" not in str(body)
        assert headers[b"cache-control"] == b"no-store"
