import hashlib
import json
from dataclasses import dataclass
from typing import Any
from uuid import UUID, uuid4

from pydantic import JsonValue

from agent_platform_api.authorization.domain import (
    PermissionDomain,
    ResourceFacts,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import (
    Blueprint,
    CapabilityActionBinding,
    CapabilityQueryBinding,
    DataField,
    SourceAuthority,
)
from agent_platform_api.capability.errors import CapabilityError
from agent_platform_api.capability.invocation import (
    InvocationCommand,
    InvocationConversationAction,
    InvocationPublicationTest,
    InvocationSession,
)
from agent_platform_api.capability.mapping import MappingService
from agent_platform_api.capability.runtime import CapabilityRuntime
from agent_platform_api.events.context import event_context
from agent_platform_api.runtime.domain import RuntimeValidationError
from agent_platform_api.runtime.fields import validate_fields
from agent_platform_api.runtime.queries import RuntimeQueries
from agent_platform_api.runtime.query_models import RuntimeSummary

from .authorization import BusinessCapabilityAuthorization
from .errors import PublicationError
from .publication import (
    BusinessPublicationService,
    EnterpriseField,
    EnterpriseQueryResult,
    EnterpriseRow,
    PublicationCandidate,
    QueryResult,
    validate_action_mapping,
    validate_query_mapping,
)
from .publication import QueryInput as QueryInput

ENTERPRISE_RESULT_MAX_BYTES = 20_000


@dataclass(frozen=True, slots=True)
class PendingEnterpriseQuery:
    """Phase-1 result: a queued ledger invocation plus everything phase 2 needs to map it."""

    invocation_id: UUID
    business_id: UUID
    binding: CapabilityQueryBinding
    fields: tuple[DataField, ...]


class BusinessCapabilityQueries:
    """Exact published queries, or independently authorized candidate tests, over S3 facts."""

    def __init__(
        self,
        publications: BusinessPublicationService,
        queries: RuntimeQueries,
        authority: BusinessCapabilityAuthorization,
    ) -> None:
        self.publications, self.queries, self.authority = publications, queries, authority
        self.capabilities: CapabilityRuntime | None = None

    def attach_capabilities(self, runtime: CapabilityRuntime) -> None:
        self.capabilities = runtime

    def begin_enterprise(
        self,
        publication_id: UUID,
        request: QueryInput,
        *,
        subject: Subject,
        trace_id: UUID,
        session: InvocationSession | None,
    ) -> PendingEnterpriseQuery:
        """Phase 1 for a published capability; runs in the caller's transaction."""
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace_id),
            self.publications.repository.transaction(),
        ):
            self.queries.require_human(subject)
            candidate = self.publications.resolve_available(publication_id)
            return self._begin_enterprise(candidate, request, subject, trace_id, session)

    def begin_enterprise_test(
        self,
        candidate_id: UUID,
        request: QueryInput,
        *,
        subject: Subject,
        trace_id: UUID,
        request_id: UUID,
    ) -> PendingEnterpriseQuery:
        """Phase 1 for a candidate test; same checks as `test_candidate`."""
        service = self.publications
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace_id),
            service.repository.transaction(),
        ):
            candidate = service.repository.candidate(candidate_id)
            mapping = candidate.mapping
            service.authority.require_platform(
                subject, "business_publication", "test", mapping.business_version_id, trace_id
            )
            version = service.modeling.version(mapping.business_id, mapping.business_version_id)
            service.require_frozen(version)
            if version.integrity_hash != candidate.business_hash:
                raise PublicationError("authoritative_dependencies_required")
            return self._begin_enterprise(
                candidate,
                request,
                subject,
                trace_id,
                None,
                InvocationPublicationTest(candidate_id=candidate_id, request_id=request_id),
            )

    def mapped_input(
        self,
        candidate: PublicationCandidate,
        binding: CapabilityQueryBinding | CapabilityActionBinding,
        blueprint: Blueprint,
        fields: dict[str, Any],
        subject: Subject,
        code: str,
    ) -> tuple[dict[str, JsonValue], tuple[Any, ...]]:
        """Validated model/user fields plus platform caller identity, mapped to the contract."""
        declared = {str(i) for i in candidate.declaration.input_fields}
        if not set(fields) <= declared:
            raise PublicationError(code)
        inputs = tuple(f for f in blueprint.fields if str(f.id) in declared)
        try:
            validate_fields(
                tuple(
                    f.model_copy(update={"source": SourceAuthority(kind="PlatformOwned")})
                    for f in inputs
                ),
                fields,
                required_ids=frozenset(str(f.id) for f in inputs if f.required),
            )
        except RuntimeValidationError as error:
            raise PublicationError(code) from error
        units = sorted(
            str(m.unit_id)
            for m in self.authority.directory.principal(subject).memberships
            if m.enabled and m.active
        )
        root: dict[str, JsonValue] = {
            "fields": dict(fields),
            "caller": {"user_id": str(subject.id), "organization_unit_ids": list(units)},
        }
        try:
            value = (
                MappingService().apply(binding.input_mapping, root) if binding.input_mapping else {}
            )
        except CapabilityError as error:
            raise PublicationError(code) from error
        classifications = tuple(
            dict.fromkeys(
                (binding.contract.classification, *(f.classification for f in inputs if f.id))
            )
        )
        return value, classifications

    def _begin_enterprise(
        self,
        candidate: PublicationCandidate,
        request: QueryInput,
        subject: Subject,
        trace_id: UUID,
        session: InvocationSession | None,
        test: InvocationPublicationTest | None = None,
    ) -> PendingEnterpriseQuery:
        mapping = candidate.mapping
        if (
            candidate.declaration.kind != "Query"
            or mapping.operation != "enterprise_query"
            or request.target_id is not None
            or request.after_id is not None
            or self.capabilities is None
        ):
            raise PublicationError("query_mapping_required")
        version = self.publications.modeling.version(
            mapping.business_id, mapping.business_version_id
        )
        validate_query_mapping(mapping, candidate.declaration, version.blueprint)
        runtime = version.blueprint.runtime_definition
        binding = next(
            q
            for q in (runtime.capability_queries or () if runtime else ())
            if q.declaration_id == candidate.declaration.id
        )
        self._authorize(candidate, subject, trace_id, owner=None)
        value, classifications = self.mapped_input(
            candidate,
            binding,
            version.blueprint,
            request.fields,
            subject,
            "enterprise_query_input_invalid",
        )
        key = (
            "agent-query:"
            + hashlib.sha256(
                f"{session.conversation_id}:{session.turn_id}:{session.tool_call_id}".encode()
            ).hexdigest()
            if session
            else f"query-test:{test.request_id}"
            if test
            else f"query-test:{uuid4()}"
        )
        command = InvocationCommand(
            capability=binding.capability,
            contract=binding.contract,
            business_id=mapping.business_id,
            business_version_id=mapping.business_version_id,
            deployment_id=self._deployment(mapping.business_id, mapping.business_version_id),
            origin="agent_session" if session else "publication_test",
            session=session,
            publication_test=test,
            service_identity_id=binding.service_identity_id,
            initiated_by=subject.id,
            trace_id=trace_id,
            idempotency_key=key,
            input=value,
            classifications=classifications,
        )
        invocation = self.capabilities.enqueue(command)
        return PendingEnterpriseQuery(
            invocation.id, mapping.business_id, binding, tuple(version.blueprint.fields)
        )

    def action_binding(
        self, candidate: PublicationCandidate, blueprint: Blueprint
    ) -> CapabilityActionBinding:
        runtime = blueprint.runtime_definition
        binding = next(
            (
                a
                for a in (runtime.capability_actions or () if runtime else ())
                if a.declaration_id == candidate.declaration.id
            ),
            None,
        )
        if binding is None:
            raise PublicationError("enterprise_action_binding_required")
        return binding

    def action_command(
        self,
        candidate: PublicationCandidate,
        fields: dict[str, Any],
        subject: Subject,
        trace_id: UUID,
        *,
        key: str,
        test: InvocationPublicationTest | None = None,
        conversation_action: InvocationConversationAction | None = None,
    ) -> InvocationCommand:
        """The ledger command for one enterprise Action write; the caller enqueues it."""
        mapping = candidate.mapping
        if candidate.declaration.kind != "Action" or mapping.operation != "enterprise_action":
            raise PublicationError("enterprise_action_binding_required")
        version = self.publications.modeling.version(
            mapping.business_id, mapping.business_version_id
        )
        binding = self.action_binding(candidate, version.blueprint)
        value, classifications = self.mapped_input(
            candidate,
            binding,
            version.blueprint,
            fields,
            subject,
            "enterprise_action_input_invalid",
        )
        return InvocationCommand(
            capability=binding.capability,
            contract=binding.contract,
            business_id=mapping.business_id,
            business_version_id=mapping.business_version_id,
            deployment_id=self._deployment(mapping.business_id, mapping.business_version_id),
            origin="publication_test" if test else "conversation_action",
            publication_test=test,
            conversation_action=conversation_action,
            service_identity_id=binding.service_identity_id,
            initiated_by=subject.id,
            trace_id=trace_id,
            idempotency_key=key,
            input=value,
            classifications=classifications,
        )

    def begin_action_test(
        self,
        candidate_id: UUID,
        fields: dict[str, Any],
        *,
        subject: Subject,
        trace_id: UUID,
        request_id: UUID,
    ) -> UUID:
        """Phase 1 of a candidate test that really writes once to the external TEST system."""
        service = self.publications
        if self.capabilities is None:
            raise PublicationError("enterprise_action_binding_required")
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace_id),
            service.repository.transaction(),
        ):
            candidate = service.repository.candidate(candidate_id)
            mapping = candidate.mapping
            service.authority.require_platform(
                subject, "business_publication", "test", mapping.business_version_id, trace_id
            )
            version = service.modeling.version(mapping.business_id, mapping.business_version_id)
            service.require_frozen(version)
            if version.integrity_hash != candidate.business_hash:
                raise PublicationError("authoritative_dependencies_required")
            validate_action_mapping(mapping, candidate.declaration, version.blueprint)
            self._authorize(candidate, subject, trace_id, owner=None)
            command = self.action_command(
                candidate,
                fields,
                subject,
                trace_id,
                key=f"action-test:{request_id}",
                test=InvocationPublicationTest(candidate_id=candidate_id, request_id=request_id),
            )
            return self.capabilities.enqueue(command).id

    def pending_for_candidate(
        self, invocation_id: UUID, candidate: PublicationCandidate
    ) -> PendingEnterpriseQuery:
        mapping = candidate.mapping
        version = self.publications.modeling.version(
            mapping.business_id, mapping.business_version_id
        )
        runtime = version.blueprint.runtime_definition
        binding = next(
            q
            for q in (runtime.capability_queries or () if runtime else ())
            if q.declaration_id == candidate.declaration.id
        )
        return PendingEnterpriseQuery(
            invocation_id, mapping.business_id, binding, tuple(version.blueprint.fields)
        )

    def authorize_enterprise(
        self, candidate: PublicationCandidate, subject: Subject, trace_id: UUID
    ) -> None:
        self._authorize(candidate, subject, trace_id, owner=None)

    def enterprise_parameters(self, candidate: PublicationCandidate) -> dict[str, JsonValue]:
        """Tool JSON schema from model-supplied inputs only; caller identity is never one."""
        mapping = candidate.mapping
        version = self.publications.modeling.version(
            mapping.business_id, mapping.business_version_id
        )
        runtime = version.blueprint.runtime_definition
        binding: CapabilityQueryBinding | CapabilityActionBinding = next(
            b
            for b in (
                *((runtime.capability_queries or ()) if runtime else ()),
                *((runtime.capability_actions or ()) if runtime else ()),
            )
            if b.declaration_id == candidate.declaration.id
        )
        mapped = {
            m.source[1]
            for m in (binding.input_mapping.fields if binding.input_mapping else ())
            if m.source[0] == "fields"
        }
        properties: dict[str, JsonValue] = {}
        required: list[JsonValue] = []
        for field in version.blueprint.fields:
            if str(field.id) not in mapped or field.field_type == "file":
                continue
            schema: dict[str, JsonValue] = {
                "type": {
                    "integer": "integer",
                    "decimal": "number",
                    "boolean": "boolean",
                }.get(field.field_type, "string"),
                "description": field.name,
            }
            validation = field.validation
            if schema["type"] == "string" and validation.max_length is not None:
                schema["maxLength"] = validation.max_length
            if field.field_type == "choice" and validation.choices:
                schema["enum"] = list(validation.choices)
            properties[str(field.id)] = schema
            if field.required:
                required.append(str(field.id))
        return {
            "type": "object",
            "properties": properties,
            "required": required,
            "additionalProperties": False,
        }

    def _deployment(self, business_id: UUID, version_id: UUID) -> UUID:
        """Trusted read of the version's newest ready TEST deployment; no caller filter."""
        runtime = self.queries.human.runtime
        ready: list[Any] = []
        after: UUID | None = None
        for _ in range(5):
            rows = runtime.list_deployments(business_id=business_id, after_id=after)
            ready.extend(
                d
                for d in rows
                if d.version_id == version_id
                and d.environment == "TEST"
                and d.definition_id is not None
            )
            if len(rows) < 100:
                break
            after = rows[-1].id
        if not ready:
            raise PublicationError("enterprise_query_deployment_unavailable")
        newest = max(ready, key=lambda d: (d.created_at, str(d.id)))
        deployment_id: UUID = newest.id
        return deployment_id

    def complete_enterprise(self, pending: PendingEnterpriseQuery) -> EnterpriseQueryResult:
        """Phase 2: dispatch outside every caller transaction, then map the verified output."""
        if self.capabilities is None:
            raise PublicationError("query_mapping_required")
        try:
            invocation = self.capabilities.dispatch(pending.invocation_id)
        except (CapabilityError, AccessDeniedError) as error:
            raise PublicationError("enterprise_query_denied") from error
        if invocation.state == "result_unknown":
            raise PublicationError("enterprise_query_result_unknown")
        if invocation.state != "verified":
            raise PublicationError("enterprise_query_failed")
        return self._map_enterprise(pending, invocation.output)

    @staticmethod
    def _map_enterprise(
        pending: PendingEnterpriseQuery, output: dict[str, JsonValue]
    ) -> EnterpriseQueryResult:
        binding = pending.binding
        known = {str(f.id): f for f in pending.fields}

        def record(mapping: object, value: JsonValue) -> tuple[EnterpriseField, ...]:
            projected = MappingService().apply(mapping, value)  # type: ignore[arg-type]
            defs = tuple(known[target] for target in projected)
            try:
                validate_fields(
                    tuple(
                        f.model_copy(update={"source": SourceAuthority(kind="PlatformOwned")})
                        for f in defs
                    ),
                    projected,  # type: ignore[arg-type]
                )
            except RuntimeValidationError as error:
                raise PublicationError("enterprise_query_result_invalid") from error
            return tuple(
                EnterpriseField(id=f.id, label=f.name, value=projected[str(f.id)])  # type: ignore[arg-type]
                for f in defs
            )

        try:
            if binding.rows is None:
                assert binding.result_mapping is not None
                single = EnterpriseQueryResult(
                    fields=record(binding.result_mapping, output),
                    invocation_id=pending.invocation_id,
                )
                if len(single.model_dump_json().encode()) > ENTERPRISE_RESULT_MAX_BYTES:
                    raise PublicationError("enterprise_query_result_too_large")
                return single
            current: JsonValue = output
            for part in binding.rows.source:
                if isinstance(part, str) and isinstance(current, dict) and part in current:
                    current = current[part]
                elif isinstance(part, int) and isinstance(current, list) and part < len(current):
                    current = current[part]
                else:
                    raise PublicationError("enterprise_query_result_invalid")
            if not isinstance(current, list):
                raise PublicationError("enterprise_query_result_invalid")
            items = current[: binding.rows.max_rows]
            rows = [EnterpriseRow(fields=record(binding.rows.item_mapping, item)) for item in items]
        except CapabilityError as error:
            raise PublicationError("enterprise_query_result_invalid") from error
        truncated = len(current) > len(items)
        while rows and _size(rows) > ENTERPRISE_RESULT_MAX_BYTES:
            rows.pop()
            truncated = True
        return EnterpriseQueryResult(
            rows=tuple(rows), truncated=truncated, invocation_id=pending.invocation_id
        )

    def query(
        self, publication_id: UUID, request: QueryInput, *, subject: Subject, trace_id: UUID
    ) -> QueryResult:
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace_id),
            self.publications.repository.transaction(),
        ):
            self.queries.require_human(subject)
            candidate = self.publications.resolve_available(publication_id)
            return self._execute(candidate, request, subject, trace_id)

    def test_candidate(
        self, candidate_id: UUID, request: QueryInput, *, subject: Subject, trace_id: UUID
    ) -> QueryResult:
        service = self.publications
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace_id),
            service.repository.transaction(),
        ):
            candidate = service.repository.candidate(candidate_id)
            mapping = candidate.mapping
            service.authority.require_platform(
                subject, "business_publication", "test", mapping.business_version_id, trace_id
            )
            version = service.modeling.version(mapping.business_id, mapping.business_version_id)
            service.require_frozen(version)
            if version.integrity_hash != candidate.business_hash:
                raise PublicationError("authoritative_dependencies_required")
            return self._execute(candidate, request, subject, trace_id)

    def _execute(
        self, candidate: PublicationCandidate, request: QueryInput, subject: Subject, trace_id: UUID
    ) -> QueryResult:
        mapping = candidate.mapping
        if candidate.declaration.kind != "Query" or mapping.operation not in (
            "instances",
            "instance",
            "task",
        ):
            raise PublicationError("query_mapping_required")
        version = self.publications.modeling.version(
            mapping.business_id, mapping.business_version_id
        )
        validate_query_mapping(mapping, candidate.declaration, version.blueprint)
        if mapping.operation == "instances":
            if request.target_id is not None:
                raise PublicationError("query_target_mismatch")
            self._authorize(candidate, subject, trace_id, owner=None)
            page = self.queries.instances(
                subject, business_id=mapping.business_id, after_id=request.after_id
            )
            return page.model_copy(
                update={
                    "items": tuple(
                        item
                        for item in page.items
                        if item.version_id == mapping.business_version_id
                    )
                }
            )
        if request.target_id is None or request.after_id is not None:
            raise PublicationError("query_target_mismatch")
        human = self.queries.human
        if mapping.operation == "task":
            task = human.tasks.task(request.target_id)
            instance = human.runtime.instance(task.instance_id)
            if task.node_id != mapping.node_id:
                raise PublicationError("query_target_mismatch")
            owners = [
                p.user_id
                for p in task.participants
                if p.placement == "original" and p.state not in ("completed", "closed")
            ]
            owner = Subject(owners[0], SubjectKind.HUMAN) if len(owners) == 1 else None
        else:
            instance = human.runtime.instance(request.target_id)
            owner = Subject(instance.applicant_id, SubjectKind.HUMAN)
        if (instance.business_id, instance.version_id) != (
            mapping.business_id,
            mapping.business_version_id,
        ):
            raise PublicationError("query_target_mismatch")
        self._authorize(candidate, subject, trace_id, owner=owner)
        if mapping.operation == "task":
            interaction = self.queries.interaction(request.target_id, subject)
            return interaction.model_copy(
                update={
                    "summary": _declared_summary(interaction.summary, candidate),
                    # free text of another handler is not a declared output
                    "returned": None,
                    "fields": tuple(
                        field
                        for field in interaction.fields
                        if field.id in candidate.declaration.output_fields
                    )
                }
            )
        detail = self.queries.instance_detail(request.target_id, subject)
        return detail.model_copy(
            update={
                "summary": _declared_summary(detail.summary, candidate),
                "fields": tuple(
                    field
                    for field in detail.fields
                    if field.id in candidate.declaration.output_fields
                )
            }
        )

    def _authorize(
        self,
        candidate: PublicationCandidate,
        subject: Subject,
        trace_id: UUID,
        *,
        owner: Subject | None,
    ) -> None:
        mapping = candidate.mapping
        self.authority.require(
            subject,
            candidate.declaration,
            ResourceFacts(
                "business_capability",
                PermissionDomain.BUSINESS,
                candidate.declaration.id,
                environment="TEST",
                business_id=mapping.business_id,
                business_version_id=mapping.business_version_id,
                owner=owner,
            ),
            trace_id,
        )


def _declared_summary(
    summary: RuntimeSummary, candidate: PublicationCandidate
) -> RuntimeSummary:
    """A capability returns only its declared output fields, the summary values included."""
    declared = set(candidate.declaration.output_fields)
    items = tuple(item for item in summary.summary_items or () if item.id in declared)
    return summary.model_copy(update={"summary_items": items or None})


def _size(rows: list[EnterpriseRow]) -> int:
    return len(json.dumps([r.model_dump(mode="json") for r in rows]).encode())
