from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.authorization.http import _route
from agent_platform_api.capability.errors import CapabilityConflict, CapabilityNotFound
from agent_platform_api.integrations.application import IntegrationApplication
from agent_platform_api.integrations.registry import IntegrationRegistry


def test_original_source_request_retains_one_source_and_audit_event():
    rows, events = {}, []

    def get(identifier):
        if identifier not in rows:
            raise CapabilityNotFound()
        return rows[identifier]

    def save(row, event, _expected):
        rows[row.id] = row
        events.append(event)
        return row

    repository = Mock(source=get, save_source=Mock(side_effect=save), events=lambda _: events)
    registry = IntegrationRegistry(repository)
    values = dict(
        name="Callback", kind="event", actor_id=uuid4(), trace_id=uuid4(), identifier=uuid4()
    )
    first = registry.create_source(**values)
    rows[first.id] = first.model_copy(update={"revision": 2, "enabled": False})
    assert registry.create_source(**values) == rows[first.id]
    assert not rows[first.id].enabled  # A replay never re-enables an old resource.
    for change in ({"name": "changed"}, {"kind": "rest"}, {"actor_id": uuid4()}):
        with pytest.raises(CapabilityConflict):
            registry.create_source(**{**values, **change})
    repository.save_source.assert_called_once()
    assert len(events) == 1


def test_request_lookup_is_actor_bound_and_current_read_only():
    actor = Subject(uuid4(), SubjectKind.HUMAN)
    registry = Mock()
    app = IntegrationApplication(SimpleNamespace(current_subject=lambda: actor), registry)
    app.authority = Mock()
    request = uuid4()
    identifier = app._creation_id(request)
    app.creation_request(request)
    app.authority.require.assert_called_once_with("read", "data_source", identifier)
    registry.source.assert_called_once_with(identifier)
    registry.create_source.assert_not_called()
    actor = Subject(uuid4(), SubjectKind.HUMAN)
    assert app._creation_id(request) != identifier
    registry.reset_mock()
    app.authority.require.side_effect = AccessDeniedError()
    with pytest.raises(AccessDeniedError):
        app.creation_request(request)
    registry.source.assert_not_called()
    path = "/v1/data-sources/requests/" + str(request)
    assert _route("GET", path, b"").operation is None
    assert _route("POST", path, b"{}").operation.action == "unknown"
