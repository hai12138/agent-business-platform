# ruff: noqa: E501
"""TEST evidence of agents that assemble 问数 models.

The tester runs the expected selections of the positive examples (up to five per model) of every
assembled model's CURRENT published version through the published query path, as the tester: who
may use, tenant and row rules apply. No model is called. The passing evidence is bound to the agent
version and the entry configuration and is what 启用测试环境 checks for such agents."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from agent_platform_api.agent.entry import AgentEntryService
from agent_platform_api.agent.errors import AgentError
from agent_platform_api.authorization.domain import Subject
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.events.context import event_context

from .engine import QaError
from .service import DataQaApplication, QueryInput

MAX_CASES_PER_MODEL = 5


class AgentTestEvidence:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def add(self, payload: dict[str, Any]) -> None:
        with psycopg.connect(self._dsn) as c:
            c.execute(
                "INSERT INTO platform_dataqa.agent_test_evidence (id, configuration_id,"
                " configuration_revision, configuration_digest, agent_id, agent_version_id,"
                " agent_hash, actor_id, trace_id, state, created_at, integrity_hash, payload)"
                " VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (payload["id"], payload["configuration_id"], payload["configuration_revision"],
                 payload["configuration_digest"], payload["agent_id"], payload["agent_version_id"],
                 payload["agent_hash"], payload["actor_id"], payload["trace_id"], payload["state"],
                 payload["created_at"], payload["integrity_hash"], Jsonb(payload)),
            )  # fmt: skip

    @staticmethod
    def _checked(payload: dict[str, Any]) -> dict[str, Any]:
        body = {k: v for k, v in payload.items() if k != "integrity_hash"}
        if snapshot_hash(body) != payload["integrity_hash"]:
            raise AgentError("agent_dataqa_evidence_integrity_conflict")
        return {
            **payload,
            "id": UUID(payload["id"]),
            "configuration_id": UUID(payload["configuration_id"]),
            "agent_id": UUID(payload["agent_id"]),
            "agent_version_id": UUID(payload["agent_version_id"]),
        }

    def get(self, evidence_id: UUID) -> dict[str, Any]:
        with psycopg.connect(self._dsn, row_factory=dict_row) as c:
            row = c.execute(
                "SELECT payload FROM platform_dataqa.agent_test_evidence WHERE id = %s",
                (evidence_id,),
            ).fetchone()
        if row is None:
            raise AgentError("agent_dataqa_evidence_not_found")
        return self._checked(row["payload"])

    def latest(self, configuration_id: UUID, actor_id: UUID, limit: int) -> list[dict[str, Any]]:
        with psycopg.connect(self._dsn, row_factory=dict_row) as c:
            rows = c.execute(
                "SELECT payload FROM platform_dataqa.agent_test_evidence WHERE configuration_id = %s"
                " AND actor_id = %s ORDER BY created_at DESC, id LIMIT %s",
                (configuration_id, actor_id, limit),
            ).fetchall()
        return [self._checked(r["payload"]) for r in rows]


class AgentDataQaTesting:
    def __init__(
        self,
        entry: AgentEntryService,
        application: Callable[[], DataQaApplication],
        evidence: AgentTestEvidence,
        names: Callable[[UUID], str],
    ) -> None:
        self._entry, self._application, self._evidence, self._names = (
            entry,
            application,
            evidence,
            names,
        )

    def run(
        self,
        configuration_id: UUID,
        expected_revision: int,
        channel: str,
        *,
        subject: Subject,
        trace_id: UUID,
    ) -> dict[str, Any]:
        with event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace_id):
            admitted = self._entry.require_test_entry(
                configuration_id, channel, subject=subject, trace_id=trace_id
            )
            configuration, version = admitted.configuration, admitted.version
            if configuration.revision != expected_revision:
                raise AgentError("agent_runtime_revision_conflict")
            models = tuple(version.configuration.data_qa_models)
            if not models:
                raise AgentError("agent_dataqa_test_not_applicable")
            cases: list[dict[str, Any]] = []
            for model_id in models:
                cases.extend(self._cases(model_id, subject))
        payload: dict[str, Any] = {
            "id": str(uuid4()),
            "configuration_id": str(configuration.id),
            "configuration_revision": configuration.revision,
            "configuration_digest": configuration.digest,
            "agent_id": str(version.agent_id),
            "agent_version_id": str(version.id),
            "agent_hash": version.integrity_hash,
            "channel": channel,
            "state": "passed"
            if cases and all(c["outcome"] == "passed" for c in cases)
            else "failed",
            "cases": cases,
            "actor_id": str(subject.id),
            "trace_id": str(trace_id),
            "created_at": datetime.now(UTC).isoformat(),
        }
        payload["integrity_hash"] = snapshot_hash(payload)
        self._evidence.add(payload)
        return self._evidence.get(UUID(payload["id"]))

    def _cases(self, model_id: UUID, subject: Subject) -> list[dict[str, Any]]:
        app = self._application()
        name = self._names(model_id)
        base = {"model_id": str(model_id), "model_name": name}
        publication = app.publications.active(model_id)
        if publication is None:
            return [
                {
                    **base,
                    "published_version_id": None,
                    "question": "",
                    "outcome": "failed",
                    "rows": 0,
                    "detail": "问数模型当前没有发布的版本",
                }
            ]
        version_id = publication["version_id"]
        model = app.modeling.service.version(model_id, version_id).blueprint.data_qa
        base["published_version_id"] = str(version_id)
        examples = [
            e
            for e in (model.examples if model else ())
            if not e.negative and e.expected is not None
        ]
        if not examples:
            return [
                {
                    **base,
                    "question": "",
                    "outcome": "failed",
                    "rows": 0,
                    "detail": "已发布版本没有带期望选择的示例，无法测试",
                }
            ]
        results: list[dict[str, Any]] = []
        for example in examples[:MAX_CASES_PER_MODEL]:
            case = {**base, "question": example.question, "rows": 0, "detail": ""}
            assert example.expected is not None
            try:
                body = QueryInput.model_validate(example.expected.model_dump(mode="json"))
                result = app.query(model_id, body, preview=False, subject=subject)
            except AccessDeniedError:
                results.append(
                    {**case, "outcome": "failed", "detail": "测试人没有使用这个问数模型的权限"}
                )
                continue
            except QaError as error:
                results.append({**case, "outcome": "failed", "detail": error.message})
                continue
            except ValueError:
                results.append({**case, "outcome": "failed", "detail": "示例的期望选择无法执行"})
                continue
            rows = int(result["row_count"])
            if rows > 0:
                results.append({**case, "outcome": "passed", "rows": rows})
            elif result.get("row_rules_applied"):
                results.append(
                    {
                        **case,
                        "outcome": "passed",
                        "rows": 0,
                        "detail": "行级规则排除了测试人的全部行（按规则预期）",
                    }
                )
            else:
                results.append(
                    {**case, "outcome": "failed", "rows": 0, "detail": "查询没有返回数据"}
                )
        return results

    def latest(
        self, configuration_id: UUID, limit: int, *, subject: Subject
    ) -> list[dict[str, Any]]:
        return self._evidence.latest(configuration_id, subject.id, limit)
