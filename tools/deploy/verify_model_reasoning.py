"""Server check of the model gateway, run inside the platform container.

    python -m tools.deploy.verify_model_reasoning --case probe --provider deepseek --model deepseek-flash
    python -m tools.deploy.verify_model_reasoning --case probe --provider bailian --type embedding \\
        --model text-embedding-v4
    python -m tools.deploy.verify_model_reasoning --case probe --provider bailian --type rerank \\
        --model qwen3.7-text-rerank
    python -m tools.deploy.verify_model_reasoning --case analyst --provider bailian --model qwen3.8-max [--repair]
    python -m tools.deploy.verify_model_reasoning --case analyst --provider bailian --model qwen3.8-max --schema full
    python -m tools.deploy.verify_model_reasoning --case analyst --provider openai \\
        --endpoint https://api.example.com/v1 --model m --reasoning qwen
    python -m tools.deploy.verify_model_reasoning --case agent-step --provider deepseek --model deepseek-flash

The API key is read from stdin only (never argv, environment or logs):
`printf %s "$KEY" | python -m ...`. Nothing is written to the database and no ledger row is created;
the real gateway runs once (twice for `--repair`). Output is limited to finite facts: status, failure
code, the sanitized vendor message, token counts, reasoning tokens, outcome kind / code / problem paths
(paths only), whether the answer validated, elapsed seconds. Never any content, reasoning text or key.
"""

from __future__ import annotations

import argparse
import base64
import json
import socket
import sys
import time
from collections.abc import Callable
from ipaddress import ip_address
from typing import Any, TextIO
from urllib.parse import urlsplit

from pydantic import SecretStr

CASES = ("probe", "analyst", "agent-step")
PROVIDERS = {
    "deepseek": ("DeepSeek", "https://api.deepseek.com/chat/completions"),
    "bailian": ("阿里百炼", "https://dashscope.aliyuncs.com/compatible-mode/v1"),
    "openai": ("OpenAI-compatible", ""),
}
TYPES = {
    "chat": "Chat",
    "vision": "Vision",
    "embedding": "Embedding",
    "rerank": "Reranker",
}
CONTEXT: dict[str, Any] = {
    "conversation": [
        {"role": "user", "text": "I want a simple leave approval process."}
    ]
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


def resolve_addresses(endpoint: str) -> tuple[str, ...]:
    parts = urlsplit(endpoint)
    port = parts.port or (443 if parts.scheme == "https" else 80)
    rows = socket.getaddrinfo(parts.hostname or "", port, type=socket.SOCK_STREAM)
    return tuple(sorted({str(ip_address(row[4][0])) for row in rows}))[:16]


def repair_context(problems: list[dict[str, Any]], code: str) -> dict[str, Any]:
    """The product's own repair turn: the platform's failure feedback (rule text and paths, never
    model text) and the standard request to correct and regenerate."""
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


def failure(error: BaseException) -> dict[str, Any]:
    code = getattr(error, "code", None)
    result: dict[str, Any] = {
        "status": "unknown" if getattr(error, "outcome_unknown", True) else "blocked",
        "failure_code": code
        if isinstance(code, str)
        else "exception_" + type(error).__name__.lower(),
    }
    detail = getattr(error, "detail", "")
    if detail:
        result["failure_detail"] = detail
    return result


def usage_fields(usage: Any) -> dict[str, Any]:
    return {
        "input_tokens": usage.input_tokens,
        "output_tokens": usage.output_tokens,
        "reasoning_tokens": usage.reasoning_tokens
        if usage.reasoning_tokens is not None
        else "-",
    }


def probe(gateway: Any, target: Any, key: SecretStr) -> dict[str, Any]:
    if target.model_type == "Embedding":
        vectors, usage = gateway.embed(target, key, ["ping"])
        ok = bool(vectors and vectors[0])
        return {
            "status": "passed" if ok else "unknown",
            "dimensions": len(vectors[0]) if ok else 0,
        }
    if target.model_type == "Reranker":
        ranked, usage = gateway.rerank(target, key, "ping", ["ping", "pong"])
        return {"status": "passed" if ranked else "unknown", **usage_fields(usage)}
    result = gateway.chat(
        target, key, [{"role": "user", "content": "ping"}], max_tokens=1
    )
    return {"status": "passed", **usage_fields(result.usage)}


def analyst_once(
    gateway: Any, target: Any, key: SecretStr, context: dict[str, Any], schema: str = "compact"
) -> dict[str, Any]:
    from agent_platform_api.analyst.domain import parse_provider_analyst_output
    from agent_platform_api.provider_execution.gateway_transport import (
        analyst_messages,
        strip_fence,
    )

    result = gateway.chat(
        target,
        key,
        analyst_messages(context, compact=schema == "compact"),
        max_reasoning=True,
        stream=True,
    )
    fields: dict[str, Any] = {"status": "passed", **usage_fields(result.usage)}
    if result.finish_reason == "length":
        fields.update(
            outcome_kind="content_rejected",
            outcome_code="truncated",
            output_validated=False,
        )
        return fields
    outcome = parse_provider_analyst_output(strip_fence(result.content)).model_dump(
        mode="json"
    )
    kind = str(outcome.get("kind"))
    fields.update(
        outcome_kind=kind, output_validated=kind in ("questions", "interview")
    )
    if kind == "content_rejected":
        fields["outcome_code"] = str(outcome.get("code"))
        problems = [p for p in outcome.get("problems", ()) if isinstance(p, dict)]
        fields["problem_paths"] = [str(p.get("path")) for p in problems]
        fields["_problems"] = problems
    return fields


def agent_step(gateway: Any, target: Any, key: SecretStr) -> dict[str, Any]:
    from agent_platform_api.provider_execution.dsh_session import parse_sse, step_sse

    messages = [
        {"role": "system", "content": "You are a connectivity check."},
        {"role": "user", "content": "Reply with the single word ok."},
    ]
    result = gateway.chat(
        target, key, messages, stream=True, thinking_off=True, max_tokens=64
    )
    body = step_sse("chatcmpl-verify", target.model_id, result)
    input_tokens, output_tokens, _text, _calls = parse_sse(body)
    valid = (
        input_tokens == result.usage.input_tokens
        and output_tokens == result.usage.output_tokens
    )
    return {
        "status": "passed",
        **usage_fields(result.usage),
        "output_validated": valid,
        "sse_bytes": len(base64.b64decode(base64.b64encode(body))),
    }


def run_case(
    case: str,
    key: str,
    *,
    provider: str,
    model: str,
    model_type: str,
    endpoint: str,
    reasoning: str | None = None,
    repair: bool = False,
    schema: str = "compact",
    gateway: Any = None,
    addresses: tuple[str, ...] | None = None,
) -> dict[str, Any]:
    from agent_platform_api.provider_execution.gateway import (
        GatewayTarget,
        ModelGateway,
    )

    chosen = gateway or ModelGateway()
    secret = SecretStr(key)
    result: dict[str, Any] = {
        "case": case,
        "provider": provider,
        "model": model,
        "type": model_type,
        "failure_code": "-",
        "schema": schema if case == "analyst" else "-",
    }
    started = time.monotonic()
    try:
        scheme = urlsplit(endpoint).scheme
        found = addresses if addresses is not None else resolve_addresses(endpoint)
        target = GatewayTarget(
            provider=PROVIDERS[provider][0],
            model_id=model,
            api_base=endpoint,
            model_type=model_type,  # type: ignore[arg-type]
            location="local" if scheme == "http" else "cloud",
            reasoning=reasoning,  # type: ignore[arg-type]
            timeout_seconds=600 if case == "analyst" else 120,
            approved_addresses=found if scheme == "http" else (),
        )
        if case == "probe":
            result.update(probe(chosen, target, secret))
        elif case == "agent-step":
            result.update(agent_step(chosen, target, secret))
        else:
            first = analyst_once(chosen, target, secret, CONTEXT, schema)
            result.update(first)
            if repair:
                # Exactly one more call, only for a schema / invalid_json rejection, like the product.
                if first.get("outcome_code") in ("schema", "invalid_json"):
                    context = repair_context(
                        first.get("_problems", []), str(first["outcome_code"])
                    )
                    result["repair"] = "attempted"
                    result["repair_result"] = analyst_once(
                        chosen, target, secret, context, schema
                    )
                else:
                    result["repair"] = "not_needed"
    except Exception as error:  # noqa: BLE001 - finite facts only
        result.update(failure(error))
    result["elapsed_seconds"] = round(time.monotonic() - started, 1)
    return result


ORDER = (
    "case", "provider", "model", "type", "status", "failure_code", "failure_detail",
    "input_tokens", "output_tokens", "reasoning_tokens", "dimensions", "output_validated",
    "outcome_kind", "outcome_code", "problem_paths", "repair", "schema", "elapsed_seconds",
)  # fmt: skip


def _render(result: dict[str, Any]) -> list[str]:
    return [
        f"{key}: {json.dumps(result[key], ensure_ascii=False) if isinstance(result[key], (dict, list)) else result[key]}"
        for key in ORDER
        if key in result
    ]


def render(result: dict[str, Any]) -> str:
    lines = _render(result)
    second = result.get("repair_result")
    if isinstance(second, dict):
        lines += ["--- repair call ---", *_render(second)]
    return "\n".join(lines)


def main(
    argv: list[str] | None = None,
    stdin: TextIO | None = None,
    out: Callable[[str], Any] = print,
    gateway: Any = None,
    addresses: tuple[str, ...] | None = None,
) -> int:
    parser = argparse.ArgumentParser(prog="verify_model_reasoning")
    parser.add_argument("--case", required=True, choices=CASES)
    parser.add_argument("--provider", required=True, choices=tuple(PROVIDERS))
    parser.add_argument("--model", required=True)
    parser.add_argument(
        "--type", dest="model_type", default="chat", choices=tuple(TYPES)
    )
    parser.add_argument(
        "--schema",
        choices=("full", "compact"),
        default="compact",
        help="analyst: the schema text in the prompt (compact is what the platform sends)",
    )
    parser.add_argument("--endpoint")
    parser.add_argument("--reasoning", choices=REASONING_MODES)
    parser.add_argument(
        "--repair", action="store_true", help="analyst: one corrective call"
    )
    arguments = parser.parse_args(argv)
    endpoint = arguments.endpoint or PROVIDERS[arguments.provider][1]
    if not endpoint:
        out("--endpoint is required for --provider openai")
        return 2
    if arguments.case != "probe" and arguments.model_type not in ("chat", "vision"):
        out("analyst and agent-step need a chat model")
        return 2
    key = (stdin or sys.stdin).read().strip()
    if not key or len(key) > 8192 or any(not 33 <= ord(c) <= 126 for c in key):
        out("the API key must be given on stdin (printable, no spaces)")
        return 2
    result = run_case(
        arguments.case,
        key,
        provider=arguments.provider,
        model=arguments.model,
        model_type=TYPES[arguments.model_type],
        endpoint=endpoint,
        reasoning=arguments.reasoning,
        repair=arguments.repair,
        schema=arguments.schema,
        gateway=gateway,
        addresses=addresses,
    )
    out(render(result))
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
