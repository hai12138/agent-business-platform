import logging
from datetime import UTC, datetime, timedelta
from ipaddress import ip_address
from typing import Any
from urllib.parse import urlsplit
from uuid import NAMESPACE_URL, UUID, uuid5

from psycopg.types.json import Jsonb

from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.domain import (
    AuthorizationContext,
    PermissionDomain,
    ResourceFacts,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.authorization.tenancy import (
    TenantView,
    current_view,
    tenant_view,
)
from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.capability.egress import EgressPolicy
from agent_platform_api.capability.egress_application import EgressApplication
from agent_platform_api.events.context import event_context
from agent_platform_api.model_governance.domain import (
    MetadataError,
    MetadataRecord,
    ModelConfiguration,
)
from agent_platform_api.persistence.connection import platform_connection
from agent_platform_api.persistence.egress_repository import PostgresEgressRepository
from agent_platform_api.persistence.model_approval_repository import (
    PostgresModelApprovalRepository,
)
from agent_platform_api.persistence.model_governance_repository import (
    PostgresModelGovernanceRepository,
)
from agent_platform_api.persistence.platform_owner import OwnerTenantError, platform_owner_tenant
from agent_platform_api.provider_boundary import (
    model_address_allowed,
    model_destination_location,
    model_scheme_allowed,
    openai_compatible_endpoint,
)
from agent_platform_api.provider_execution.location import effective_location, endpoint_problem
from agent_platform_api.provider_execution.readiness import approval_protocol

from .domain import (
    APPROVAL_PURPOSES,
    ApprovalError,
    ApprovalStatus,
    ModelApprovalItem,
    ModelPricing,
    RevokeModelApproval,
    SaveModelApproval,
)

logger = logging.getLogger(__name__)
AUTO_APPROVAL_DAYS = 36500
AUTO_APPROVAL_REASON = "保存模型配置时自动批准"


def _resolve_addresses(host: str, port: int, *, local: bool) -> tuple[str, ...]:
    import socket

    try:
        answers = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError:
        return ()
    found = set()
    for row in answers:
        try:
            address = ip_address(row[4][0])
        except ValueError:
            continue
        if model_address_allowed(str(address), "local" if local else "cloud"):
            found.add(str(address))
    return tuple(sorted(found))


def _endpoint_parts(endpoint: str) -> tuple[str, str, int] | None:
    try:
        parts = urlsplit(endpoint)
    except ValueError:
        return None
    if parts.scheme not in ("https", "http") or not parts.hostname:
        return None
    if parts.username is not None or parts.password is not None:
        return None
    if parts.query or parts.fragment:
        return None
    try:
        port = parts.port or (443 if parts.scheme == "https" else 80)
    except ValueError:
        return None
    return parts.scheme, parts.hostname, port


class ModelApprovalService:
    """Human-approved provider usage; no provider call is made here."""

    def __init__(
        self,
        repository: PostgresModelApprovalRepository,
        governance: PostgresModelGovernanceRepository,
        access: AccessApplication,
        egress: PostgresEgressRepository,
    ) -> None:
        self.repository, self.governance, self.access = repository, governance, access
        self.egress = egress
        self.egress_app = EgressApplication(access, egress)

    def _require(
        self,
        subject: Subject,
        resource: str,
        action: str,
        identity: UUID | None,
        trace: UUID,
    ) -> None:
        snapshot = self.access.repository.policy_snapshot()
        if subject.kind != SubjectKind.HUMAN or not snapshot.initialized:
            raise AccessDeniedError()
        decision = self.access.authorization.authorize(
            AuthorizationContext(
                self.access.directory.principal(subject),
                action,
                ResourceFacts(resource, PermissionDomain.PLATFORM, identity, environment="TEST"),
            ),
            snapshot.policies,
            policy_version=snapshot.version,
            trace_id=str(trace),
        )
        self.access.repository.append_audit(decision)
        if not decision.allowed:
            raise AccessDeniedError(decision)

    def _registry(self, registry_id: UUID, subject: Subject, trace: UUID) -> MetadataRecord:
        self._require(subject, "model_registry", "read", registry_id, trace)
        try:
            return self.governance.get("registry", registry_id)
        except MetadataError as error:
            raise ApprovalError("model_approval_not_found") from error

    def _resolved(
        self, endpoint: str, location: str | None = None, plaintext_public: bool = False
    ) -> tuple[str, ...]:
        parts = _endpoint_parts(endpoint)
        if parts is None:
            return ()
        scheme, host, port = parts
        # The location follows from where the address resolves; `location` is only a fallback while
        # the address cannot be resolved (then nothing is approved anyway).
        derived = effective_location(
            endpoint, location or ("local" if scheme == "http" else "cloud")
        )
        if not model_scheme_allowed(scheme, derived, plaintext_public):
            return ()
        return _resolve_addresses(host, port, local=derived == "local")

    def _status(
        self,
        row: dict[str, Any] | None,
        registry_revision: int,
        registry_disabled: bool,
    ) -> ApprovalStatus:
        if row is None:
            return "none"
        if row["revoked"]:
            return "revoked"
        if registry_disabled or int(row["registry_revision"]) != registry_revision:
            return "stale"
        if row["valid_until"] <= datetime.now(UTC):
            return "expired"
        return "active"

    def _approver_current(self, registry_id: UUID, approved_by: Any, trace: UUID) -> bool:
        """True while the approval approver may still use the credential (3b-3b).

        The approval stays immutable history; this derives the current
        `model_credential/use` decision for its approver so Agent intent and the
        status card can fail closed when that authority is lost.
        """
        try:
            subject = Subject(UUID(str(approved_by)), SubjectKind.HUMAN)
        except (TypeError, ValueError):
            return False
        snapshot = self.access.repository.policy_snapshot()
        if not snapshot.initialized:
            return False
        decision = self.access.authorization.authorize(
            AuthorizationContext(
                self.access.directory.principal(subject),
                "use",
                ResourceFacts(
                    "model_credential",
                    PermissionDomain.PLATFORM,
                    registry_id,
                    environment="TEST",
                ),
            ),
            snapshot.policies,
            policy_version=snapshot.version,
            trace_id=str(trace),
        )
        self.access.repository.append_audit(decision)
        return decision.allowed

    def _item(
        self,
        registry_id: UUID,
        row: dict[str, Any] | None,
        record: MetadataRecord,
        resolved: tuple[str, ...],
        trace: UUID,
    ) -> ModelApprovalItem:
        revision = int(record.revision)
        status = self._status(row, revision, bool(record.disabled)) if row is not None else "none"
        if (
            status == "active"
            and row is not None
            and not self._approver_current(registry_id, row["approved_by"], trace)
        ):
            status = "reapproval_required"
        if (
            status == "active"
            and row is not None
            and isinstance(record.configuration, ModelConfiguration)
            and approval_protocol(record.configuration) != row["protocol"]
        ):
            status = "reapproval_required"
        if row is None:
            return ModelApprovalItem(
                registry_id=registry_id,
                registry_revision=revision,
                revision=0,
                status=status,
                resolved_addresses=resolved,
            )
        return ModelApprovalItem(
            registry_id=registry_id,
            registry_revision=revision,
            revision=int(row["revision"]),
            status=status,
            protocol=row["protocol"],
            endpoint=row["endpoint"],
            allowed_addresses=tuple(row["allowed_addresses"]),
            resolved_addresses=resolved,
            currency=row["currency"],
            input_minor_units_per_million=int(row["input_minor_units_per_million"]),
            output_minor_units_per_million=(
                int(row["output_minor_units_per_million"])
                if row["output_minor_units_per_million"] is not None
                else None
            ),
            price_reference=ResourceReference.model_validate(row["price_reference"]),
            valid_until=row["valid_until"],
            purposes=tuple(row["purposes"]),
            destination_id=UUID(str(row["destination_id"])),
            approved_by=UUID(str(row["approved_by"])),
            approved_at=row["approved_at"],
            reason=row["reason"],
            revoked=bool(row["revoked"]),
        )

    def get(self, registry_id: UUID, subject: Subject, trace: UUID) -> ModelApprovalItem:
        record = self._registry(registry_id, subject, trace)
        row = self.repository.get(registry_id)
        endpoint = row["endpoint"] if row is not None else self._endpoint(record)
        resolved = (
            self._resolved(endpoint, self._location(record), self._plaintext(record))
            if endpoint
            else ()
        )
        item = self._item(registry_id, row, record, resolved, trace)
        if item.status == "active":
            return item
        try:
            code, detail = self._preflight(registry_id, record, subject, trace)
        except Exception:
            return item
        return item.model_copy(update={"blocked_reason": code, "blocked_detail": detail})

    def resolve(self, registry_id: UUID, subject: Subject, trace: UUID) -> tuple[str, ...]:
        record = self._registry(registry_id, subject, trace)
        endpoint = self._endpoint(record)
        if endpoint is None:
            raise ApprovalError("model_approval_protocol_unsupported")
        resolved = self._resolved(endpoint, self._location(record), self._plaintext(record))
        if not resolved:
            raise ApprovalError("model_approval_addresses_changed")
        return resolved

    @staticmethod
    def _plaintext(record: MetadataRecord) -> bool:
        return bool(getattr(record.configuration, "allow_plaintext_public_http", False))

    @staticmethod
    def _location(record: MetadataRecord) -> str | None:
        location = getattr(record.configuration, "location", None)
        return str(location) if location else None

    def _endpoint(self, record: MetadataRecord) -> str | None:
        config = record.configuration
        return config.endpoint if isinstance(config, ModelConfiguration) else None

    def _platform_allow(self) -> EgressPolicy:
        policies = self.egress.policies()
        found = tuple(
            policy
            for policy in policies
            if policy.scope == "platform"
            and policy.environment == "TEST"
            and policy.effect == "allow"
            and policy.enabled
        )
        if len(found) != 1:
            raise ApprovalError("model_approval_egress_unavailable")
        return found[0]

    def _create_platform_allow(self, destination: UUID, subject: Subject, trace: UUID) -> None:
        """First approval on an installation without a platform egress policy.

        Uses the id the knowledge setup uses for its policy, so there is only ever one platform
        allow policy and the knowledge setup adds its own destinations to it."""
        from tools.deploy.init_content import ident

        policy_id = ident("policy", "knowledge")
        self._require(subject, "data_egress_policy", "update", None, trace)
        view = current_view()
        with tenant_view(
            TenantView(
                allowed=view.allowed if view is not None else None,
                selected=self._policy_tenant(),
            )
        ):
            self._save_platform_allow(policy_id, destination, subject, trace)

    def _policy_tenant(self) -> UUID:
        """Owner of the platform egress policy: the platform-wide owner tenant, not the caller's."""
        try:
            with platform_connection(self.repository.dsn) as connection:
                return platform_owner_tenant(connection)
        except OwnerTenantError:
            raise ApprovalError("approval_tenant_undetermined") from None

    def _save_platform_allow(
        self, policy_id: UUID, destination: UUID, subject: Subject, trace: UUID
    ) -> None:
        self.egress.save(
            EgressPolicy(
                id=policy_id,
                revision=1,
                scope="platform",
                environment="TEST",
                destinations=(destination,),
                classifications=("Public", "Internal"),
            ),
            expected=None,
            actor_id=subject.id,
            trace_id=trace,
        )

    def _ensure_egress(
        self,
        destination: UUID,
        subject: Subject,
        trace: UUID,
    ) -> None:
        if not any(
            policy.scope == "platform" and policy.environment == "TEST"
            for policy in self.egress.policies()
        ):
            self._create_platform_allow(destination, subject, trace)
            return
        policy = self._platform_allow()
        self._require(subject, "data_egress_policy", "update", policy.id, trace)
        if destination in policy.destinations:
            return
        updated = policy.model_copy(
            update={
                "destinations": tuple(sorted({*policy.destinations, destination})),
                "revision": policy.revision + 1,
            }
        )
        self.egress_app.save(policy.id, updated, policy.revision)

    def save(
        self,
        registry_id: UUID,
        body: SaveModelApproval,
        subject: Subject,
        trace: UUID,
    ) -> ModelApprovalItem:
        expected = body.expected_revision if body.expected_revision is not None else 0
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace),
            self.repository.transaction(),
        ):
            record = self._registry(registry_id, subject, trace)
            self._require(subject, "model_registry", "update", registry_id, trace)
            config = record.configuration
            if record.disabled or not isinstance(config, ModelConfiguration):
                raise ApprovalError("model_approval_unavailable")
            protocol = approval_protocol(config)
            if protocol is None:
                raise ApprovalError("model_approval_protocol_unsupported")
            now = datetime.now(UTC)
            if body.valid_until <= now:
                raise ApprovalError("model_approval_invalid")
            for address in body.allowed_addresses:
                try:
                    parsed = ip_address(address)
                except ValueError:
                    raise ApprovalError("model_approval_invalid") from None
                if str(parsed) != address or parsed.is_multicast:
                    raise ApprovalError("model_approval_invalid")
            is_chat = config.type in ("Chat", "Vision")
            if is_chat and body.output_minor_units_per_million is None:
                raise ApprovalError("model_approval_invalid")
            if not is_chat and body.output_minor_units_per_million is not None:
                raise ApprovalError("model_approval_invalid")
            resolved = self._resolved(
                config.endpoint, config.location, config.allow_plaintext_public_http
            )
            if not resolved:
                raise ApprovalError("model_approval_addresses_changed")
            # A cloud destination rotates (CDN); only a local one must resolve to what is approved.
            if model_destination_location(
                urlsplit(config.endpoint).scheme,
                body.allowed_addresses,
                config.allow_plaintext_public_http,
            ) != "cloud" and not set(body.allowed_addresses) <= set(resolved):
                raise ApprovalError("model_approval_addresses_changed")
            parts = _endpoint_parts(config.endpoint)
            assert parts is not None
            scheme, host, port = parts
            destination_key = f"model-destination:{scheme}://{host}:{port}"
            existing = self.repository.get(registry_id)
            if existing is not None and _endpoint_parts(existing["endpoint"]) == (
                scheme,
                host,
                port,
            ):
                destination_id = UUID(str(existing["destination_id"]))
            else:
                destination_id = uuid5(NAMESPACE_URL, destination_key)
            fields = {
                "registry_id": registry_id,
                "registry_revision": int(record.revision),
                "protocol": protocol,
                "endpoint": config.endpoint,
                "allowed_addresses": list(body.allowed_addresses),
                "currency": body.currency,
                "input_minor_units_per_million": body.input_minor_units_per_million,
                "output_minor_units_per_million": body.output_minor_units_per_million,
                "price_reference": Jsonb(body.price_reference.model_dump(mode="json")),
                "valid_until": body.valid_until,
                "purposes": list(body.purposes),
                "destination_id": destination_id,
                "approved_by": subject.id,
                "approved_at": now,
                "reason": body.reason.strip(),
                "revoked": False,
            }
            self.repository.put(fields, expected=expected, actor=subject.id, trace=trace)
            self._ensure_egress(destination_id, subject, trace)
            row = self.repository.get(registry_id)
            assert row is not None
        return self._item(registry_id, row, record, resolved, trace)

    def _preflight(
        self, registry_id: UUID, record: MetadataRecord, subject: Subject, trace: UUID
    ) -> tuple[str | None, str | None]:
        """(blocked reason code, detail) or (None, None). Writes nothing but access audit rows."""
        config = record.configuration
        if isinstance(config, ModelConfiguration):
            problem = (
                endpoint_problem(config.endpoint, config.allow_plaintext_public_http)
                if openai_compatible_endpoint(config.endpoint)
                else None
            )
            if problem is not None and problem.code != "endpoint_unresolvable":
                return problem.code, problem.host or None
        if not isinstance(config, ModelConfiguration) or approval_protocol(config) is None:
            return "approval_protocol_unsupported", None
        if record.disabled:
            return None, None
        if not self._resolved(config.endpoint, config.location, config.allow_plaintext_public_http):
            host = (urlsplit(config.endpoint).hostname or config.endpoint)[:120]
            return "approval_address_unresolved", host
        policies = [
            policy
            for policy in self.egress.policies()
            if policy.scope == "platform" and policy.environment == "TEST"
        ]
        try:
            self._require(subject, "model_registry", "update", registry_id, trace)
            if not policies:
                self._require(subject, "data_egress_policy", "update", None, trace)
                with platform_connection(self.repository.dsn) as connection:
                    row = connection.execute(
                        "SELECT 1 FROM platform_organization.organizations "
                        "WHERE status='enabled' LIMIT 1"
                    ).fetchone()
                if row is None:
                    return "approval_tenant_undetermined", None
                return None, None
            allowed = [p for p in policies if p.effect == "allow" and p.enabled]
            if len(allowed) != 1:
                return "approval_egress_conflict", None
            self._require(subject, "data_egress_policy", "update", allowed[0].id, trace)
        except AccessDeniedError:
            return "approval_permission_missing", None
        return None, None

    def ensure_saved(
        self,
        registry_id: UUID,
        subject: Subject,
        trace: UUID,
        pricing: ModelPricing | None = None,
    ) -> ModelApprovalItem | None:
        """Saving a model is its approval: record one for the current revision unless one is active.

        Returns None (never raises) when nothing could be approved: no resolvable address, a
        protocol without approval support, or an actor without approval permission. The model
        itself stays saved."""
        try:
            with self.repository.attempt():
                record = self._registry(registry_id, subject, trace)
                config = record.configuration
                if record.disabled or not isinstance(config, ModelConfiguration):
                    return None
                row = self.repository.get(registry_id)
                revision = int(record.revision)
                resolved = self._resolved(
                    config.endpoint, config.location, config.allow_plaintext_public_http
                )
                if pricing is None and row is not None:
                    current = self._item(registry_id, row, record, resolved, trace)
                    if current.status == "active":
                        return current
                code, _detail = self._preflight(registry_id, record, subject, trace)
                if code is not None:
                    logger.warning("automatic model approval skipped: %s", code)
                    return None
                if not resolved:
                    return None
                previous = ResourceReference.model_validate(row["price_reference"]) if row else None
                if pricing is not None:
                    currency = pricing.currency
                    input_price = pricing.input_minor_units_per_million
                    output_price = pricing.output_minor_units_per_million
                    reference = pricing.price_reference or previous
                elif row is not None:
                    currency = str(row["currency"])
                    input_price = int(row["input_minor_units_per_million"])
                    output_price = (
                        int(row["output_minor_units_per_million"])
                        if row["output_minor_units_per_million"] is not None
                        else None
                    )
                    reference = previous
                else:
                    currency, input_price, output_price, reference = "CNY", 0, None, None
                if config.type in ("Chat", "Vision"):
                    output_price = output_price if output_price is not None else 0
                else:
                    output_price = None
                if reference is None:
                    reference = ResourceReference(
                        resource_id=uuid5(NAMESPACE_URL, f"model-price/{registry_id}"),
                        version=f"r{revision}",
                    )
                body = SaveModelApproval(
                    expected_revision=int(row["revision"]) if row is not None else 0,
                    allowed_addresses=resolved,
                    currency=currency,
                    input_minor_units_per_million=input_price,
                    output_minor_units_per_million=output_price,
                    price_reference=reference,
                    valid_until=datetime.now(UTC) + timedelta(days=AUTO_APPROVAL_DAYS),
                    purposes=APPROVAL_PURPOSES,
                    reason=AUTO_APPROVAL_REASON,
                )
                return self.save(registry_id, body, subject, trace)
        except Exception:
            logger.exception("automatic model approval was not recorded (approval_failed)")
            return None

    def revoke(
        self,
        registry_id: UUID,
        body: RevokeModelApproval,
        subject: Subject,
        trace: UUID,
    ) -> ModelApprovalItem:
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace),
            self.repository.transaction(),
        ):
            record = self._registry(registry_id, subject, trace)
            self._require(subject, "model_registry", "update", registry_id, trace)
            row = self.repository.get(registry_id)
            if row is None:
                raise ApprovalError("model_approval_not_found")
            if int(row["revision"]) != body.expected_revision:
                raise ApprovalError("model_approval_revision_conflict")
            fields = {
                "registry_id": registry_id,
                "registry_revision": int(row["registry_revision"]),
                "protocol": row["protocol"],
                "endpoint": row["endpoint"],
                "allowed_addresses": list(row["allowed_addresses"]),
                "currency": row["currency"],
                "input_minor_units_per_million": int(row["input_minor_units_per_million"]),
                "output_minor_units_per_million": (
                    int(row["output_minor_units_per_million"])
                    if row["output_minor_units_per_million"] is not None
                    else None
                ),
                "price_reference": Jsonb(row["price_reference"]),
                "valid_until": row["valid_until"],
                "purposes": list(row["purposes"]),
                "destination_id": UUID(str(row["destination_id"])),
                "approved_by": UUID(str(row["approved_by"])),
                "approved_at": row["approved_at"],
                "reason": body.reason.strip(),
                "revoked": True,
            }
            self.repository.put(
                fields, expected=body.expected_revision, actor=subject.id, trace=trace
            )
            updated = self.repository.get(registry_id)
            assert updated is not None
        return self._item(
            registry_id,
            updated,
            record,
            self._resolved(updated["endpoint"], self._location(record), self._plaintext(record)),
            trace,
        )
