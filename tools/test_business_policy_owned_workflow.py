"""Ownership failures stop before caller can use or clean a different engine."""

import json
import socket
from types import SimpleNamespace

import pytest

from tools import business_policy_owned_workflow as owned


def test_only_the_canonical_pinned_engine_is_selected():
    assert "@sha256:" in owned.IMAGE
    assert owned.IMAGE in owned.LOCK


@pytest.mark.parametrize(
    "tamper", ["owner", "peer", "network", "mount", "port", "image"]
)
def test_workflow_binding_rejects_unowned_resources(monkeypatch, tamper):
    database = SimpleNamespace(
        endpoint="unix:///test.sock", container_id="db", verify=lambda: None
    )
    network = {
        "Id": "network",
        "Labels": {owned.LABEL: "owner"},
        "Containers": {"db": {}, "engine": {}},
    }
    state = {
        "Id": "engine",
        "Name": "/name",
        "Image": "sha256:owned",
        "Config": {"Image": owned.IMAGE, "Labels": {owned.LABEL: "owner"}},
        "Mounts": [],
        "HostConfig": {"AutoRemove": True},
        "NetworkSettings": {
            "Ports": {"8080/tcp": [{"HostIp": "127.0.0.1", "HostPort": "12000"}]},
            "Networks": {"owned": {"NetworkID": "network"}},
        },
    }
    if tamper == "owner":
        network["Labels"][owned.LABEL] = "other"
    elif tamper == "peer":
        network["Containers"]["unrelated"] = {}
    elif tamper == "network":
        state["NetworkSettings"]["Networks"]["owned"]["NetworkID"] = "other"
    elif tamper == "mount":
        state["Mounts"] = [{"Type": "bind", "Source": "/unrelated"}]
    elif tamper == "port":
        state["NetworkSettings"]["Ports"]["8080/tcp"][0]["HostIp"] = "0.0.0.0"
    else:
        state["Image"] = "sha256:other"
    calls = []

    def docker(endpoint, *args):
        calls.append(args)
        return json.dumps([network if args[0] == "network" else state])

    monkeypatch.setattr(owned, "_docker", docker)
    target = owned.OwnedWorkflow(
        database, "network", "engine", "name", "owner", "sha256:owned", 12000
    )
    with pytest.raises(ValueError, match="ownership_unproven"):
        target.verify()
    assert all(call[0] in ("network", "inspect") for call in calls)


def test_adapter_uses_localhost_only_after_ownership_verification(monkeypatch):
    from unittest.mock import Mock

    import workflow_adapter

    target = owned.OwnedWorkflow(None, "network", "engine", "name", "owner", "sha256:owned", 12000)
    verify, factory = Mock(), Mock()
    monkeypatch.setattr(owned.OwnedWorkflow, "verify", verify)
    monkeypatch.setattr(workflow_adapter, "WorkflowEngineAdapter", factory)
    monkeypatch.setattr(owned.socket, "getaddrinfo", lambda *args, **kwargs: [
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 12000)),
    ])
    assert target.adapter() is factory.return_value
    verify.assert_called_once_with()
    assert factory.call_args.args[0] == "http://localhost:12000/flowable-rest/service"
    verify.side_effect = ValueError("ownership_unproven")
    factory.reset_mock()
    with pytest.raises(ValueError, match="ownership_unproven"):
        target.adapter()
    factory.assert_not_called()


@pytest.mark.parametrize("address", ["192.0.2.1", "127.0.0.2", "::1"])
def test_localhost_cannot_resolve_to_unowned_address_or_only_ipv6(monkeypatch, address):
    family = socket.AF_INET6 if ":" in address else socket.AF_INET
    monkeypatch.setattr(owned.socket, "getaddrinfo", lambda *args, **kwargs: [
        (family, socket.SOCK_STREAM, 6, "", (address, 12000)),
    ])
    with pytest.raises(ValueError, match="resolution_unproven"):
        owned._localhost_endpoint(12000)


@pytest.mark.parametrize("connect_result", [0, 61])
def test_dual_stack_refuses_another_ipv6_listener(monkeypatch, connect_result):
    from unittest.mock import MagicMock

    monkeypatch.setattr(owned.socket, "getaddrinfo", lambda *args, **kwargs: [
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 12000)),
        (socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("::1", 12000)),
    ])
    probe = MagicMock()
    probe.__enter__.return_value.connect_ex.return_value = connect_result
    monkeypatch.setattr(owned.socket, "socket", lambda *args: probe)
    if connect_result == 0:
        with pytest.raises(ValueError, match="unowned_ipv6_listener"):
            owned._localhost_endpoint(12000)
    else:
        assert owned._localhost_endpoint(12000) == "http://localhost:12000"
    probe.__enter__.return_value.connect_ex.assert_called_once_with(("::1", 12000))
