"""The catalogue reads one immutable Business version once per request, not once per publication."""

from types import SimpleNamespace
from uuid import uuid4

from agent_platform_api.agent.publication_catalogue import BusinessPublicationCatalogue
from agent_platform_api.request_scope import request_read_memo


def catalogue() -> tuple[BusinessPublicationCatalogue, list[tuple[object, object]]]:
    reads: list[tuple[object, object]] = []

    def version(business_id: object, version_id: object) -> object:
        reads.append((business_id, version_id))
        return SimpleNamespace(business_id=business_id, version_id=version_id)

    modeling = SimpleNamespace(service=SimpleNamespace(version=version))
    return BusinessPublicationCatalogue(SimpleNamespace(), modeling), reads  # type: ignore[arg-type]


def test_one_business_version_is_read_once_per_request_scope() -> None:
    subject, other, version_id, actor, trace = uuid4(), uuid4(), uuid4(), uuid4(), uuid4()
    instance, reads = catalogue()
    with request_read_memo():
        first = instance._version(subject, version_id, actor, trace)
        assert instance._version(subject, version_id, actor, trace) is first
        assert instance._version(subject, version_id, actor, trace) is first
        instance._version(other, version_id, actor, trace)
    assert reads == [(subject, version_id), (other, version_id)]


def test_nothing_is_remembered_outside_a_request_scope_or_across_scopes() -> None:
    business, version_id, actor, trace = uuid4(), uuid4(), uuid4(), uuid4()
    instance, reads = catalogue()
    instance._version(business, version_id, actor, trace)
    instance._version(business, version_id, actor, trace)
    with request_read_memo():
        instance._version(business, version_id, actor, trace)
    with request_read_memo():
        instance._version(business, version_id, actor, trace)
    assert len(reads) == 4
