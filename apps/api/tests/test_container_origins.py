"""Knowledge-engine origins: localhost only locally, internal service names only in container mode."""

from collections.abc import Iterator
from uuid import uuid4

import pytest

from agent_platform_api.content.configuration import ExactConfigurationReference
from agent_platform_api.knowledge_engine import origins
from agent_platform_api.knowledge_engine.domain import KnowledgeEngineError
from agent_platform_api.knowledge_engine.rc2_provisioning import ProvisioningPlan
from agent_platform_api.knowledge_engine.rc2_transport import LocalRc2Target


@pytest.fixture(autouse=True)
def local_mode() -> Iterator[None]:
    origins.reset()
    yield
    origins.reset()


def reference() -> ExactConfigurationReference:
    return ExactConfigurationReference(id=uuid4(), revision=1, sha256="0" * 64)


def target(endpoint: str) -> LocalRc2Target:
    return LocalRc2Target(endpoint, reference(), reference(), reference())


def plan(endpoint: str) -> ProvisioningPlan:
    return ProvisioningPlan(
        uuid4(), "tenant1", "provider1", "platform-knowledge-abc", endpoint, 4096
    )


def test_local_mode_accepts_only_localhost() -> None:
    assert target("https://localhost:19444").port() == 19444
    assert target("https://localhost:19444").host() == "localhost"
    plan("https://localhost:19445/v1").validate()
    for endpoint in (
        "https://platform:19444",
        "https://ragflow:9380",
        "https://evil.example:19444",
    ):
        with pytest.raises(KnowledgeEngineError):
            target(endpoint).port()
    with pytest.raises(KnowledgeEngineError):
        plan("https://platform:19445/v1").validate()
    assert not origins.host_allowed("platform")
    assert origins.address_allowed("localhost", "127.0.0.1")
    assert not origins.address_allowed("localhost", "10.0.0.5")
    assert not origins.address_allowed("platform", "10.0.0.5")


def test_container_mode_accepts_the_configured_internal_names_with_private_addresses_only() -> None:
    origins.configure_container(("platform", "ragflow"), ("ragflow", 9380))
    assert target("https://platform:19444").host() == "platform"
    plan("https://platform:19445/v1").validate()
    assert origins.engine_upstream() == ("ragflow", 9380)
    assert origins.address_allowed("platform", "172.20.0.4")
    assert not origins.address_allowed("platform", "8.8.8.8")
    assert origins.address_allowed("localhost", "127.0.0.1")
    for endpoint in ("https://other:19444", "http://platform:19444", "https://platform:19444/x"):
        with pytest.raises(KnowledgeEngineError):
            target(endpoint).port()
    with pytest.raises(KnowledgeEngineError):
        plan("https://other:19445/v1").validate()
    assert origins.listen_host("platform") == "0.0.0.0"  # noqa: S104
    assert origins.listen_host("localhost") == "localhost"
    assert origins.primary_host_allowed("0.0.0.0")  # noqa: S104


def test_local_mode_primary_host_stays_loopback_and_bad_configuration_is_refused() -> None:
    assert origins.primary_host_allowed("127.0.0.1") and origins.primary_host_allowed("localhost")
    assert not origins.primary_host_allowed("0.0.0.0")  # noqa: S104
    assert origins.engine_upstream() == ("localhost", 19380)
    with pytest.raises(ValueError):
        origins.configure_container(("localhost",))
    with pytest.raises(ValueError):
        origins.configure_container(())
