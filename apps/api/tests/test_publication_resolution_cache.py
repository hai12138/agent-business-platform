"""Router prepare(): each publication is resolved once per call; nothing else is cached."""

from contextlib import nullcontext
from types import SimpleNamespace
from uuid import UUID

import pytest

from agent_platform_api.agent.errors import PublicationError
from agent_platform_api.agent.publication import (
    BusinessPublicationService,
    publication_resolution_cache,
)

CAPABILITIES, TASKS = 15, 25


def service(disabled: set[UUID] | None = None) -> tuple[BusinessPublicationService, dict[str, int]]:
    counts = {"publication": 0, "version": 0, "dependencies": 0}
    disabled = disabled or set()

    def publication(identifier: UUID) -> SimpleNamespace:
        counts["publication"] += 1
        return SimpleNamespace(enabled=identifier not in disabled, candidate_id=identifier)

    def version(*_args: object) -> SimpleNamespace:
        counts["version"] += 1
        return SimpleNamespace(integrity_hash="h", blueprint=None)

    repository = SimpleNamespace(
        transaction=nullcontext,
        publication=publication,
        candidate=lambda identifier: SimpleNamespace(
            id=identifier,
            business_hash="h",
            mapping=SimpleNamespace(business_id=1, business_version_id=2),
            declaration=SimpleNamespace(kind="Action"),
        ),
    )
    built = BusinessPublicationService.__new__(BusinessPublicationService)
    built.repository = repository  # type: ignore[assignment]
    built.modeling = SimpleNamespace(version=version, plugin_qualification=None)  # type: ignore[assignment]
    built.runtime_dependencies = SimpleNamespace(  # type: ignore[assignment]
        require=lambda _version, _qualification=None: counts.__setitem__(
            "dependencies", counts["dependencies"] + 1
        )
    )
    return built, counts


def inspect_everything(built: BusinessPublicationService) -> list[UUID]:
    """prepare(): one resolve per capability, then one per (task capability, task) inspect."""
    ids = [UUID(int=i + 1) for i in range(CAPABILITIES)]
    seen = [built.resolve_available(identifier).id for identifier in ids]
    for identifier in ids:
        for _task in range(TASKS):
            seen.append(built.resolve_available(identifier).id)
    return seen


def test_one_prepare_resolves_each_publication_once_instead_of_per_task() -> None:
    plain, before = service()
    expected = inspect_everything(plain)
    cached, after = service()
    with publication_resolution_cache():
        assert inspect_everything(cached) == expected
    assert before == {"publication": 390, "version": 390, "dependencies": 390}
    assert after == {"publication": 15, "version": 15, "dependencies": 1}


def test_the_cache_ends_with_the_call_and_never_serves_a_later_one() -> None:
    built, counts = service()
    identifier = UUID(int=1)
    with publication_resolution_cache():
        built.resolve_available(identifier)
        with publication_resolution_cache():
            built.resolve_available(identifier)
    assert counts["version"] == 1
    built.resolve_available(identifier)
    built.resolve_available(identifier)
    assert counts["version"] == 3
    with publication_resolution_cache():
        built.resolve_available(identifier)
    assert counts["version"] == 4


def test_failures_are_not_cached_and_keep_raising_every_time() -> None:
    off = UUID(int=9)
    built, counts = service({off})
    with publication_resolution_cache():
        for _ in range(3):
            with pytest.raises(PublicationError, match="publication_disabled"):
                built.resolve_available(off)
    assert counts["publication"] == 3
    other, _ = service()
    assert other is not built


def test_two_services_do_not_share_cached_candidates() -> None:
    first, _ = service()
    second, second_counts = service()
    with publication_resolution_cache():
        first.resolve_available(UUID(int=1))
        second.resolve_available(UUID(int=1))
        second.resolve_available(UUID(int=1))
    assert second_counts["version"] == 1


def test_dependencies_are_checked_once_per_frozen_version_inside_a_scope_only() -> None:
    built, counts = service()
    with publication_resolution_cache():
        for number in range(1, 6):
            built.resolve_available(UUID(int=number))
    assert counts["dependencies"] == 1 and counts["publication"] == 5
    for number in range(1, 6):
        built.resolve_available(UUID(int=number))
    assert counts["dependencies"] == 6


def test_a_failed_dependency_check_is_never_remembered() -> None:
    built, counts = service()
    attempts: list[int] = []

    def failing(_version: object, _qualification: object = None) -> None:
        attempts.append(1)
        raise PublicationError("authoritative_dependencies_required")

    built.runtime_dependencies = SimpleNamespace(require=failing)  # type: ignore[assignment]
    with publication_resolution_cache():
        for _ in range(3):
            with pytest.raises(PublicationError, match="authoritative_dependencies_required"):
                built.resolve_available(UUID(int=1))
    assert len(attempts) == 3 and counts["publication"] == 3
