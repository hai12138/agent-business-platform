"""Server check of the model reasoning routes, run inside the platform container.

    python -m tools.deploy.verify_model_reasoning --case deepseek-probe    [--model deepseek-flash]
    python -m tools.deploy.verify_model_reasoning --case deepseek-analyst  [--model deepseek-flash]
    python -m tools.deploy.verify_model_reasoning --case openai-analyst \\
        --endpoint https://dashscope.aliyuncs.com/compatible-mode/v1 \\
        --model qwen-plus --reasoning qwen

The API key is read from stdin only (never argv, environment or logs):
`printf %s "$KEY" | python -m ...`. Admission and claim objects are built in memory: no database
access, no ledger rows. The real transport runs once. Output is limited to: status, failure
code, http status, token counts, whether the final answer validated, elapsed seconds. Never any
content, reasoning text or key.
"""

from __future__ import annotations

import argparse
import json
import socket
import sys
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from ipaddress import ip_address
from typing import Any, TextIO
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from pydantic import SecretStr

CASES = ("deepseek-probe", "deepseek-analyst", "openai-analyst")
DEEPSEEK_ENDPOINT = "https://api.deepseek.com/chat/completions"
MANIFEST = "/run/abp/secrets/dsh-artifact-manifest.json"
CONTEXT: dict[str, Any] = {
    "conversation": [
        {"role": "user", "text": "I want a simple leave approval process."}
    ],
}
REASONING_MODES = (
    "deepseek",
    "qwen",
    "openai_effort",
    "glm",
    "vllm_template",
    "ollama_think",
    "none",
)


class Recorder:
    """Keeps only stage names, failure classes and the finite receipt vocabulary."""

    def __init__(self) -> None:
        self.stages: list[str] = []
        self.http_status: int | None = None
        self.failure_class = "none"
        self.dsh: dict[str, Any] = {}

    def observe(self, event: Any) -> None:
        self.stages.append(event.stage.value)
        if event.http_status is not None:
            self.http_status = event.http_status
        if event.failure_class.value != "none":
            self.failure_class = event.failure_class.value
        if event.dsh is not None:
            self.dsh = {
                k: v for k, v in event.dsh.projection().items() if k != "claim_id"
            }


def public_addresses(host: str) -> tuple[str, ...]:
    from agent_platform_api.provider_boundary import model_address_allowed

    found = {
        str(ip_address(row[4][0]))
        for row in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
        if model_address_allowed(str(ip_address(row[4][0])), "cloud")
    }
    return tuple(sorted(found))[:16]


def build(
    case: str,
    *,
    endpoint: str,
    model: str,
    reasoning: str,
    addresses: tuple[str, ...],
    context: dict[str, Any] | None = None,
) -> tuple[Any, Any, Any]:
    from agent_platform_api.business.domain import ResourceReference
    from agent_platform_api.business.version import snapshot_hash
    from agent_platform_api.provider_boundary import (
        ANALYST_EXECUTION_PROFILE,
        DeepSeekChatOptions,
        OpenAICompatibleOptions,
        ProviderOperatorConfiguration,
    )
    from agent_platform_api.provider_execution.domain import (
        ProviderAdmission,
        ProviderClaim,
    )

    analyst = case.endswith("analyst")
    deepseek = case.startswith("deepseek")
    admission_id, registry_id, policy_id, generation = (
        uuid4(),
        uuid4(),
        uuid4(),
        uuid4(),
    )
    now = datetime.now(UTC)
    valid = now + timedelta(hours=1)

    def ref(resource: UUID, version: str = "1") -> ResourceReference:
        return ResourceReference(resource_id=resource, version=version)

    price = ref(uuid4(), "verify-free")
    evidence = {
        "pool": "platform_ai",
        "task": "business_modeling",
        "provider": ref(uuid4()).model_dump(mode="json"),
        "model": ref(registry_id, "2").model_dump(mode="json"),
        "policy": ref(policy_id).model_dump(mode="json"),
        "destination": ref(uuid4()).model_dump(mode="json"),
        "credential_reference": ref(generation).model_dump(mode="json"),
        "approval": ref(admission_id).model_dump(mode="json"),
        "egress_classification": "Public",
    }
    raw: dict[str, Any] = {
        "evidence": evidence,
        "protocol": "deepseek-chat/1" if deepseek else "openai-compatible/1",
        "endpoint": endpoint,
        "budget_reference": ref(uuid4()).model_dump(mode="json"),
        "currency": "CNY",
        "max_cost_minor_units": 500,
        "max_input_bytes": 131072,
        "max_output_bytes": 262144,
        "timeout_seconds": 600 if analyst else 120,
        "allowed_context": "analyst-context/1",
    }
    if analyst:
        raw["execution_profile"] = ANALYST_EXECUTION_PROFILE
    if deepseek:
        raw["deepseek"] = DeepSeekChatOptions(
            model=model,
            input_minor_units_per_million=0,
            output_minor_units_per_million=0,
            price_reference=price,
            price_valid_until=valid,
        ).model_dump(mode="json")
    else:
        raw["openai_compatible"] = OpenAICompatibleOptions(
            model_type="Chat",
            model=model,
            input_minor_units_per_million=0,
            output_minor_units_per_million=0,
            price_reference=price,
            price_valid_until=valid,
            json_mode=True,
            reasoning=reasoning,  # type: ignore[arg-type]
        ).model_dump(mode="json")
    configuration = ProviderOperatorConfiguration.model_validate(raw)
    business = uuid4() if analyst else None
    context = CONTEXT if context is None else context
    context_hash = snapshot_hash(context)
    admission = ProviderAdmission.model_validate(
        {
            "id": admission_id,
            "owner_id": uuid4(),
            "registry_id": registry_id,
            "registry_revision": 2,
            "credential_generation": generation,
            "policy_id": policy_id,
            "policy_revision": 1,
            "provider_name": provider_name(case, endpoint),
            "model_name": model,
            "business_id": business,
            "business_revision": 1 if analyst else None,
            "approved_context_hash": context_hash if analyst else None,
            "configuration": configuration,
            "allowed_addresses": addresses,
            "total_minor_units": 500,
            "attempt_limit": 1,
            "expires_at": now + timedelta(minutes=30),
            "created_at": now,
            "trace_id": uuid4(),
        }
    )
    source = uuid4()
    claim = ProviderClaim.model_validate(
        {
            "id": source,
            "admission_id": admission_id,
            "owner_id": admission.owner_id,
            "source": "analyst_job" if analyst else "connection_test",
            "source_id": source,
            "business_id": business,
            "context_hash": context_hash,
            "evidence_hash": snapshot_hash(evidence),
            "reserved_minor_units": 1,
            "egress_revisions": ((uuid4(), 1),),
            "created_at": now,
            "trace_id": admission.trace_id,
        }
    )
    return admission, claim, context


def provider_name(case: str, endpoint: str) -> str:
    """The provider name the gateway maps to a LiteLLM model string."""
    host = urlsplit(endpoint).hostname or ""
    if case.startswith("deepseek"):
        return "DeepSeek"
    return (
        "阿里百炼" if host.endswith("dashscope.aliyuncs.com") else "OpenAI-compatible"
    )


def default_transport(case: str, manifest: str) -> Any:
    from agent_platform_api.provider_execution.gateway_transport import GatewayTransport

    return GatewayTransport()


def repair_context(problems: list[dict[str, Any]], code: str) -> dict[str, Any]:
    """The product's own repair turn: the platform's failure feedback (rule text and paths, never model
    text) and the standard request to correct and regenerate."""
    from agent_platform_api.analyst.domain import AnalystTurnFailure
    from agent_platform_api.analyst.provider_service import failure_text

    feedback = failure_text(
        AnalystTurnFailure.model_validate(
            {"code": "analyst_output_" + code, "problems": problems}
        )
    )
    return {
        "conversation": [
            *CONTEXT["conversation"],
            {"role": "assistant", "text": feedback},
            {"role": "user", "text": "按以上问题修正后重新生成"},
        ]
    }


def call_once(
    case: str,
    key: str,
    chosen: Any,
    *,
    endpoint: str,
    model: str,
    reasoning: str,
    addresses: tuple[str, ...],
    context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    from agent_platform_api.provider_boundary import ProviderBoundaryError
    from agent_platform_api.provider_execution.domain import (
        ExecutionError,
        failure_code_of,
    )
    from agent_platform_api.provider_execution.observer import ObservedCall, observing

    admission, claim, payload = build(
        case,
        endpoint=endpoint,
        model=model,
        reasoning=reasoning,
        addresses=addresses,
        context=context,
    )
    recorder = Recorder()
    result: dict[str, Any] = {"case": case, "status": "unknown", "failure_code": "-"}
    started = time.monotonic()
    secret = SecretStr(key)
    try:
        with observing(
            ObservedCall(recorder, claim.id, admission.id, admission.trace_id)
        ):
            if hasattr(chosen, "run_claim"):
                outcome = chosen.run_claim(
                    claim, admission, payload, lambda: secret, lambda: False
                )
            else:
                outcome = chosen.run(admission, payload, lambda: secret, lambda: False)
        output = outcome.output
        kind = output.get("kind") if isinstance(output, dict) else None
        result.update(
            status="passed",
            input_tokens=outcome.input_tokens,
            output_tokens=outcome.output_tokens,
            output_validated=(
                kind in ("questions", "interview") if case.endswith("analyst") else True
            ),
        )
        if case.endswith("analyst") and isinstance(output, dict):
            result["outcome_kind"] = str(kind)
            if kind == "content_rejected":
                result["outcome_code"] = str(output.get("code"))
                result["_problems"] = [
                    p for p in output.get("problems", ()) if isinstance(p, dict)
                ]
                result["problem_paths"] = [
                    str(p.get("path"))
                    for p in output.get("problems", ())
                    if isinstance(p, dict)
                ]
    except (ProviderBoundaryError, ExecutionError) as error:
        result.update(
            status="blocked"
            if getattr(error, "outcome_unknown", False) is False
            else "unknown",
            failure_code=failure_code_of(error),
            output_validated=False,
        )
    except Exception as error:  # noqa: BLE001 - only the class name is reported
        result.update(
            status="error", failure_code="exception_" + type(error).__name__.lower()
        )
    result["elapsed_seconds"] = round(time.monotonic() - started, 1)
    result["http_status"] = (
        recorder.http_status if recorder.http_status is not None else "-"
    )
    result["stages"] = ",".join(recorder.stages)
    receipt = getattr(chosen, "last_observation", None) or {}
    usage = receipt.get("usage") if isinstance(receipt, dict) else None
    reasoning_tokens = (
        usage.get("reasoning_tokens") if isinstance(usage, dict) else None
    )
    result["reasoning_tokens"] = (
        reasoning_tokens if isinstance(reasoning_tokens, int) else "-"
    )
    if recorder.dsh:
        result["dsh"] = recorder.dsh
    return result


def run_case(
    case: str,
    key: str,
    *,
    endpoint: str,
    model: str,
    reasoning: str,
    manifest: str = MANIFEST,
    transport: Any = None,
    addresses: tuple[str, ...] | None = None,
    repair: bool = False,
) -> dict[str, Any]:
    found = addresses or public_addresses(urlsplit(endpoint).hostname or "")
    chosen = transport or default_transport(case, manifest)
    common = {
        "endpoint": endpoint,
        "model": model,
        "reasoning": reasoning,
        "addresses": found,
    }
    first = call_once(case, key, chosen, **common)
    if repair and case.endswith("analyst"):
        # Exactly one more call, only for a schema / invalid_json rejection, like the product.
        if first.get("outcome_code") in ("schema", "invalid_json"):
            context = repair_context(
                first.get("_problems", []), str(first["outcome_code"])
            )
            second = call_once(case, key, chosen, context=context, **common)
            first["repair"] = "attempted"
            first["repair_result"] = second
        else:
            first["repair"] = "not_needed"
    return first


def render(result: dict[str, Any]) -> str:
    lines = _render(result)
    second = result.get("repair_result")
    if isinstance(second, dict):
        lines += ["--- repair call ---", *_render(second)]
    return "\n".join(lines)


def _render(result: dict[str, Any]) -> list[str]:
    order = (
        "case", "status", "failure_code", "http_status", "input_tokens", "output_tokens",
        "reasoning_tokens", "output_validated", "outcome_kind", "outcome_code", "problem_paths",
        "repair", "elapsed_seconds", "stages", "dsh",
    )  # fmt: skip
    return [
        f"{key}: {json.dumps(result[key]) if isinstance(result[key], (dict, list)) else result[key]}"
        for key in order
        if key in result
    ]


def main(
    argv: list[str] | None = None,
    stdin: TextIO | None = None,
    out: Callable[[str], Any] = print,
    transport: Any = None,
    addresses: tuple[str, ...] | None = None,
) -> int:
    parser = argparse.ArgumentParser(prog="verify_model_reasoning")
    parser.add_argument("--case", required=True, choices=CASES)
    parser.add_argument("--endpoint")
    parser.add_argument("--model")
    parser.add_argument("--reasoning", choices=REASONING_MODES)
    parser.add_argument("--manifest", default=MANIFEST)
    parser.add_argument(
        "--repair", action="store_true", help="analyst cases: one corrective call"
    )
    arguments = parser.parse_args(argv)
    case = arguments.case
    if case.startswith("deepseek"):
        endpoint, model, reasoning = (
            DEEPSEEK_ENDPOINT,
            arguments.model or "deepseek-flash",
            "none",
        )
    else:
        if not (arguments.endpoint and arguments.model and arguments.reasoning):
            out("openai-analyst needs --endpoint, --model and --reasoning")
            return 2
        endpoint, model, reasoning = (
            arguments.endpoint,
            arguments.model,
            arguments.reasoning,
        )
    key = (stdin or sys.stdin).read().strip()
    if not key or len(key) > 8192 or any(not 33 <= ord(c) <= 126 for c in key):
        out("the API key must be given on stdin (printable, no spaces)")
        return 2
    result = run_case(
        case,
        key,
        endpoint=endpoint,
        model=model,
        reasoning=reasoning,
        manifest=arguments.manifest,
        transport=transport,
        addresses=addresses,
        repair=arguments.repair,
    )
    out(render(result))
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
