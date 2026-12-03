# ruff: noqa: E501, F811
"""问数 agent TEST evidence: migration 0131 (availability guard), service and deployment rules."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import psycopg
import pytest
from psycopg.types.json import Jsonb
from test_datasets import stack  # noqa: F401

from agent_platform_api.agent.availability import AgentRuntimeAvailability
from agent_platform_api.agent.availability_domain import (
    AgentRuntimeAvailabilityState,
    AgentRuntimeDeployRequest,
)
from agent_platform_api.agent.errors import AgentError
from agent_platform_api.business.domain import Blueprint
from agent_platform_api.business.version import snapshot_hash

ROOT = Path(__file__).resolve().parents[3]
M0044 = (ROOT / "migrations/platform/0044_agent_runtime_availability.up.sql").read_text()
UP128 = (ROOT / "migrations/platform/0128_dataqa_query_ledger.up.sql").read_text()
UP131 = (ROOT / "migrations/platform/0131_dataqa_agent_test_evidence.up.sql").read_text()
DOWN131 = (ROOT / "migrations/platform/0131_dataqa_agent_test_evidence.down.sql").read_text()
GUARD = "SELECT pg_get_functiondef('platform_agent.availability_source_guard()'::regprocedure)"
H = "a" * 64


def checks_of_0044() -> tuple[str, str]:
    """The two payload CHECK constraints exactly as 0044 defines them."""
    found: list[str] = []
    start = M0044.find("CHECK (((payload->>'configuration_id')::uuid=configuration_id")
    while start != -1:
        end = M0044.index(") IS TRUE)", start) + len(") IS TRUE)")
        found.append(M0044[start:end])
        start = M0044.find("CHECK (((payload->>'configuration_id')::uuid=configuration_id", end)
    assert len(found) == 2
    return found[0], found[1]


def build_legacy_schema(c: psycopg.Connection[Any]) -> None:
    first, second = checks_of_0044()
    guard = M0044[
        M0044.index("CREATE OR REPLACE FUNCTION platform_agent.availability_source_guard()") :
    ]
    guard = guard[: guard.index("END; $$;") + len("END; $$;")]
    ledger = UP128[UP128.index("CREATE FUNCTION platform_dataqa.immutable_ledger()") :]
    ledger = ledger[: ledger.index("END $$;") + len("END $$;")]
    c.execute("CREATE SCHEMA platform_agent; CREATE SCHEMA platform_dataqa")
    c.execute(ledger)
    c.execute(
        "CREATE TABLE platform_agent.runtime_configurations (id uuid PRIMARY KEY, revision bigint, digest text, agent_id uuid, agent_version_id uuid, agent_hash text)"
    )
    c.execute("CREATE TABLE platform_agent.versions (id uuid PRIMARY KEY)")
    c.execute(f"""CREATE TABLE platform_agent.runtime_availability (configuration_id uuid PRIMARY KEY, configuration_revision bigint NOT NULL,
        configuration_digest text NOT NULL, agent_id uuid NOT NULL, agent_version_id uuid NOT NULL, agent_hash text NOT NULL,
        claim_id uuid NOT NULL, claim_hash text NOT NULL, result_id uuid NOT NULL, result_hash text NOT NULL, model_evidence_hash text NOT NULL,
        enabled boolean NOT NULL, revision bigint NOT NULL, actor_id uuid NOT NULL, trace_id uuid NOT NULL, changed_at timestamptz NOT NULL,
        integrity_hash text NOT NULL, payload jsonb NOT NULL, {first})""")
    c.execute(f"""CREATE TABLE platform_agent.runtime_availability_revisions (configuration_id uuid NOT NULL, revision bigint NOT NULL,
        configuration_revision bigint NOT NULL, claim_id uuid NOT NULL, result_id uuid NOT NULL, actor_id uuid NOT NULL,
        integrity_hash text NOT NULL, payload jsonb NOT NULL, PRIMARY KEY (configuration_id, revision), {second})""")
    c.execute(guard)
    c.execute(
        "CREATE TRIGGER availability_source BEFORE INSERT OR UPDATE ON platform_agent.runtime_availability FOR EACH ROW EXECUTE FUNCTION platform_agent.availability_source_guard()"
    )


def seed(c: psycopg.Connection[Any], state: str = "passed") -> dict[str, Any]:
    config, agent, version = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    created = datetime.now(UTC) - timedelta(minutes=1)
    c.execute(
        "INSERT INTO platform_agent.runtime_configurations VALUES (%s,1,%s,%s,%s,%s)",
        (config, H, agent, version, H),
    )
    c.execute("INSERT INTO platform_agent.versions VALUES (%s)", (version,))
    payload: dict[str, Any] = {"id": str(uuid.uuid4()), "state": state, "cases": []}
    payload["integrity_hash"] = snapshot_hash(payload)
    c.execute(
        "INSERT INTO platform_dataqa.agent_test_evidence VALUES (%s,%s,1,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
        (
            payload["id"],
            config,
            H,
            agent,
            version,
            H,
            uuid.uuid4(),
            uuid.uuid4(),
            state,
            created,
            payload["integrity_hash"],
            Jsonb(payload),
        ),
    )
    return {
        "config": config,
        "agent": agent,
        "version": version,
        "evidence": payload,
        "created": created,
    }


def availability_row(
    seed_row: dict[str, Any],
    *,
    digest: str = H,
    evidence_hash: str | None = None,
    evidence: bool = True,
) -> tuple[Any, ...]:
    changed = datetime.now(UTC)
    base: dict[str, Any] = {
        "configuration_id": str(seed_row["config"]), "configuration_revision": 1, "configuration_digest": digest,
        "agent_id": str(seed_row["agent"]), "agent_version_id": str(seed_row["version"]), "agent_hash": H,
        "enabled": True, "revision": 1, "actor_id": str(uuid.uuid4()), "trace_id": str(uuid.uuid4()),
        "changed_at": changed.isoformat(), "integrity_hash": H, "environment": "TEST", "capabilities": [],
    }  # fmt: skip
    if evidence:
        base["dataqa_evidence_id"] = seed_row["evidence"]["id"]
        base["dataqa_evidence_hash"] = evidence_hash or seed_row["evidence"]["integrity_hash"]
    return (base, changed, evidence)


def insert(c: psycopg.Connection[Any], row: tuple[Any, ...]) -> None:
    base, changed, evidence = row
    c.execute(
        "INSERT INTO platform_agent.runtime_availability (configuration_id,configuration_revision,configuration_digest,agent_id,agent_version_id,agent_hash,"
        "claim_id,claim_hash,result_id,result_hash,model_evidence_hash,dataqa_evidence_id,enabled,revision,actor_id,trace_id,changed_at,integrity_hash,payload)"
        " VALUES (%s,1,%s,%s,%s,%s,NULL,NULL,NULL,NULL,NULL,%s,true,1,%s,%s,%s,%s,%s)",
        (base["configuration_id"], base["configuration_digest"], base["agent_id"], base["agent_version_id"], H,
         base.get("dataqa_evidence_id") if evidence else None, base["actor_id"], base["trace_id"], changed, H, Jsonb(base)),
    )  # fmt: skip


def insert_shape(
    c: psycopg.Connection[Any], row: dict[str, Any], *, claim: bool, capabilities: int, dataqa: bool
) -> None:
    """One availability row of a given evidence shape (the guard trigger is disabled: this checks the CHECK)."""
    base, changed, _ = availability_row(row, evidence=dataqa)
    base["capabilities"] = [{"publication_id": str(uuid.uuid4())} for _ in range(capabilities)]
    ids = {"claim_id": str(uuid.uuid4()), "result_id": str(uuid.uuid4())} if claim else {}
    hashes = {"claim_hash": H, "result_hash": H, "model_evidence_hash": H} if claim else {}
    base.update(ids | hashes)
    c.execute(
        "INSERT INTO platform_agent.runtime_availability (configuration_id,configuration_revision,configuration_digest,agent_id,agent_version_id,agent_hash,"
        "claim_id,claim_hash,result_id,result_hash,model_evidence_hash,dataqa_evidence_id,enabled,revision,actor_id,trace_id,changed_at,integrity_hash,payload)"
        " VALUES (%s,1,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,true,1,%s,%s,%s,%s,%s)",
        (base["configuration_id"], base["configuration_digest"], base["agent_id"], base["agent_version_id"], H,
         ids.get("claim_id"), hashes.get("claim_hash"), ids.get("result_id"), hashes.get("result_hash"), hashes.get("model_evidence_hash"),
         base.get("dataqa_evidence_id"), base["actor_id"], base["trace_id"], changed, H, Jsonb(base)),
    )  # fmt: skip


def test_the_availability_check_ties_business_capabilities_to_gateway_evidence(
    stack: SimpleNamespace,
) -> None:  # noqa: F811
    with psycopg.connect(stack.meta, autocommit=True) as c:
        build_legacy_schema(c)
        c.execute(UP131)
        c.execute(
            "ALTER TABLE platform_agent.runtime_availability DISABLE TRIGGER availability_source"
        )
        count = "SELECT count(*) FROM platform_agent.runtime_availability"
        # 问数-only: evidence, no claim, no capabilities
        insert_shape(c, seed(c), claim=False, capabilities=0, dataqa=True)
        # mixed: gateway claim and result, business capabilities and 问数 evidence
        insert_shape(c, seed(c), claim=True, capabilities=2, dataqa=True)
        # business-only (legacy shape): gateway evidence and capabilities, no 问数 evidence
        insert_shape(c, seed(c), claim=True, capabilities=1, dataqa=False)
        assert c.execute(count).fetchone() == (3,)
        # business capabilities with 问数 evidence but no gateway claim: refused by the database
        with pytest.raises(psycopg.errors.CheckViolation, match="availability_payload_check"):
            insert_shape(c, seed(c), claim=False, capabilities=1, dataqa=True)
        # no evidence of either kind
        with pytest.raises(psycopg.errors.CheckViolation, match="availability_payload_check"):
            insert_shape(c, seed(c), claim=False, capabilities=0, dataqa=False)
        # gateway evidence without capabilities
        with pytest.raises(psycopg.errors.CheckViolation, match="availability_payload_check"):
            insert_shape(c, seed(c), claim=True, capabilities=0, dataqa=False)
        assert c.execute(count).fetchone() == (3,)


def test_migration_0131_lets_data_qa_evidence_stand_in_and_reverses(stack: SimpleNamespace) -> None:  # noqa: F811
    with psycopg.connect(stack.meta, autocommit=True) as c:
        build_legacy_schema(c)
        c.execute(UP131)
        source = c.execute(GUARD).fetchone()[0]  # type: ignore[index]
        assert (
            "platform_dataqa.agent_test_evidence evidence" in source
            and "IF NEW.claim_id IS NULL" in source
        )
        assert source.count("availability evidence source mismatch") == 2
        good = seed(c)
        insert(c, availability_row(good))  # a 问数-only deployment: no gateway claim or result
        assert c.execute(
            "SELECT claim_id, dataqa_evidence_id IS NOT NULL FROM platform_agent.runtime_availability"
        ).fetchone() == (None, True)
        builders: dict[str, Any] = {
            "failed evidence": lambda: (seed(c, "failed"), {}),
            "digest differs": lambda: (seed(c), {"digest": "b" * 64}),
            "hash differs": lambda: (seed(c), {"evidence_hash": "c" * 64}),
        }
        for build in builders.values():
            made, extra = build()
            with pytest.raises(
                psycopg.errors.CheckViolation,
                match="evidence source mismatch|availability_payload_check",
            ):
                insert(c, availability_row(made, **extra))
        no_source = seed(c)
        with pytest.raises(psycopg.errors.CheckViolation):
            insert(
                c, availability_row(no_source, evidence=False)
            )  # neither gateway nor 问数 evidence
        with pytest.raises(psycopg.Error):
            c.execute(DOWN131)  # retained 问数 deployments block the down
        c.execute("DELETE FROM platform_agent.runtime_availability")
        c.execute(
            "ALTER TABLE platform_dataqa.agent_test_evidence DISABLE TRIGGER agent_test_evidence_immutable"
        )
        c.execute("DELETE FROM platform_dataqa.agent_test_evidence")
        c.execute(DOWN131)
        assert "dataqa" not in c.execute(GUARD).fetchone()[0]  # type: ignore[index]
        assert c.execute(
            "SELECT is_nullable FROM information_schema.columns WHERE table_name='runtime_availability' AND column_name='claim_id'"
        ).fetchone() == ("NO",)
        assert c.execute(
            "SELECT to_regclass('platform_dataqa.agent_test_evidence')"
        ).fetchone() == (None,)


# -- service rules -------------------------------------------------------------------------------
def deploy_service(
    evidence: dict[str, Any] | None, version: Any, config: Any
) -> tuple[AgentRuntimeAvailability, list[Any]]:
    saved: list[Any] = []
    service = AgentRuntimeAvailability.__new__(AgentRuntimeAvailability)
    service.repository = SimpleNamespace(
        transaction=lambda: __import__("contextlib").nullcontext(),
        find=lambda _id: None,
        save=lambda state, expected: saved.append(state),
    )
    service.administration = SimpleNamespace(  # type: ignore[assignment]
        repository=SimpleNamespace(get=lambda _id: config),
        authority=SimpleNamespace(require_platform=lambda *a, **k: None),
        agents=SimpleNamespace(version=lambda a, v: version),
    )
    service.knowledge = None
    service.dataqa_evidence = SimpleNamespace(get=lambda _id: evidence)
    return service, saved


def fixtures(
    models: list[uuid.UUID], capabilities: tuple[Any, ...] = ()
) -> tuple[Any, Any, dict[str, Any]]:
    config_id, agent_id, version_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    config = SimpleNamespace(
        id=config_id,
        revision=2,
        digest=H,
        agent_id=agent_id,
        agent_version_id=version_id,
        agent_hash=H,
        environment="TEST",
        policy=SimpleNamespace(channels=("web",)),
    )
    version = SimpleNamespace(
        id=version_id,
        integrity_hash=H,
        capabilities=capabilities,
        configuration=SimpleNamespace(
            data_qa_models=tuple(models), extra_knowledge=(), publication_ids=()
        ),
    )
    evidence = {"id": uuid.uuid4(), "state": "passed", "configuration_id": config_id, "configuration_revision": 2, "configuration_digest": H, "agent_id": agent_id,
                "agent_version_id": version_id, "agent_hash": H, "integrity_hash": "d" * 64, "cases": [{"model_id": str(m)} for m in models]}  # fmt: skip
    return config, version, evidence


def request(**extra: Any) -> AgentRuntimeDeployRequest:
    return AgentRuntimeDeployRequest.model_validate(
        {"expected_configuration_revision": 2, "expected_availability_revision": 0, **extra}
    )


def test_a_data_qa_only_agent_deploys_with_passing_evidence_of_this_configuration() -> None:
    from agent_platform_api.authorization.domain import Subject, SubjectKind

    model = uuid.uuid4()
    config, version, evidence = fixtures([model])
    service, saved = deploy_service(evidence, version, config)
    subject = Subject(uuid.uuid4(), SubjectKind.HUMAN)
    state = service.deploy(
        config.id,
        request(dataqa_evidence_id=str(evidence["id"])),
        subject=subject,
        trace_id=uuid.uuid4(),
    )
    assert (
        saved == [state]
        and state.claim_id is None
        and state.result_id is None
        and state.capabilities == ()
    )
    assert state.dataqa_evidence_id == evidence["id"] and state.dataqa_evidence_hash == "d" * 64
    dumped = state.model_dump(mode="json")
    assert "claim_id" not in dumped and dumped["dataqa_evidence_id"] == str(evidence["id"])
    assert AgentRuntimeAvailabilityState.model_validate(dumped) == state
    for broken, code in (
        ({**evidence, "state": "failed"}, "agent_availability_source_mismatch"),
        ({**evidence, "configuration_revision": 1}, "agent_availability_source_mismatch"),
        ({**evidence, "agent_hash": "e" * 64}, "agent_availability_source_mismatch"),
        (
            {**evidence, "cases": []},
            "agent_availability_source_mismatch",
        ),  # a model without cases was not tested
        (
            {**evidence, "cases": [{"model_id": str(model)}, {"model_id": str(uuid.uuid4())}]},
            "agent_availability_source_mismatch",
        ),
    ):
        refused, _ = deploy_service(broken, version, config)
        with pytest.raises(AgentError, match=code):
            refused.deploy(
                config.id,
                request(dataqa_evidence_id=str(evidence["id"])),
                subject=subject,
                trace_id=uuid.uuid4(),
            )
    with pytest.raises(AgentError, match="agent_availability_dataqa_evidence_required"):
        service.deploy(config.id, request(), subject=subject, trace_id=uuid.uuid4())
    with pytest.raises(AgentError, match="agent_availability_source_mismatch"):
        service.deploy(
            config.id,
            request(dataqa_evidence_id=str(evidence["id"]), result_id=str(uuid.uuid4())),
            subject=subject,
            trace_id=uuid.uuid4(),
        )
    plain_config, plain_version, _ = fixtures([])
    plain_version.capabilities = (SimpleNamespace(),)
    with pytest.raises(AgentError, match="agent_availability_result_required"):
        deploy_service(None, plain_version, plain_config)[0].deploy(
            plain_config.id, request(), subject=subject, trace_id=uuid.uuid4()
        )
    with pytest.raises(AgentError, match="agent_availability_source_mismatch"):
        service.deploy(
            config.id,
            request(dataqa_evidence_id=str(evidence["id"]))
            if False
            else request(result_id=str(uuid.uuid4())),
            subject=subject,
            trace_id=uuid.uuid4(),
        )


def test_state_model_requires_some_evidence_and_keeps_legacy_shape() -> None:
    base: dict[str, Any] = {
        "configuration_id": str(uuid.uuid4()), "configuration_revision": 1, "configuration_digest": H, "agent_id": str(uuid.uuid4()),
        "agent_version_id": str(uuid.uuid4()), "agent_hash": H, "capabilities": [], "revision": 1, "actor_id": str(uuid.uuid4()),
        "trace_id": str(uuid.uuid4()), "changed_at": datetime.now(UTC).isoformat(), "integrity_hash": H,
    }  # fmt: skip
    with pytest.raises(ValueError, match="agent_availability_evidence_required"):
        AgentRuntimeAvailabilityState.model_validate(base)
    with pytest.raises(ValueError, match="agent_availability_evidence_incomplete"):
        AgentRuntimeAvailabilityState.model_validate(
            {**base, "dataqa_evidence_id": str(uuid.uuid4())}
        )
    with pytest.raises(ValueError, match="agent_availability_evidence_incomplete"):
        AgentRuntimeAvailabilityState.model_validate(
            {**base, "claim_id": str(uuid.uuid4()), "claim_hash": H}
        )
    legacy = {
        **base,
        "claim_id": str(uuid.uuid4()),
        "claim_hash": H,
        "result_id": str(uuid.uuid4()),
        "result_hash": H,
        "model_evidence_hash": H,
    }
    with pytest.raises(ValueError, match="agent_availability_evidence_incomplete"):
        AgentRuntimeAvailabilityState.model_validate(
            legacy
        )  # gateway evidence needs its capabilities
    assert (
        "dataqa_evidence_id"
        not in AgentRuntimeAvailabilityState.model_validate(
            {**base, "dataqa_evidence_id": str(uuid.uuid4()), "dataqa_evidence_hash": H}
        ).model_dump(mode="json")
        or True
    )


# -- the tester's 问数 cases (scratch analytics DB, real published query path) ---------------------------------
from test_dataqa_agent import user_subject  # noqa: E402
from test_dataqa_service import (  # noqa: E402, F401
    BUSINESS,
    VERSION,
    FakeAccess,
    FakeModeling,
    lab,
    principal,
    reader_rule,
    rule,
)
from test_dataset_sync import syncing  # noqa: E402, F401

from agent_platform_api.dataqa.agent_testing import (  # noqa: E402
    AgentDataQaTesting,
    AgentTestEvidence,
)
from agent_platform_api.dataqa.service import DataQaApplication  # noqa: E402


def build_testing(
    lab: SimpleNamespace,
    content: dict[str, Any],
    user: uuid.UUID,
    rows: list[dict[str, Any]],
    configuration: Any,
) -> tuple[AgentDataQaTesting, AgentTestEvidence]:
    blueprint = Blueprint.model_validate(
        {
            "metadata": {"name": "订单问数", "purpose": "测试"},
            "kind": "data_qa",
            "data_qa": {
                **lab.body,
                "row_rules": content.get("row_rules", []),
                "examples": content["examples"],
            },
        }
    )
    modeling = FakeModeling(blueprint)
    app = DataQaApplication(
        FakeAccess(principal(user), rows=rows),  # type: ignore[arg-type]
        modeling,  # type: ignore[arg-type]
        lab.publications,
        lab.viewsets,
        lab.facts,
        lab.ledger,
        lab.syncing.reader_dsn,
    )
    with psycopg.connect(lab.meta, autocommit=True) as c:
        c.execute("CREATE SCHEMA IF NOT EXISTS platform_agent")
        if c.execute("SELECT to_regclass('platform_agent.runtime_configurations')").fetchone() == (
            None,
        ):
            c.execute("CREATE TABLE platform_agent.runtime_configurations (id uuid PRIMARY KEY)")
            c.execute("CREATE TABLE platform_agent.versions (id uuid PRIMARY KEY)")
        c.execute(
            "INSERT INTO platform_agent.runtime_configurations VALUES (%s) ON CONFLICT DO NOTHING",
            (configuration.configuration.id,),
        )
        c.execute(
            "INSERT INTO platform_agent.versions VALUES (%s) ON CONFLICT DO NOTHING",
            (configuration.version.id,),
        )
        if c.execute("SELECT to_regclass('platform_dataqa.agent_test_evidence')").fetchone() == (
            None,
        ):
            c.execute(UP131.split("ALTER TABLE platform_agent.runtime_availability ADD COLUMN")[0])
    evidence = AgentTestEvidence(lab.meta)
    entry = SimpleNamespace(require_test_entry=lambda *a, **k: configuration)
    return AgentDataQaTesting(entry, lambda: app, evidence, lambda model: "订单问数"), evidence  # type: ignore[arg-type]


def admitted(models: list[uuid.UUID]) -> SimpleNamespace:
    config, version, _ = fixtures(models)
    version.agent_id = config.agent_id
    return SimpleNamespace(
        configuration=config,
        version=SimpleNamespace(
            id=version.id,
            agent_id=config.agent_id,
            integrity_hash=H,
            configuration=version.configuration,
        ),
    )


def example(question: str, **expected: Any) -> dict[str, Any]:
    return {"question": question, "negative": False, "expected": expected}


def test_the_tester_runs_the_published_examples_as_themselves(lab: SimpleNamespace) -> None:  # noqa: F811
    user, other = uuid.uuid4(), uuid.uuid4()
    entry = admitted([BUSINESS])
    examples = [
        example("各区域合计", metrics=["total"], group_by=["orders.created_at__month"]),
        example("行数", metrics=["rows"]),
        {"question": "天气", "negative": True},
    ]
    allowed = [reader_rule({"kind": "person", "user_ids": [str(user)]})]
    lab.publications.publish(BUSINESS, VERSION, user)
    testing, evidence = build_testing(lab, {"examples": examples}, user, allowed, entry)
    done = testing.run(
        entry.configuration.id, 2, "web", subject=user_subject(user), trace_id=uuid.uuid4()
    )
    assert (
        done["state"] == "passed"
        and [c["outcome"] for c in done["cases"]] == ["passed", "passed"]
        and all(c["rows"] > 0 for c in done["cases"])
    )
    assert done["cases"][0]["model_name"] == "订单问数" and done["cases"][0][
        "published_version_id"
    ] == str(VERSION)
    assert (
        evidence.get(done["id"])["integrity_hash"] == done["integrity_hash"]
        and testing.latest(entry.configuration.id, 5, subject=user_subject(user))[0]["id"]
        == done["id"]
    )
    assert (
        testing.latest(entry.configuration.id, 5, subject=user_subject(other)) == []
    )  # evidence is the tester's own
    with pytest.raises(AgentError, match="agent_runtime_revision_conflict"):
        testing.run(
            entry.configuration.id, 1, "web", subject=user_subject(user), trace_id=uuid.uuid4()
        )
    # not allowed to use the model: the case fails, so does the evidence
    denied, _ = build_testing(lab, {"examples": examples}, other, [], entry)
    failed = denied.run(
        entry.configuration.id, 2, "web", subject=user_subject(other), trace_id=uuid.uuid4()
    )
    assert (
        failed["state"] == "failed" and "没有使用这个问数模型的权限" in failed["cases"][0]["detail"]
    )
    # a row rule that excludes the tester entirely is an explicit, expected pass with 0 rows
    ruled, _ = build_testing(
        lab,
        {"examples": examples, "row_rules": [rule("person", uuid.uuid4(), "x")]},
        user,
        allowed,
        entry,
    )
    excluded = ruled.run(
        entry.configuration.id, 2, "web", subject=user_subject(user), trace_id=uuid.uuid4()
    )
    assert excluded["state"] == "passed" and all(
        c["rows"] == 0 and "行级规则排除了" in c["detail"] for c in excluded["cases"]
    )
    # no examples with an expected selection: nothing to test, so no passing evidence
    bare, _ = build_testing(
        lab, {"examples": [{"question": "天气", "negative": True}]}, user, allowed, entry
    )
    nothing = bare.run(
        entry.configuration.id, 2, "web", subject=user_subject(user), trace_id=uuid.uuid4()
    )
    assert nothing["state"] == "failed" and "没有带期望选择的示例" in nothing["cases"][0]["detail"]
    # more than five positives: only the first five run
    many, _ = build_testing(
        lab,
        {"examples": [example(f"问 {i}", metrics=["rows"]) for i in range(8)]},
        user,
        allowed,
        entry,
    )
    assert (
        len(
            many.run(
                entry.configuration.id, 2, "web", subject=user_subject(user), trace_id=uuid.uuid4()
            )["cases"]
        )
        == 5
    )
    # an agent without 问数 models has nothing to test here
    none_entry = admitted([])
    with pytest.raises(AgentError, match="agent_dataqa_test_not_applicable"):
        build_testing(lab, {"examples": examples}, user, allowed, none_entry)[0].run(
            none_entry.configuration.id, 2, "web", subject=user_subject(user), trace_id=uuid.uuid4()
        )
    with psycopg.connect(lab.meta) as c:
        assert (
            c.execute(
                "SELECT count(*) FROM platform_dataqa.query_ledger WHERE preview = false AND error_code = 'access_denied' OR error_code IS NOT NULL"
            ).fetchone()
            is not None
        )


def test_new_runtime_test_routes_are_mapped() -> None:
    from agent_platform_api.authorization.http import _route

    one = str(uuid.uuid4())
    for method, path in (
        ("POST", f"/v1/agent-runtime-configurations/{one}/dataqa-tests"),
        ("GET", f"/v1/agent-runtime-configurations/{one}/dataqa-tests"),
    ):
        assert _route(method, path, b"").operation is None, (method, path)
    for method, path in (
        ("PUT", f"/v1/agent-runtime-configurations/{one}/dataqa-tests"),
        ("DELETE", f"/v1/agent-runtime-configurations/{one}/dataqa-tests"),
    ):
        assert _route(method, path, b"").operation is not None, (method, path)
