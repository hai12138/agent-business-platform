"""Receipt recovery must never prepare, dispatch or disclose another actor's intent."""

from functools import partial
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.authorization.http import _route
from agent_platform_api.capability.application import CapabilityApplication
from agent_platform_api.capability.contracts import CapabilityReference, ProviderReference
from agent_platform_api.capability.errors import CapabilityNotFound, CapabilityUnavailable
from agent_platform_api.integrations.application import IntegrationApplication


@pytest.mark.parametrize("kind", ["test", "discovery"])
@pytest.mark.parametrize("case", ["found", "absent", "actor", "target", "revoked", "unconfigured"])
def test_original_request_read_boundary(kind: str, case: str) -> None:
    actor = Subject(uuid4(), SubjectKind.HUMAN)
    access = Mock()
    access.current_subject.return_value = actor
    reference = CapabilityReference(capability_id=uuid4(), version=2)
    source_id, request_id = uuid4(), uuid4()
    binding = ProviderReference(source_id=source_id, binding_id=uuid4(), revision=3)
    original = SimpleNamespace(actor=actor, capability=reference, binding=binding)
    if case == "actor":
        original.actor = Subject(uuid4(), SubjectKind.HUMAN)
    if case == "target":
        original.capability = reference.model_copy(update={"version": 1})
        original.binding = binding.model_copy(update={"source_id": uuid4()})
    service = Mock()
    service.repository.find.return_value = None if case == "absent" else original
    services = None if case == "unconfigured" else service
    if kind == "test":
        app = CapabilityApplication(access, Mock(), Mock(), services)
        authority = Mock()
        app.require = authority
        recover = partial(app.test_request, reference, request_id)
        required = (reference, "read")
    else:
        app = IntegrationApplication(access, Mock(), jobs=services)
        authority = Mock()
        app.authority.require = authority
        recover = partial(app.discovery_request, source_id, request_id)
        required = ("read", "data_source", source_id)
    if case == "revoked":
        authority.side_effect = AccessDeniedError()
        with pytest.raises(AccessDeniedError):
            recover()
        service.repository.find.assert_not_called()
    elif case == "unconfigured":
        with pytest.raises(CapabilityUnavailable):
            recover()
        service.repository.find.assert_not_called()
    elif case in {"absent", "actor", "target"}:
        with pytest.raises(CapabilityNotFound):
            recover()
        service.repository.find.assert_called_once_with(request_id)
    else:
        assert recover() is original
        service.repository.find.assert_called_once_with(request_id)
    authority.assert_called_once_with(*required)
    service.prepare.assert_not_called()
    service.dispatch.assert_not_called()
    service.repository.save.assert_not_called()


@pytest.mark.parametrize("resource", ["test", "discovery"])
def test_request_recovery_passes_closed_route_boundary_only_as_a_read(resource: str) -> None:
    target, request = uuid4(), uuid4()
    path = (
        f"/v1/enterprise-capabilities/{target}/versions/1/test-requests/{request}"
        if resource == "test"
        else f"/v1/data-sources/{target}/discovery/requests/{request}"
    )
    assert _route("GET", path, b"").operation is None
    for method in ("POST", "PUT", "DELETE", "PATCH"):
        operation = _route(method, path, b"{}").operation
        assert operation is not None and operation.action == "unknown"
    assert _route("GET", path + "/dispatch", b"").operation is not None
