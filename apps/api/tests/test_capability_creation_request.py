from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.authorization.http import _route
from agent_platform_api.capability.application import CapabilityApplication
from agent_platform_api.capability.domain import CapabilityKind
from agent_platform_api.capability.errors import CapabilityConflict, CapabilityNotFound
from agent_platform_api.capability.service import CapabilityRegistry


def test_creation_key_returns_exact_retained_candidate_without_a_second_insert():
    rows, events = {}, []

    def get(identifier, _version=1):
        if identifier not in rows:
            raise CapabilityNotFound()
        return rows[identifier]

    def save(row, event, _expected):
        rows[row.id] = row
        events.append(event)
        return row

    repository = Mock(get=get, save=Mock(side_effect=save), events=lambda _: tuple(events))
    registry = CapabilityRegistry(repository)
    values = dict(
        name="Synthetic write",
        kind=CapabilityKind.ACTION,
        source_id=uuid4(),
        actor_id=uuid4(),
        trace_id=uuid4(),
        identifier=uuid4(),
    )
    first = registry.detect(**values)
    assert registry.detect(**{**values, "trace_id": uuid4()}) == first
    assert repository.save.call_count == 1 and len(events) == 1
    for change in (
        {"name": "changed"},
        {"kind": CapabilityKind.QUERY},
        {"source_id": uuid4()},
        {"actor_id": uuid4()},
    ):
        with pytest.raises(CapabilityConflict):
            registry.detect(**{**values, **change})
    assert repository.save.call_count == 1


def test_creation_request_is_current_actor_derived_and_requires_current_read():
    actor = Subject(uuid4(), SubjectKind.HUMAN)
    access = SimpleNamespace(current_subject=lambda: actor)
    registry = Mock()
    app = CapabilityApplication(access, registry, Mock())
    app.require = Mock()
    request = uuid4()
    first = app._creation_id(request)
    app.creation_request(request)
    assert registry.get.call_args.args == (first, 1)
    actor = Subject(uuid4(), SubjectKind.HUMAN)
    assert app._creation_id(request) != first
    registry.reset_mock()
    app.require.side_effect = AccessDeniedError()
    with pytest.raises(AccessDeniedError):
        app.creation_request(request)
    registry.get.assert_not_called()
    path = "/v1/enterprise-capability-requests/" + str(request)
    assert _route("GET", path, b"").operation is None
    assert _route("POST", path, b"{}").operation.action == "unknown"
