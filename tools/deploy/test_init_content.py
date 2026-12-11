"""init_content: the dependency digest definition, refusal paths (fakes) and a facts round trip."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest

from tools.deploy import init_content, internal_ca

NAMES = init_content.KNOWLEDGE_IMAGES
FRAGMENT = {
    name: {
        "index": "sha256:" + "a" * 64,
        "linux/amd64": f"sha256:{i}" + "b" * 63,
        "linux/arm64": f"sha256:{i}" + "c" * 63,
    }
    for i, name in enumerate(NAMES)
}


def test_dependency_digest_is_the_sha256_of_the_canonical_json_of_arch_and_per_arch_digests() -> (
    None
):
    expected = hashlib.sha256(
        json.dumps(
            {"arch": "arm64", "images": {n: FRAGMENT[n]["linux/arm64"] for n in NAMES}},
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()
    assert init_content.dependency_digest(FRAGMENT, "arm64") == expected
    assert init_content.dependency_digest(FRAGMENT, "amd64") != expected
    # unrelated images in the lock do not change it
    assert (
        init_content.dependency_digest(
            {**FRAGMENT, "postgres": {"linux/arm64": "x"}}, "arm64"
        )
        == expected
    )


def test_the_committed_lock_yields_a_valid_digest_for_both_architectures() -> None:
    lock = init_content.load_lock()
    values = {
        arch: init_content.dependency_digest(lock, arch) for arch in ("amd64", "arm64")
    }
    assert (
        all(len(v) == 64 for v in values.values())
        and values["amd64"] != values["arm64"]
    )


class Result:
    def __init__(self, rows: list[tuple[Any, ...]]) -> None:
        self.rows = rows

    def fetchone(self) -> tuple[Any, ...] | None:
        return self.rows[0] if self.rows else None

    def fetchall(self) -> list[tuple[Any, ...]]:
        return self.rows


class FakeConnection:
    def __init__(self, answers: dict[str, list[tuple[Any, ...]]]) -> None:
        self.answers = answers

    def execute(self, sql: str, params: object = None) -> Result:
        for needle, rows in self.answers.items():
            if needle in sql:
                return Result(rows)
        return Result([])


def test_admin_must_be_an_enabled_human_installation_admin_and_the_owner_tenant_is_shared() -> None:
    user, oldest, newer = uuid4(), uuid4(), uuid4()
    ok = {
        "human_profiles": [(user,)],
        "installation_admin_activation": [(1,)],
        "organizations": [(oldest,), (newer,)],
    }
    assert init_content.resolve_admin(FakeConnection(ok), "admin") == (user, oldest)
    assert init_content.admin_identity(FakeConnection({**ok, "human_profiles": [("admin",)]}), user) == ("admin", oldest)
    owned = {**ok, "platform_egress.policies": [(newer,)]}
    assert init_content.resolve_admin(FakeConnection(owned), "admin") == (user, newer)
    with pytest.raises(init_content.InitError, match="找不到已启用"):
        init_content.resolve_admin(FakeConnection({**ok, "human_profiles": []}), "nobody")
    with pytest.raises(init_content.InitError, match="不是平台安装管理员"):
        init_content.resolve_admin(
            FakeConnection({**ok, "installation_admin_activation": []}), "admin"
        )
    with pytest.raises(init_content.InitError, match="没有已启用的组织"):
        init_content.resolve_admin(FakeConnection({**ok, "organizations": []}), "admin")


def test_knowledge_destinations_are_added_to_a_policy_an_approval_created_first(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from agent_platform_api.capability.egress import EgressPolicy
    from agent_platform_api.persistence import egress_repository, integration_repository

    tenant, model_destination = uuid4(), uuid4()
    existing = EgressPolicy(
        id=init_content.ident("policy", "knowledge"), revision=1, scope="platform",
        environment="TEST", destinations=(model_destination,), classifications=("Public", "Internal"),
    )  # fmt: skip
    saved: list[tuple[EgressPolicy, int | None]] = []
    created: list[object] = []

    class Policies:
        def __init__(self, dsn: str) -> None: ...
        def policies(self) -> tuple[EgressPolicy, ...]:
            return (existing,)
        def save(self, policy: EgressPolicy, *, expected: int | None, **_: object) -> EgressPolicy:
            saved.append((policy, expected))
            return policy

    class Sources:
        def __init__(self, dsn: str) -> None: ...
        def sources(self) -> tuple[object, ...]:
            return ()
        def save_source(self, source: object, event: object, expected: object) -> None:
            created.append(source)

    monkeypatch.setattr(egress_repository, "PostgresEgressRepository", Policies)
    monkeypatch.setattr(integration_repository, "PostgresIntegrationRepository", Sources)
    policy, engine, provider, lines = init_content.create_destinations_and_policy(
        "dsn", uuid4(), tenant, "reason", "emb", None
    )
    assert len(created) == 2
    (merged, expected), = saved
    assert expected == 1 and merged.revision == 2
    assert set(merged.destinations) == {model_destination, engine, provider}
    assert any("egress_policy" in line for line in lines)


def model_answers(**override: Any) -> dict[str, list[tuple[Any, ...]]]:
    registry = uuid4()
    configuration = {
        "name": "emb", "provider": "p", "model_id": "text-embedding-x", "endpoint": "https://embed.example.test/v1/embeddings",
        "type": "Embedding", "location": "cloud", "environment": "TEST", "embedding_dimensions": 4,
    }  # fmt: skip
    answers: dict[str, list[tuple[Any, ...]]] = {
        "model_governance.registry r": [(registry, 3, False, "TEST", configuration)],
        "credentials.owner": [(uuid4(), 3)],
        "binding_revision": [(uuid4(),)],
        "encrypted_material": [(1,)],
    }
    answers.update(override)
    return answers


def test_embedding_model_refusals_tell_the_deployer_to_configure_it_first(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    public = lambda host: ("93.184.216.34",)
    facts = init_content.resolve_model(FakeConnection(model_answers()), "emb", public)
    assert (
        facts.dimensions == 4
        and facts.addresses == ("93.184.216.34",)
        and facts.revision == 3
    )
    with pytest.raises(init_content.InitError, match="“模型”页"):
        init_content.resolve_model(
            FakeConnection(model_answers(**{"model_governance.registry r": []})),
            "emb",
            public,
        )
    wrong = model_answers()
    row = list(wrong["model_governance.registry r"][0])
    row[4] = {k: v for k, v in row[4].items() if k != "embedding_dimensions"} | {
        "type": "Chat"
    }
    with pytest.raises(init_content.InitError, match="不是已启用的嵌入模型"):
        init_content.resolve_model(
            FakeConnection({**wrong, "model_governance.registry r": [tuple(row)]}),
            "emb",
            public,
        )
    with pytest.raises(init_content.InitError, match="还没有保存 API 密钥"):
        init_content.resolve_model(
            FakeConnection(model_answers(binding_revision=[])), "emb", public
        )
    with pytest.raises(init_content.InitError, match="之后又被修改"):
        init_content.resolve_model(
            FakeConnection(model_answers(**{"credentials.owner": [(uuid4(), 2)]})),
            "emb",
            public,
        )
    with pytest.raises(init_content.InitError, match="不可用"):
        init_content.resolve_model(
            FakeConnection(model_answers(encrypted_material=[])), "emb", public
        )
    with pytest.raises(init_content.InitError, match="公网"):
        init_content.resolve_model(
            FakeConnection(model_answers()), "emb", lambda host: ()
        )


def test_resolver_refuses_private_addresses(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        init_content.socket,
        "getaddrinfo",
        lambda *a, **k: [(2, 1, 6, "", ("10.0.0.5", 443))],
    )
    assert init_content.resolve_addresses("stub") == ()
    monkeypatch.setattr(
        init_content.socket,
        "getaddrinfo",
        lambda *a, **k: [(2, 1, 6, "", ("93.184.216.34", 443))],
    )
    assert init_content.resolve_addresses("embed") == ("93.184.216.34",)


def test_generated_facts_pass_the_runtime_validation(tmp_path: Path) -> None:
    """The facts files, their pins and the profile section are exactly what rc2_runtime.configurations accepts."""
    from agent_platform_api.content.configuration import ExactConfigurationReference
    from agent_platform_api.knowledge_engine import origins

    from tools.local_runtime import rc2_runtime

    origins.configure_container(("platform", "ragflow"), ("ragflow", 9380))
    try:
        lock = init_content.load_lock()
        descriptor = init_content.build_descriptor(lock, "arm64")
        processing, qualification = init_content.fixed_references(descriptor)
        egress = ExactConfigurationReference(id=uuid4(), revision=1, sha256="d" * 64)
        model = init_content.ModelFacts(
            registry_id=uuid4(), revision=3, name="emb", configuration_json="{}", credential_generation=uuid4(),
            owner_id=uuid4(), provider="p", upstream_model="m", endpoint="https://embed.example.test/v1/embeddings",
            dimensions=4, addresses=("93.184.216.34",),
        )  # fmt: skip
        installed = init_content.build_installed(
            model, descriptor, processing, egress, uuid4(), uuid4(), "tenantmodel1"
        )
        broker_token = "T" * 43
        plan = {
            "incarnation_id": str(uuid4()), "tenant_id": "tenant1", "provider_id": "provider1",
            "wire_model": installed.wire_model, "broker_endpoint": init_content.BROKER_ORIGIN + "/v1", "max_tokens": 8192,
        }  # fmt: skip
        current, normal = init_content.build_facts(
            descriptor=descriptor, processing=processing, qualification=qualification, egress=egress,
            embedding_reference=installed.model.model, installed=installed, plan=plan,
            broker_token_sha256=hashlib.sha256(broker_token.encode()).hexdigest(),
        )  # fmt: skip
        current_sha = hashlib.sha256(current).hexdigest()
        normal_bytes = normal(current_sha)
        (tmp_path / "current.json").write_bytes(current)
        (tmp_path / "normal.json").write_bytes(normal_bytes)
        (tmp_path / "token").write_text(broker_token)
        internal_ca.generate(tmp_path / "ca")
        _configuration, network, catalog = rc2_runtime.configurations(
            tmp_path / "current.json", current_sha, tmp_path / "ca" / "server.pem", tmp_path / "ca" / "server-key.pem",
            ca_bundle=tmp_path / "ca" / "ca.pem", engine_token_file=tmp_path / "token",
            engine_origin=init_content.ENGINE_ORIGIN, broker_origin=init_content.BROKER_ORIGIN,
            normal_facts_path=tmp_path / "normal.json", normal_facts_sha256=hashlib.sha256(normal_bytes).hexdigest(),
        )  # fmt: skip
        assert (
            network.broker_origin == init_content.BROKER_ORIGIN
            and len(catalog.entries("TEST")) == 1
        )
        assert descriptor.dependency_digest == init_content.dependency_digest(
            lock, "arm64"
        )
    finally:
        origins.reset()


def test_second_run_is_refused_without_rebuild(tmp_path: Path) -> None:
    import argparse

    marker = tmp_path / "content" / "enabled.json"
    marker.parent.mkdir()
    marker.write_text("{}")
    arguments = argparse.Namespace(
        secrets_dir=tmp_path, rebuild=False, admin="admin", embedding_model="emb"
    )
    with pytest.raises(init_content.InitError, match="已经启用"):
        init_content.run(arguments, {"PLATFORM_ADMIN_DSN": "unused"})


# ---- two phases -----------------------------------------------------------------------------------


class FakeRagflow(init_content.Ragflow):
    def __init__(self, failures: int = 0) -> None:
        self.failures, self.logins = failures, 0

    def registration_enabled(self) -> bool:
        if self.failures:
            self.failures -= 1
            raise OSError("not up")
        return True

    def service_session(self, email: str, password: str) -> str:
        self.logins += 1
        return "session"

    def api_token(self, session: str) -> tuple[str, str]:
        return "ragflow-token", "tenant-1"

    def provider_id(self, session: str) -> str:
        return "provider-1"


def test_engine_phase_is_model_independent_idempotent_and_waits_for_the_api(tmp_path: Path) -> None:
    ragflow = FakeRagflow(failures=2)
    slept: list[float] = []
    assert not init_content.engine_ready(tmp_path)
    init_content.engine_phase(tmp_path, ragflow=ragflow, sleep=slept.append)
    assert slept == [5, 5] and init_content.engine_ready(tmp_path)
    content = tmp_path / "content"
    first = json.loads((content / "ragflow-service.json").read_text())
    assert first["provider_id"] == "provider-1" and first["tenant_id"] == "tenant-1"
    assert (content / "engine-token").read_text() == "ragflow-token"
    assert not (content / "enabled.json").exists()
    init_content.engine_phase(tmp_path, ragflow=FakeRagflow())
    again = json.loads((content / "ragflow-service.json").read_text())
    assert again == first  # same service account and password
    with pytest.raises(init_content.InitError, match="没有就绪"):
        init_content.engine_phase(
            tmp_path,
            ragflow=FakeRagflow(failures=99),
            wait_seconds=0,
            sleep=lambda _s: None,
        )


def test_model_phase_needs_the_engine_and_records_the_approver_and_reason(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from types import SimpleNamespace
    from uuid import uuid4

    admin, tenant = uuid4(), uuid4()
    with pytest.raises(init_content.InitError) as unready:
        init_content.model_phase(
            "unused", tmp_path, admin=admin, tenant=tenant, login="a", model_key="m", reason="r"
        )
    assert unready.value.code == "knowledge_engine_unready"
    init_content.engine_phase(tmp_path, ragflow=FakeRagflow())
    (tmp_path / "runtime-profile.json").write_text("{}")
    seen: dict[str, object] = {}

    class Connection:
        def __enter__(self) -> "Connection":
            return self

        def __exit__(self, *exc: object) -> None:
            return None

    import psycopg

    monkeypatch.setattr(psycopg, "connect", lambda dsn: Connection())
    monkeypatch.setattr(
        init_content,
        "resolve_model",
        lambda connection, key, resolver=None: SimpleNamespace(name="嵌入模型", registry_id=uuid4()),
    )

    def destinations(dsn: str, who: object, where: object, reason: str, name: str, descriptor: object):
        seen.update(admin=who, tenant=where, reason=reason)
        raise init_content.InitError("stop here", "stopped")

    monkeypatch.setattr(init_content, "create_destinations_and_policy", destinations)
    with pytest.raises(init_content.InitError, match="stop here"):
        init_content.model_phase(
            "unused",
            tmp_path,
            admin=admin,
            tenant=tenant,
            login="张三",
            model_key="m",
            reason=init_content.UI_REASON.format(login="张三"),
        )
    assert seen == {
        "admin": admin,
        "tenant": tenant,
        "reason": "知识库启用：平台管理员 张三 在模型配置页面确认",
    }
    assert init_content.REASON.format(login="x") == "知识库启用：由部署人员执行，经平台管理员 x 批准"
    (tmp_path / "content" / "enabled.json").write_text("{}")
    with pytest.raises(init_content.InitError) as already:
        init_content.model_phase(
            "unused", tmp_path, admin=admin, tenant=tenant, login="a", model_key="m", reason="r"
        )
    assert already.value.code == "knowledge_already_enabled"

