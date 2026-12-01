"""Who may see which process data of a Business: one function shared by every analytics path.

Reuses the C1 semantics: all-tenant administrators see everything; configured version-pinned data
access rules (widest wins, same subject matching as runtime) widen the default; the default for a
member of the business tenant is "instances they take part in, fields of nodes they handled"."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import TypeAdapter

from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.domain import PrincipalFacts, Subject
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import Subject as SubjectModel
from agent_platform_api.runtime.assignment import subject_matches

Instances = Literal["all", "participant", "none"]
Fields = Literal["all_nodes", "own_nodes"]
_SUBJECT: TypeAdapter[Any] = TypeAdapter(SubjectModel)


@dataclass(frozen=True)
class VersionScope:
    version_id: UUID
    instances: Instances
    fields: Fields


@dataclass(frozen=True)
class ProcessScope:
    business_id: UUID
    tenant_id: UUID
    subject_id: UUID
    administrator: bool
    versions: tuple[VersionScope, ...]

    @property
    def sees_all_fields(self) -> bool:
        return all(v.fields == "all_nodes" for v in self.versions if v.instances != "none")

    @property
    def sees_any(self) -> bool:
        return any(v.instances != "none" for v in self.versions)


def _wider_instances(left: Instances, right: Instances) -> Instances:
    order = {"none": 0, "participant": 1, "all": 2}
    return left if order[left] >= order[right] else right


class ProcessScopeResolver:
    def __init__(
        self,
        access: AccessApplication,
        versions: Callable[[UUID], tuple[UUID, ...]],
        business_tenant: Callable[[UUID], UUID | None],
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._access, self._versions, self._tenant = access, versions, business_tenant
        self._clock = clock or (lambda: datetime.now(UTC))

    def resolve(self, subject: Subject, business_id: UUID) -> ProcessScope:
        """Raise AccessDeniedError unless the caller is in the business tenant or holds all."""
        principal, everything = self._access.tenant_principal(subject)
        tenant = self._tenant(business_id)
        if tenant is None:
            raise AccessDeniedError()
        if not everything and tenant not in principal.tenant_ids:
            raise AccessDeniedError()
        versions = self._versions(business_id)
        if everything:
            return ProcessScope(
                business_id,
                tenant,
                subject.id,
                True,
                tuple(VersionScope(v, "all", "all_nodes") for v in versions),
            )
        rows = self._access.repository.subject_policies(business_id)
        return ProcessScope(
            business_id,
            tenant,
            subject.id,
            False,
            tuple(self._version_scope(principal, rows, v) for v in versions),
        )

    def _version_scope(
        self, principal: PrincipalFacts, rows: tuple[dict[str, Any], ...], version: UUID
    ) -> VersionScope:
        now = self._clock()
        instances: Instances = "participant"
        fields: Fields = "own_nodes"
        for row in rows:
            if (
                row["action"] != "read"
                or row["resource_type"] != "business_resource"
                or row["effect"] != "allow"
                or row.get("business_version_id") not in (None, version)
                or row["data_scope"] not in ("all", "instance_participant")
            ):
                continue
            if not subject_matches(principal, _SUBJECT.validate_python(row["subject"]), now, None):
                continue
            if row["data_scope"] == "all":
                instances = _wider_instances(instances, "all")
            if row.get("field_scope") == "all_nodes":
                fields = "all_nodes"
        return VersionScope(version, instances, fields)
