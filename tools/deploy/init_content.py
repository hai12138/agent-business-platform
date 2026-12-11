"""Knowledge (content) wiring on a container installation, in two phases.

    python -m tools.deploy.init_content --engine-only
    python -m tools.deploy.init_content --admin <login> --embedding-model <name or id> [--rebuild]

`engine_phase` (model independent, run by `abp install/upgrade`): RAGFlow service user, API token and
provider id -> content/ragflow-service.json + content/engine-token. No approval, no egress record.
`model_phase` (run by the platform when an administrator picks the embedding model on the model page, or by
`abp knowledge enable`): the rest. The approving admin is recorded on every record it creates.

The deployer running this command and naming the approving platform admin is the human action. Every
record it creates (two egress destinations, one egress policy) is attributed to that admin with a fixed
reason. Nothing here calls a model provider and no provider key is read.

Steps: resolve and check the admin and the embedding model -> RAGFlow service user + API token ->
egress destinations + policy -> RAGFlow provider/instance/model provisioning (through the vetted
`Rc2ProvisioningAdapter`) -> facts files + pins -> `content` profile section. The platform is restarted
afterwards by the caller.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import secrets
import socket
import sys
import tempfile
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from datetime import UTC, datetime
from ipaddress import ip_address
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID, uuid4, uuid5

from pydantic import SecretStr

APP = Path(__file__).resolve().parents[2]
LOCK = APP / "infra" / "deploy" / "release-images.lock.json"
SECRETS_DIR = Path("/run/abp/secrets")
CONTENT_DIRNAME = "content"
KNOWLEDGE_IMAGES = ("ragflow", "elasticsearch", "mysql", "silo", "nats", "kvrocks")
NAMESPACE = UUID("6f0d1a52-0c6a-4a35-9b0e-0b1c3f2d9a11")
ENGINE_ORIGIN = "https://platform:19601"
BROKER_ORIGIN = "https://platform:19602"
RAGFLOW_API = "http://ragflow:9380"
PROVIDER_NAME = "OpenAI-API-Compatible"
SERVICE_EMAIL = "abp-service@abp.invalid"
REASON = "知识库启用：由部署人员执行，经平台管理员 {login} 批准"
UI_REASON = "知识库启用：平台管理员 {login} 在模型配置页面确认"
CEILING = {
    "max_requests": 500,
    "max_input_bytes": 2731000,
    "max_tokens": 4096000,
    "max_cost_minor": 500,
    "request_max_tokens": 8192,
}
MAX_TOKENS = 8192


class InitError(Exception):
    """A refusal with a message for the deployer (Chinese) and a stable code for the page."""

    def __init__(self, message: str, code: str = "knowledge_setup_failed") -> None:
        super().__init__(message)
        self.code = code


def dependency_digest(lock_images: dict[str, Any], arch: str) -> str:
    """Definition for container installations (both architectures): sha256 of the canonical JSON
    (sorted keys, no whitespace, UTF-8) of `{"arch": <amd64|arm64>, "images": {name: per-arch digest}}`
    over the six knowledge-engine images of infra/deploy/release-images.lock.json (ragflow,
    elasticsearch, mysql, silo, nats, kvrocks). The historical value of the local installation is
    unchanged and is not derived this way."""
    images = {name: lock_images[name][f"linux/{arch}"] for name in KNOWLEDGE_IMAGES}
    canonical = json.dumps(
        {"arch": arch, "images": images},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def host_arch() -> str:
    return "arm64" if platform.machine() in ("aarch64", "arm64") else "amd64"


def load_lock() -> dict[str, Any]:
    images: dict[str, Any] = json.loads(LOCK.read_text())["images"]
    return images


def ident(kind: str, *parts: str) -> UUID:
    return uuid5(NAMESPACE, ":".join((kind, *parts)))


def canonical_json(value: object) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode()


# ---- facts --------------------------------------------------------------------------------------


def build_descriptor(lock_images: dict[str, Any], arch: str) -> Any:
    from agent_platform_api.content.live_domain import Rc2Descriptor

    digest = lock_images["ragflow"]["index"]
    return Rc2Descriptor(
        id=ident("descriptor", arch, digest),
        revision=1,
        image_digest=digest,
        platform=f"linux/{arch}",  # type: ignore[arg-type]
        dependency_digest=dependency_digest(lock_images, arch),
    )


def fixed_references(descriptor: Any) -> tuple[Any, Any]:
    """(processing, engine_qualification): installation-defined exact references; no record backs them."""
    from agent_platform_api.content.configuration import ExactConfigurationReference

    processing = ExactConfigurationReference(
        id=ident("processing", "general/1"),
        revision=1,
        sha256=hashlib.sha256(canonical_json({"processing": "general/1"})).hexdigest(),
    )
    qualification = ExactConfigurationReference(
        id=ident("qualification", str(descriptor.id)),
        revision=1,
        sha256=hashlib.sha256(
            canonical_json(
                {
                    "qualification": "container-install/1",
                    "engine": descriptor.reference().sha256,
                }
            )
        ).hexdigest(),
    )
    return processing, qualification


class ModelFacts:
    """What the registry/credential rows say about the chosen embedding model."""

    def __init__(
        self,
        *,
        registry_id: UUID,
        revision: int,
        name: str,
        configuration_json: str,
        credential_generation: UUID,
        owner_id: UUID,
        provider: str,
        upstream_model: str,
        endpoint: str,
        dimensions: int,
        addresses: tuple[str, ...],
    ) -> None:
        self.registry_id, self.revision, self.name = registry_id, revision, name
        self.configuration_json = configuration_json
        self.credential_generation, self.owner_id = credential_generation, owner_id
        self.provider, self.upstream_model, self.endpoint = (
            provider,
            upstream_model,
            endpoint,
        )
        self.dimensions, self.addresses = dimensions, addresses


def build_installed(
    model: ModelFacts,
    descriptor: Any,
    processing: Any,
    egress: Any,
    engine_destination: UUID,
    provider_destination: UUID,
    tenant_model: str,
    wire_model: str | None = None,
) -> Any:
    from agent_platform_api.content.configuration import ExactConfigurationReference
    from agent_platform_api.content.execution_authority import (
        InstalledKnowledgeExecution,
        normal_wire_model,
    )
    from agent_platform_api.content.execution_domain import (
        EmbeddingConfiguration,
        SpendLimit,
    )

    embedding = EmbeddingConfiguration(
        model=ExactConfigurationReference(
            id=model.registry_id,
            revision=model.revision,
            sha256=hashlib.sha256(model.configuration_json.encode()).hexdigest(),
        ),
        credential_generation=model.credential_generation,
        owner_id=model.owner_id,
        provider=model.provider,
        upstream_model=model.upstream_model,
        endpoint=model.endpoint,
        allowed_addresses=model.addresses,
        dimensions=model.dimensions,
        rate_numerator=1,
        rate_denominator=20000,
        currency="CNY",
    )
    wire = wire_model or normal_wire_model(embedding)
    return InstalledKnowledgeExecution(
        engine_id=ident("engine", str(descriptor.id)),
        engine=descriptor.reference(),
        processing=processing,
        engine_egress=egress,
        provider_egress=egress,
        engine_destination=engine_destination,
        provider_destination=provider_destination,
        model=embedding,
        wire_model=wire,
        tenant_model=tenant_model,
        ceiling=SpendLimit(**CEILING),
        classification="Internal",
    )


def build_facts(
    *,
    descriptor: Any,
    processing: Any,
    qualification: Any,
    egress: Any,
    embedding_reference: Any,
    installed: Any,
    plan: dict[str, object],
    broker_token_sha256: str,
) -> tuple[bytes, Callable[[str], bytes]]:
    """(current-facts bytes, builder of the normal-facts bytes given the current-facts sha256)."""
    from agent_platform_api.content.configuration import LocalKnowledgeConfiguration

    configuration = LocalKnowledgeConfiguration(
        id=ident("configuration", str(descriptor.id)),
        revision=1,
        environment="TEST",
        engine=descriptor.reference(),
        processing=processing,
        embedding=embedding_reference,
        egress=egress,
    )
    current = canonical_json(
        {
            "schema": "rc2-current-formal/1",
            "descriptor": descriptor.model_dump(mode="json"),
            "configuration": configuration.model_dump(mode="json"),
            "engine_qualification": qualification.model_dump(mode="json"),
            "egress": egress.model_dump(mode="json"),
            "provisioning": plan,
        }
    )

    def normal(current_sha256: str) -> bytes:
        return canonical_json(
            {
                "schema": "normal-knowledge-local/1",
                "installed": installed.model_dump(mode="json"),
                "engine_endpoint": ENGINE_ORIGIN,
                "broker_token_sha256": broker_token_sha256,
                "provisioning": plan,
                "existing_catalog_sha256": current_sha256,
            }
        )

    return current, normal


# ---- RAGFlow ------------------------------------------------------------------------------------


class Ragflow:
    """The few RAGFlow calls init needs. Registration is open only until the token exists."""

    def __init__(
        self, base: str = RAGFLOW_API, opener: Callable[..., Any] | None = None
    ) -> None:
        self.base, self._open = base, opener or urllib.request.urlopen

    def call(
        self,
        method: str,
        path: str,
        body: object | None = None,
        auth: str | None = None,
    ) -> tuple[Any, dict[str, str]]:
        data = (
            None if body is None else json.dumps(body, separators=(",", ":")).encode()
        )
        headers = {"Content-Type": "application/json"}
        if auth:
            headers["Authorization"] = auth
        request = urllib.request.Request(
            self.base + path, method=method, data=data, headers=headers
        )
        try:
            with self._open(request, timeout=20) as reply:
                return json.loads(reply.read(1_048_576)), dict(reply.headers)
        except urllib.error.HTTPError as error:
            return json.loads(error.read(65536) or b"{}"), dict(error.headers)

    def login(self, email: str, password: str) -> str | None:
        payload, headers = self.call(
            "POST", "/api/v1/auth/login", {"email": email, "password": password}
        )
        return headers.get("Authorization") if payload.get("code") == 0 else None

    def service_session(self, email: str, password: str) -> str:
        token = self.login(email, password)
        if token is None:
            payload, _ = self.call(
                "POST",
                "/api/v1/users",
                {"email": email, "nickname": "abp", "password": password},
            )
            if payload.get("code") != 0:
                raise InitError(
                    "无法在知识引擎中创建服务账号（可能已关闭注册但账号信息已丢失）；"
                    "请使用 abp knowledge enable --rebuild 前先恢复 run-secrets 备份。"
                )
            token = self.login(email, password)
        if token is None:
            raise InitError("知识引擎服务账号登录失败")
        return token

    def api_token(self, session: str) -> tuple[str, str]:
        """(api token, tenant id): the existing one, else a new one."""
        payload, _ = self.call("GET", "/api/v1/system/tokens", auth=session)
        rows = payload.get("data") or []
        if not rows:
            payload, _ = self.call("POST", "/api/v1/system/tokens", {}, auth=session)
            rows = [payload.get("data")] if payload.get("code") == 0 else []
        if not rows or not rows[0] or not rows[0].get("token"):
            raise InitError("无法从知识引擎获取 API 令牌")
        return str(rows[0]["token"]), str(rows[0]["tenant_id"])

    def provider_id(self, session: str) -> str:
        """Provider ids exist only once an instance exists: a first inert bootstrap instance reveals it."""
        self.call(
            "PUT", "/api/v1/providers", {"provider_name": PROVIDER_NAME}, auth=session
        )
        base = f"/api/v1/providers/{PROVIDER_NAME}/instances"
        payload, _ = self.call("GET", base, auth=session)
        rows = payload.get("data") or []
        if not rows:
            body = {
                "instance_name": "abp-bootstrap",
                "api_key": secrets.token_urlsafe(32),
                "base_url": BROKER_ORIGIN + "/v1",
                "region": "",
                "model_info": [
                    {
                        "model_name": "abp-bootstrap",
                        "model_type": ["embedding"],
                        "max_tokens": MAX_TOKENS,
                        "extra": {},
                    }
                ],
            }
            created, _ = self.call("POST", base, body, auth=session)
            if created.get("code") != 0:
                raise InitError("无法在知识引擎中登记模型服务商")
            payload, _ = self.call("GET", base, auth=session)
            rows = payload.get("data") or []
        if not rows:
            raise InitError("知识引擎没有返回模型服务商标识")
        return str(rows[0]["provider_id"])

    def registration_enabled(self) -> bool:
        payload, _ = self.call("GET", "/api/v1/system/config")
        return bool((payload.get("data") or {}).get("registerEnabled"))


class PlainTransport:
    """ProvisioningTransport over the internal plain-HTTP RAGFlow API with the service API token."""

    def __init__(self, ragflow: Ragflow, token: str) -> None:
        self.ragflow, self.token = ragflow, token

    def send(self, request: Any, qualification: Any) -> Any:
        from agent_platform_api.knowledge_engine.rc2_codec import Rc2WireResponse

        body = json.loads(request.body) if request.body else None
        payload, _ = self.ragflow.call(
            request.method, request.path, body, auth="Bearer " + self.token
        )
        return Rc2WireResponse(200, json.dumps(payload).encode())


class OnceAuthority:
    def current(self, plan: Any, qualification: Any) -> None:
        plan.validate()

    def reserve_create(self, plan: Any, qualification: Any) -> None:
        self.reserved = plan.instance_name

    def require_attempt(self, plan: Any, qualification: Any) -> None:
        if getattr(self, "reserved", None) != plan.instance_name:
            raise InitError("知识引擎实例创建记录缺失")


def provision(
    ragflow: Ragflow,
    token: str,
    plan: Any,
    broker_token: str,
    qualification: Any,
) -> str:
    """Creates the workload provider instance/model in RAGFlow; returns the tenant model id."""
    from agent_platform_api.knowledge_engine.rc2_provisioning import (
        Rc2ProvisioningAdapter,
    )

    adapter = Rc2ProvisioningAdapter(PlainTransport(ragflow, token), OnceAuthority())
    result = adapter.create(plan, SecretStr(broker_token), qualification)
    return str(result.dataset_tenant_model_ref)


# ---- database -----------------------------------------------------------------------------------


def resolve_admin(connection: Any, login: str) -> tuple[UUID, UUID]:
    """(platform user id, tenant id) of an enabled Human installation administrator."""
    row = connection.execute(
        """SELECT x.user_id FROM (
               SELECT platform_user_id AS user_id FROM platform_identity.human_profiles
               WHERE username = %(l)s
               UNION
               SELECT platform_user_id FROM platform_access.default_admin_setup
               WHERE username = %(l)s AND stage = 'complete') x
           JOIN platform_identity.platform_users u ON u.id = x.user_id
           WHERE u.status = 'enabled'""",
        {"l": login},
    ).fetchone()
    if row is None:
        raise InitError(f"找不到已启用的平台账号“{login}”，请核对登录名。")
    user = row[0]
    admin = connection.execute(
        """SELECT 1 FROM platform_access.installation_admin_activation a
           WHERE a.initial_user_id = %(u)s
              OR EXISTS (SELECT 1 FROM platform_role.platform_role_assignments r
                         WHERE r.platform_user_id = %(u)s AND r.role_id = a.initial_role_id
                           AND r.status = 'active')""",
        {"u": user},
    ).fetchone()
    if admin is None:
        raise InitError(f"账号“{login}”不是平台安装管理员，不能批准启用知识库。")
    return user, owner_tenant(connection)


def owner_tenant(connection: Any) -> UUID:
    """One knowledge engine serves the whole platform: its resources belong to the platform owner tenant."""
    from agent_platform_api.persistence.platform_owner import (
        OwnerTenantError,
        platform_owner_tenant,
    )

    try:
        return platform_owner_tenant(connection)
    except OwnerTenantError:
        raise InitError("没有已启用的组织，无法启用知识库。") from None


MODEL_PROBLEM = (
    "请先在“模型”页添加一个已启用的嵌入模型并保存它的 API 密钥，然后重新运行。"
)


def resolve_model(
    connection: Any, key: str, resolver: Callable[[str], tuple[str, ...]] | None = None
) -> ModelFacts:
    from agent_platform_api.model_governance.domain import ModelConfiguration

    row = connection.execute(
        """SELECT r.id, r.revision, r.disabled, r.environment, rr.configuration
           FROM platform_model_governance.registry r
           JOIN platform_model_governance.registry_revision rr
             ON rr.aggregate_id = r.id AND rr.revision = r.revision
           WHERE r.id::text = %(k)s OR rr.configuration->>'name' = %(k)s""",
        {"k": key},
    ).fetchone()
    if row is None:
        raise InitError(f"找不到模型“{key}”。" + MODEL_PROBLEM, "model_not_found")
    registry_id, revision, disabled, environment, raw = row
    configuration = ModelConfiguration.model_validate(raw)
    if disabled or environment != "TEST" or configuration.type != "Embedding":
        raise InitError(
            f"模型“{configuration.name}”不是已启用的嵌入模型。" + MODEL_PROBLEM,
            "model_not_embedding",
        )
    if configuration.embedding_dimensions is None:
        raise InitError(
            f"模型“{configuration.name}”没有设置向量维度。请在“模型”页补充后重新运行。",
            "model_no_dimensions",
        )
    owner = connection.execute(
        "SELECT owner_id, current_revision FROM platform_model_credentials.owner WHERE registry_id = %s",
        (registry_id,),
    ).fetchone()
    binding = None
    if owner is not None:
        binding = connection.execute(
            """SELECT b.generation FROM platform_model_credentials.binding_revision b
               WHERE b.registry_id = %s AND b.registry_revision = %s AND NOT b.revoked""",
            (registry_id, owner[1]),
        ).fetchone()
    if owner is None or binding is None:
        raise InitError(
            f"模型“{configuration.name}”还没有保存 API 密钥。" + MODEL_PROBLEM,
            "model_no_credential",
        )
    if owner[1] != revision:
        raise InitError(
            f"模型“{configuration.name}”在保存密钥之后又被修改。请在“模型”页重新保存 API 密钥后重新运行。",
            "model_credential_changed",
        )
    stored = connection.execute(
        "SELECT 1 FROM platform_model_credentials.encrypted_material WHERE generation = %s",
        (binding[0],),
    ).fetchone()
    if stored is None:
        raise InitError(
            f"模型“{configuration.name}”的 API 密钥不可用。" + MODEL_PROBLEM,
            "model_no_credential",
        )
    target = urlsplit(configuration.endpoint)
    from agent_platform_api.provider_boundary import model_scheme_allowed

    if not target.hostname or not model_scheme_allowed(
        target.scheme, configuration.location
    ):
        raise InitError(
            "云端嵌入模型的地址必须是 https；本地模型可以是 http 或 https。",
            "model_address_invalid",
        )
    port = target.port or (443 if target.scheme == "https" else 80)
    location = configuration.location
    addresses = (resolver or (lambda host: resolve_addresses(host, port, location)))(
        target.hostname
    )
    if not addresses:
        raise InitError(
            f"无法解析嵌入模型地址 {target.hostname}，或它不在允许的范围内"
            "（云端：公网地址；本地：回环或内网地址，不含 Docker 内部网络）。",
            "model_address_invalid",
        )
    return ModelFacts(
        registry_id=registry_id,
        revision=revision,
        name=configuration.name,
        configuration_json=configuration.model_dump_json(),
        credential_generation=binding[0],
        owner_id=owner[0],
        provider=configuration.provider,
        upstream_model=configuration.model_id,
        endpoint=configuration.endpoint,
        dimensions=configuration.embedding_dimensions,
        addresses=addresses,
    )


def resolve_addresses(
    host: str, port: int = 443, location: str = "cloud"
) -> tuple[str, ...]:
    from agent_platform_api.provider_boundary import model_addresses_allowed

    try:
        rows = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError:
        return ()
    found = {str(ip_address(row[4][0])) for row in rows}
    if not model_addresses_allowed(found, location):
        return ()
    return tuple(sorted(found))


def create_destinations_and_policy(
    dsn: str,
    admin: UUID,
    tenant: UUID,
    reason: str,
    model_name: str,
    descriptor: Any,
) -> tuple[Any, UUID, UUID, list[str]]:
    """Two destinations (data sources) and one egress policy; idempotent. Returns (policy, ids...)."""
    from agent_platform_api.authorization.tenancy import TenantView, tenant_view
    from agent_platform_api.capability.egress import EgressPolicy
    from agent_platform_api.integrations.domain import DataSource, IntegrationEvent
    from agent_platform_api.persistence.egress_repository import (
        PostgresEgressRepository,
    )
    from agent_platform_api.persistence.integration_repository import (
        PostgresIntegrationRepository,
    )

    created: list[str] = []
    now = datetime.now(UTC)
    trace = uuid4()
    sources = PostgresIntegrationRepository(dsn)
    policies = PostgresEgressRepository(dsn)
    engine_id, provider_id = (
        ident("source", "engine"),
        ident("source", "embedding-provider"),
    )
    with tenant_view(TenantView(allowed=None, selected=tenant, sole=tenant)):
        existing = {item.id for item in sources.sources()}
        for identifier, name in (
            (engine_id, "知识引擎（RAGFlow，内部）"),
            (provider_id, f"嵌入模型服务（{model_name}）"),
        ):
            if identifier in existing:
                continue
            source = DataSource(
                id=identifier, name=name, kind="rest", revision=1, enabled=True,
                created_at=now, updated_at=now,
            )  # fmt: skip
            event = IntegrationEvent(
                id=uuid4(), source_id=identifier, operation="source.created", revision=1,
                actor_id=admin, trace_id=trace, occurred_at=now,
            )  # fmt: skip
            sources.save_source(source, event, None)
            created.append(f"data_source {identifier}")
        policy_id = ident("policy", "knowledge")
        current = next(
            (item for item in policies.policies() if item.id == policy_id), None
        )
        if current is None:
            current = policies.save(
                EgressPolicy(
                    id=policy_id, revision=1, scope="platform", environment="TEST",
                    destinations=(engine_id, provider_id), classifications=("Public", "Internal"),
                ),
                expected=None, actor_id=admin, trace_id=trace,
            )  # fmt: skip
            created.append(f"egress_policy {policy_id} (reason: {reason})")
        else:  # a model approval may have created it first, with only the model destination
            wanted = {engine_id, provider_id}
            if not wanted <= set(current.destinations):
                current = policies.save(
                    current.model_copy(
                        update={
                            "destinations": tuple(sorted({*current.destinations, *wanted})),
                            "revision": current.revision + 1,
                        }
                    ),
                    expected=current.revision, actor_id=admin, trace_id=trace,
                )  # fmt: skip
                created.append(f"egress_policy {policy_id} (reason: {reason})")
    return current, engine_id, provider_id, created


# ---- orchestration ------------------------------------------------------------------------------


def write_private(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    descriptor, temporary = tempfile.mkstemp(dir=path.parent)
    with os.fdopen(descriptor, "wb") as handle:
        handle.write(data)
    os.chmod(temporary, 0o600)
    os.replace(temporary, path)


def update_profile(profile_path: Path, content_dir: Path, pins: dict[str, str]) -> None:
    profile = json.loads(profile_path.read_text())
    profile["installation"] = "container"
    profile["content"] = {
        "facts_file": str(content_dir / "rc2-current-facts.json"),
        "normal_facts_file": str(content_dir / "normal-knowledge-facts.json"),
        "ca_bundle": "/run/abp/tls/ca-bundle.pem",
        "engine_token_file": str(content_dir / "engine-token"),
        "engine_origin": ENGINE_ORIGIN,
        "broker_origin": BROKER_ORIGIN,
    }
    profile["pins"] = {**profile.get("pins", {}), **pins}
    write_private(profile_path, json.dumps(profile).encode())


def read_service(content_dir: Path) -> dict[str, str] | None:
    path = content_dir / "ragflow-service.json"
    if not path.exists():
        return None
    value: dict[str, str] = json.loads(path.read_text())
    return value


def engine_ready(secrets_dir: Path) -> bool:
    content_dir = secrets_dir / CONTENT_DIRNAME
    service = read_service(content_dir)
    return bool(
        service
        and service.get("provider_id")
        and service.get("tenant_id")
        and (content_dir / "engine-token").exists()
    )


def model_enabled(secrets_dir: Path) -> bool:
    return (secrets_dir / CONTENT_DIRNAME / "enabled.json").exists()


def wait_for_api(
    ragflow: Ragflow,
    *,
    seconds: float = 300,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> None:
    """RAGFlow takes minutes to start on a fresh install: poll until its API answers."""
    deadline = clock() + seconds
    while True:
        try:
            ragflow.registration_enabled()
            return
        except (OSError, ValueError):
            if clock() >= deadline:
                raise InitError(
                    "知识引擎在限定时间内没有就绪；请用 abp logs ragflow 查看。"
                ) from None
            sleep(5)


def engine_phase(
    secrets_dir: Path,
    *,
    ragflow: Ragflow | None = None,
    wait_seconds: float = 300,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> list[str]:
    """Idempotent and model independent: creates no approval, egress or registry record."""
    content_dir = secrets_dir / CONTENT_DIRNAME
    ragflow = ragflow or Ragflow()
    wait_for_api(ragflow, seconds=wait_seconds, sleep=sleep, clock=clock)
    service = read_service(content_dir) or {
        "email": SERVICE_EMAIL,
        "password": secrets.token_urlsafe(24),
    }
    session = ragflow.service_session(service["email"], service["password"])
    write_private(content_dir / "ragflow-service.json", json.dumps(service).encode())
    api_token, ragflow_tenant = ragflow.api_token(session)
    write_private(content_dir / "engine-token", api_token.encode())
    service = {
        **service,
        "tenant_id": ragflow_tenant,
        "provider_id": ragflow.provider_id(session),
    }
    write_private(content_dir / "ragflow-service.json", json.dumps(service).encode())
    return [f"ragflow_service_user {service['email']}"]


def admin_identity(connection: Any, user: UUID) -> tuple[str, UUID]:
    """(login name, tenant id) of the platform user who approves in the page."""
    row = connection.execute(
        """SELECT username FROM platform_identity.human_profiles WHERE platform_user_id = %s
           UNION SELECT username FROM platform_access.default_admin_setup
           WHERE platform_user_id = %s AND stage = 'complete'""",
        (user, user),
    ).fetchone()
    return (str(row[0]) if row and row[0] else str(user)), owner_tenant(connection)


def model_phase(
    dsn: str,
    secrets_dir: Path,
    *,
    admin: UUID,
    tenant: UUID,
    login: str,
    model_key: str,
    reason: str,
    rebuild: bool = False,
    resolver: Callable[[str], tuple[str, ...]] | None = None,
    ragflow: Ragflow | None = None,
) -> list[str]:
    """Everything that depends on the chosen embedding model; attributed to `admin`."""
    import psycopg
    from agent_platform_api.knowledge_engine import origins

    origins.configure_container(("platform", "ragflow"), ("ragflow", 9380))
    content_dir = secrets_dir / CONTENT_DIRNAME
    if model_enabled(secrets_dir) and not rebuild:
        raise InitError(
            "知识库已经启用。如需重建请使用 --rebuild。", "knowledge_already_enabled"
        )
    service = read_service(content_dir)
    if not engine_ready(secrets_dir) or service is None:
        raise InitError(
            "知识引擎还没有就绪，请稍后再试（abp status 查看）。",
            "knowledge_engine_unready",
        )
    api_token = (content_dir / "engine-token").read_text().strip()
    ragflow = ragflow or Ragflow()
    lock_images, arch = load_lock(), host_arch()
    with psycopg.connect(dsn) as connection:
        model = resolve_model(connection, model_key, resolver)
    descriptor = build_descriptor(lock_images, arch)
    processing, qualification = fixed_references(descriptor)
    policy, engine_dest, provider_dest, created = create_destinations_and_policy(
        dsn, admin, tenant, reason, model.name, descriptor
    )
    from agent_platform_api.content.configuration import ExactConfigurationReference
    from agent_platform_api.content.domain import digest
    from agent_platform_api.knowledge_engine.rc2_provisioning import ProvisioningPlan

    egress = ExactConfigurationReference(
        id=policy.id,
        revision=policy.revision,
        sha256=digest(policy.model_dump(mode="json")),
    )
    placeholder = build_installed(
        model, descriptor, processing, egress, engine_dest, provider_dest, "pending"
    )
    plan = ProvisioningPlan(
        incarnation_id=uuid4(),
        tenant_id=service["tenant_id"],
        provider_id=service["provider_id"],
        wire_model=placeholder.wire_model,
        broker_endpoint=BROKER_ORIGIN + "/v1",
        max_tokens=MAX_TOKENS,
    )
    plan.validate()
    broker_token = secrets.token_urlsafe(32)
    tenant_model = provision(ragflow, api_token, plan, broker_token, qualification)
    installed = build_installed(
        model, descriptor, processing, egress, engine_dest, provider_dest, tenant_model
    ).model_copy(
        update={
            "tenant_model_display": f"{placeholder.wire_model}@{plan.instance_name}@{PROVIDER_NAME}"
        }
    )
    plan_json = {
        "incarnation_id": str(plan.incarnation_id),
        "tenant_id": plan.tenant_id,
        "provider_id": plan.provider_id,
        "wire_model": plan.wire_model,
        "broker_endpoint": plan.broker_endpoint,
        "max_tokens": plan.max_tokens,
    }
    current, normal = build_facts(
        descriptor=descriptor,
        processing=processing,
        qualification=qualification,
        egress=egress,
        embedding_reference=installed.model.model,
        installed=installed,
        plan=plan_json,
        broker_token_sha256=hashlib.sha256(broker_token.encode()).hexdigest(),
    )
    current_sha = hashlib.sha256(current).hexdigest()
    normal_bytes = normal(current_sha)
    write_private(content_dir / "rc2-current-facts.json", current)
    write_private(content_dir / "normal-knowledge-facts.json", normal_bytes)
    update_profile(
        secrets_dir / "runtime-profile.json",
        content_dir,
        {
            "content.facts_file": current_sha,
            "content.normal_facts_file": hashlib.sha256(normal_bytes).hexdigest(),
        },
    )
    created += [
        f"ragflow_service_user {service['email']}",
        f"ragflow_provider_instance {plan.instance_name} (tenant model {tenant_model})",
        f"descriptor {descriptor.id} (dependency_digest {descriptor.dependency_digest[:12]}…)",
    ]
    write_private(
        content_dir / "enabled.json",
        json.dumps(
            {
                "admin": login,
                "model": model.name,
                "model_id": str(model.registry_id),
                "created": created,
                "at": datetime.now(UTC).isoformat(),
            }
        ).encode(),
    )
    return created


def run(arguments: argparse.Namespace, env: dict[str, str]) -> list[str]:
    import psycopg

    secrets_dir: Path = arguments.secrets_dir
    created: list[str] = []
    if getattr(arguments, "engine_only", False):
        return engine_phase(secrets_dir)
    if model_enabled(secrets_dir) and not arguments.rebuild:
        raise InitError("知识库已经启用。如需重建请使用 --rebuild。")
    with psycopg.connect(env["PLATFORM_ADMIN_DSN"]) as connection:
        admin, tenant = resolve_admin(connection, arguments.admin)
    if not engine_ready(secrets_dir):
        created += engine_phase(secrets_dir)
    return created + model_phase(
        env["PLATFORM_ADMIN_DSN"],
        secrets_dir,
        admin=admin,
        tenant=tenant,
        login=arguments.admin,
        model_key=arguments.embedding_model,
        reason=REASON.format(login=arguments.admin),
        rebuild=arguments.rebuild,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine-only", action="store_true")
    parser.add_argument("--admin")
    parser.add_argument("--embedding-model")
    parser.add_argument("--rebuild", action="store_true")
    parser.add_argument("--secrets-dir", type=Path, default=SECRETS_DIR)
    arguments = parser.parse_args(argv)
    if not arguments.engine_only and not (
        arguments.admin and arguments.embedding_model
    ):
        parser.error(
            "--admin 与 --embedding-model 必须同时给出（或使用 --engine-only）"
        )
    sys.path[:0] = [str(APP), str(APP / "apps" / "api")]
    try:
        created = run(arguments, dict(os.environ))
    except InitError as error:
        print(f"abp: {error}", file=sys.stderr)
        return 1
    print("已创建 / 记录：")
    for line in created:
        print(f"  - {line}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
