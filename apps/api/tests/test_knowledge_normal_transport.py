import socket
from collections.abc import Callable
from types import SimpleNamespace
from uuid import uuid4

import pytest
from pydantic import SecretStr

from agent_platform_api.knowledge_engine.domain import KnowledgeEngineError
from agent_platform_api.knowledge_engine.normal_rc2_transport import (
    NormalRc2Transport,
    normal_read_allowed,
)
from agent_platform_api.knowledge_engine.rc2_codec import Rc2WireRequest
from agent_platform_api.knowledge_engine.rc2_local_edge import EdgeError, Rc2LocalEdge
from agent_platform_api.knowledge_engine.rc2_provisioning import (
    ProvisioningPlan,
    ProvisioningRequest,
)


@pytest.fixture
def boundary(
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[NormalRc2Transport, list[str], dict[str, object], Callable[[], None]]:
    import agent_platform_api.knowledge_engine.normal_rc2_transport as module

    seen: list[str] = []
    options: dict[str, object] = {"fail": False, "revoked": False}

    def current() -> None:
        seen.append("current")
        if options["revoked"]:
            raise KnowledgeEngineError("revoked")

    def resolve() -> SecretStr:
        seen.append("credential")
        return SecretStr("synthetic-engine-only")

    class Connection:
        def __init__(self, *args: object) -> None:
            seen.append("construct")

        def connect(self) -> None:
            seen.append("tls")

        def request(
            self, method: str, path: str, *, body: bytes | None, headers: dict[str, str]
        ) -> None:
            assert headers["Authorization"] == "Bearer synthetic-engine-only"
            seen.append("send")

        def getresponse(self) -> SimpleNamespace:
            if options["fail"]:
                raise TimeoutError("synthetic_lost_response")
            options["revoked"] = True
            return SimpleNamespace(
                status=200,
                read=lambda limit: b'{"code":0,"data":null}',
                getheader=lambda name, default: (
                    "application/json" if name == "Content-Type" else default
                ),
            )

        def close(self) -> None:
            seen.append("close")

    monkeypatch.setattr(module, "_LocalConnection", Connection)
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *args, **kwargs: [
            (socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("::1", 19448)),
        ],
    )
    return NormalRc2Transport("https://localhost:19448", resolve), seen, options, current


def test_response_is_retained_before_post_send_authorization(
    boundary: tuple[NormalRc2Transport, list[str], dict[str, object], Callable[[], None]],
) -> None:
    transport, seen, _, current = boundary
    result = transport.send(Rc2WireRequest("POST", "/api/v1/datasets", b"{}"), current=current)
    assert result.status == 200
    assert seen == ["current", "construct", "tls", "credential", "current", "send", "close"]


def test_lost_response_has_one_possible_send_without_transport_retry(
    boundary: tuple[NormalRc2Transport, list[str], dict[str, object], Callable[[], None]],
) -> None:
    transport, seen, options, current = boundary
    options["fail"] = True
    with pytest.raises(KnowledgeEngineError, match="transport_unverified"):
        transport.send(Rc2WireRequest("POST", "/api/v1/datasets", b"{}"), current=current)
    assert seen.count("send") == 1 and seen[-1] == "close"


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/datasets/data1/documents/doc1/chunks?page=2&page_size=20",
        "/api/v1/datasets/data1/documents?id=doc1&page=1&page_size=1",
        "/api/v1/datasets?name=knowledge-command-11111111-1111-1111-1111-111111111111&page=1&page_size=2",
    ],
)
def test_normal_readback_is_opt_in_and_old_edge_routes_remain_closed(path: str) -> None:
    assert normal_read_allowed(path)
    old = Rc2LocalEdge("https://localhost:19448", allow_data=True)
    with pytest.raises(EdgeError):
        old._limit("GET", path, "application/json")
    normal = Rc2LocalEdge("https://localhost:19448", allow_data=True, allow_normal_readback=True)
    assert normal._limit("GET", path, "application/json") == 0


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/datasets/data1/documents/doc1/chunks?page=51&page_size=20",
        "/api/v1/datasets/data1/documents?id=doc1&page=1&page_size=100",
        "/api/v1/datasets/data1/documents?id=doc1&page=1&page_size=1&x=1",
    ],
)
def test_readback_page_contract_does_not_expand_to_arbitrary_lists(path: str) -> None:
    assert not normal_read_allowed(path)


def test_normal_operator_provisioning_is_distinct_from_ordinary_command_transport(boundary):
    transport, seen, _, current = boundary
    plan = ProvisioningPlan(
        uuid4(), "tenant", "provider", "normal-model", "https://localhost:19449/v1", 8192
    )
    path = "/api/v1/providers/provider/instances"
    with pytest.raises(KnowledgeEngineError, match="wire_request_denied"):
        transport.send(Rc2WireRequest("POST", path, b"{}"), current=current)
    assert not seen
    assert (
        transport.provision(plan, ProvisioningRequest("POST", path, b"{}"), current=current).status
        == 200
    )
    assert seen.count("send") == 1


def test_operator_unknown_create_is_not_retried_by_transport(boundary):
    transport, seen, options, current = boundary
    options["fail"] = True
    plan = ProvisioningPlan(
        uuid4(), "tenant", "provider", "normal-model", "https://localhost:19449/v1", 8192
    )
    with pytest.raises(KnowledgeEngineError, match="transport_unverified"):
        transport.provision(
            plan,
            ProvisioningRequest("POST", "/api/v1/providers/provider/instances", b"{}"),
            current=current,
        )
    assert seen.count("send") == 1


def test_operator_transport_does_not_read_preexisting_instance_details(boundary):
    transport, seen, _, current = boundary
    plan = ProvisioningPlan(
        uuid4(), "tenant", "provider", "normal-model", "https://localhost:19449/v1", 8192
    )
    with pytest.raises(KnowledgeEngineError, match="plan_denied"):
        transport.provision(
            plan,
            ProvisioningRequest("GET", "/api/v1/providers/provider/instances/other"),
            current=current,
        )
    assert not seen
