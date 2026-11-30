"""Publication gates a plugin-runtime version with the same plugin qualification as readiness."""

from types import SimpleNamespace
from typing import Any, cast

import pytest

from agent_platform_api.agent import publication as publication_module
from agent_platform_api.agent import runtime_dependencies as dependencies_module
from agent_platform_api.agent.errors import PublicationError
from agent_platform_api.agent.publication import BusinessPublicationService
from agent_platform_api.agent.runtime_dependencies import RuntimeDependencyValidator

QUALIFICATION = object()


def readiness(ready: bool) -> SimpleNamespace:
    return SimpleNamespace(test_ready=ready, evidence_origin="authoritative")


def service(validator: Any) -> BusinessPublicationService:
    modeling = SimpleNamespace(
        plugin_qualification=QUALIFICATION, resolver=SimpleNamespace(catalog=object())
    )
    return BusinessPublicationService(
        cast(Any, object()),
        cast(Any, modeling),
        cast(Any, object()),
        runtime_dependencies=validator,
    )


def test_unreferenced_policy_versions_are_evaluated_with_plugin_qualification(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[object] = []

    def evaluate(blueprint: object, resolver: object, plugin_qualification: object = None):
        seen.append(plugin_qualification)
        return readiness(plugin_qualification is QUALIFICATION)

    monkeypatch.setattr(publication_module, "policy_references", lambda blueprint: ())
    monkeypatch.setattr(publication_module, "evaluate", evaluate)
    validator = SimpleNamespace(egress=None)
    service(validator).require_frozen(SimpleNamespace(blueprint=object(), business_id=None))
    assert seen == [QUALIFICATION]


def test_policy_referencing_versions_pass_plugin_qualification_to_the_validator(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[object, object]] = []

    def require(version: object, qualification: object = None) -> None:
        calls.append((version, qualification))

    validator = SimpleNamespace(egress=None, require=require)
    monkeypatch.setattr(publication_module, "policy_references", lambda blueprint: ("policy",))
    version = SimpleNamespace(blueprint=object())
    service(validator).require_frozen(version)
    assert calls == [(version, QUALIFICATION)]


def test_validator_fails_closed_without_qualification_and_passes_it_to_readiness(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[object] = []

    def evaluate(blueprint: object, resolver: object, plugin_qualification: object = None):
        seen.append(plugin_qualification)
        return readiness(plugin_qualification is QUALIFICATION)

    monkeypatch.setattr(dependencies_module, "evaluate", evaluate)
    monkeypatch.setattr(dependencies_module, "policy_references", lambda blueprint: ())
    monkeypatch.setattr(dependencies_module, "snapshot_hash", lambda value: "hash")
    version = cast(
        Any,
        SimpleNamespace(
            blueprint=object(), integrity_hash="hash", model_dump=lambda mode: {}, business_id=None
        ),
    )
    validator = RuntimeDependencyValidator(cast(Any, object()))
    validator.require(version, cast(Any, QUALIFICATION))
    with pytest.raises(PublicationError, match="authoritative_dependencies_required"):
        validator.require(version)
    assert seen == [QUALIFICATION, None]


class Published:
    def __init__(self, rows: dict[tuple[object, int], SimpleNamespace], error: type[Exception]):
        self.rows, self.error = rows, error

    def published(self, identity: object, version: int) -> SimpleNamespace:
        if (identity, version) not in self.rows:
            raise self.error("not_found")
        return self.rows[(identity, version)]


def test_runtime_catalog_answers_exact_published_plugin_and_channel_versions() -> None:
    from uuid import uuid4

    from agent_platform_api.business.domain import ResourceKind
    from agent_platform_api.business.resources import StaticResourceCatalog
    from agent_platform_api.notification_channels.domain import ChannelError
    from agent_platform_api.plugins.domain import PluginError

    manifest, disabled, channel = uuid4(), uuid4(), uuid4()

    def row(identity: object, version: int, off: bool = False) -> SimpleNamespace:
        return SimpleNamespace(
            id=identity,
            version=version,
            disabled=off,
            configuration=SimpleNamespace(name="示例"),
            configuration_digest="d" * 64,
        )

    validator = RuntimeDependencyValidator(StaticResourceCatalog(()))
    assert validator.resolver.confirm(ResourceKind.PLUGIN, manifest, "2").state == (
        "missing_dependency"
    )
    validator.published = dependencies_module.PublishedResources(
        Published(
            {(manifest, 2): row(manifest, 2), (disabled, 1): row(disabled, 1, True)}, PluginError
        ),
        Published({(channel, 2): row(channel, 2)}, ChannelError),
    )
    confirm = validator.resolver.confirm
    assert confirm(ResourceKind.PLUGIN, manifest, "2").state == "confirmed_binding"
    assert confirm(ResourceKind.CHANNEL, channel, "2").state == "confirmed_binding"
    # Unpublished versions, disabled manifests, malformed versions and kind confusion fail closed.
    assert confirm(ResourceKind.PLUGIN, manifest, "1").state == "missing_dependency"
    assert confirm(ResourceKind.PLUGIN, disabled, "1").state == "missing_dependency"
    assert confirm(ResourceKind.PLUGIN, manifest, "02").state == "missing_dependency"
    assert confirm(ResourceKind.CHANNEL, manifest, "2").state == "missing_dependency"
    assert confirm(ResourceKind.PLUGIN, channel, "2").state == "missing_dependency"
