"""Ownership failures stop before caller can use or clean a different engine."""

import json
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
