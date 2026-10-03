"""The approved Linux target has its own retained payload pin, never the Windows identity."""

from typing import Any

import pytest
from test_dsh_forwarding_profile import authorize, forwarding_gateway, request_for

from agent_platform_api.dsh.adapter import DshRuntimeAdapter, ToolBinding
from agent_platform_api.dsh.profile import DshGatewayProfile

LINUX_PAYLOAD = "e12d9dba1c8c28c2fe27a88defbb13383845a4946cf0625af304904d6224f672"


@pytest.mark.parametrize("target,payload,accepted", [
    ("PLATFORM_FORWARDING_LINUX", LINUX_PAYLOAD, True),
    ("PLATFORM_FORWARDING", LINUX_PAYLOAD, False),
    ("PLATFORM_FORWARDING_LINUX",
     "fd1dab0ecf95de844cab0b2b474a2fba14d8653ca311e070fb02d32183404c05", False),
    ("PLATFORM_FORWARDING_LINUX", "0" * 64, False),
])
def test_exact_linux_payload_is_admitted_only_by_its_explicit_profile(
    target: str, payload: str, accepted: bool,
) -> None:
    def linux_result(value: dict[str, Any]) -> None:
        value["runtime"]["payload_sha256"] = payload

    with forwarding_gateway(linux_result) as (endpoint, _received):
        result = DshRuntimeAdapter(
            endpoint, b"p" * 32,
            bindings=(ToolBinding("forward.action", "1", "action", "platform_action"),),
            authorize=authorize, profile=DshGatewayProfile[target],
        ).execute(request_for())
    if accepted:
        assert result.status == "success" and result.outcome_unknown is False
        assert isinstance(result.data, dict)
        command = result.data["result"]
        assert isinstance(command, dict) and command["state"] == "pending"
    else:
        assert (result.status, result.code, result.data) == ("error", "protocol_error", None)
        assert result.outcome_unknown is True


def test_linux_profile_keeps_closed_tool_binding_and_reference_input() -> None:
    with pytest.raises(ValueError, match="invalid_forwarding_binding"):
        DshRuntimeAdapter(
            "http://127.0.0.1:1", b"p" * 32,
            bindings=(ToolBinding("forward.action", "1", "action", "conformance_action"),),
            authorize=authorize, profile=DshGatewayProfile.PLATFORM_FORWARDING_LINUX,
        )
    with forwarding_gateway() as (endpoint, received):
        result = DshRuntimeAdapter(
            endpoint, b"p" * 32,
            bindings=(ToolBinding("forward.action", "1", "action", "platform_action"),),
            authorize=authorize, profile=DshGatewayProfile.PLATFORM_FORWARDING_LINUX,
        ).execute(request_for().model_copy(update={"input": {"invocation_ref": "invalid"}}))
    assert result.code == "malformed_input" and result.outcome_unknown is False
    assert received == []
