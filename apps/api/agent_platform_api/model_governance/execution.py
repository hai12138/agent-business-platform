"""Exact, immutable policy selection shared by execution and its read projection."""

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from agent_platform_api.business.domain import ResourceReference

from .domain import (
    Kind,
    Limits,
    MetadataError,
    MetadataRecord,
    ModelConfiguration,
    PolicyConfiguration,
    tightening,
)


class PolicyRecords(Protocol):
    def get(self, kind: Kind, identity: UUID, revision: int | None = None) -> MetadataRecord: ...


@dataclass(frozen=True)
class PolicySelection:
    reference: ResourceReference
    configuration: PolicyConfiguration


@dataclass(frozen=True)
class EffectiveModelPolicy:
    policy: PolicySelection
    parent: PolicySelection | None
    model: ResourceReference
    configuration: ModelConfiguration
    task: str
    limits: Limits

    @property
    def chain(self) -> tuple[PolicySelection, ...]:
        return (self.policy, self.parent) if self.parent else (self.policy,)


def exact_revision(reference: ResourceReference) -> int:
    version = reference.version
    if not version.isascii() or not version.isdecimal() or str(int(version)) != version:
        raise MetadataError("execution_exact_revision_required")
    if int(version) < 1:
        raise MetadataError("execution_exact_revision_required")
    return int(version)


def resolve_policy(
    records: PolicyRecords, reference: ResourceReference, task: str
) -> EffectiveModelPolicy:
    """Read selected revisions, while current disable and credential-version facts still apply.

    This establishes configuration only, never authority, a connection proof or permission to
    call. A changed current policy cannot silently replace a frozen Agent's reference.
    """
    record = records.get("policy", reference.resource_id, exact_revision(reference))
    config = record.configuration
    if record.disabled or not isinstance(config, PolicyConfiguration):
        raise MetadataError("execution_policy_unavailable")
    if record.selected_revision != int(reference.version):
        raise MetadataError("execution_policy_revision_mismatch")
    parent = None
    limits = config.limits
    if config.parent_policy:
        parent_record = records.get(
            "policy", config.parent_policy.resource_id, exact_revision(config.parent_policy)
        )
        inherited = parent_record.configuration
        if parent_record.disabled or not isinstance(inherited, PolicyConfiguration):
            raise MetadataError("execution_parent_unavailable")
        if parent_record.selected_revision != int(config.parent_policy.version):
            raise MetadataError("execution_policy_revision_mismatch")
        tightening(config, inherited)
        parent = PolicySelection(config.parent_policy, inherited)
        limits = Limits.model_validate(
            {
                name: getattr(config.limits, name)
                if getattr(config.limits, name) is not None
                else getattr(inherited.limits, name)
                for name in Limits.model_fields
            }
        )
    # A task must have an explicit binding in this revision. No first-model/fallback choice.
    model = config.bindings.get(task)
    if model is None:
        raise MetadataError("execution_task_unbound")
    model_record = records.get("registry", model.resource_id, exact_revision(model))
    model_config = model_record.configuration
    expected_type = (
        "Vision"
        if task in ("vision", "document_vision")
        else ("Reranker" if task == "reranker" else "Chat")
    )
    if (
        model_record.disabled
        or model_record.selected_revision != int(model.version)
        or not isinstance(model_config, ModelConfiguration)
        or model_config.environment != config.environment
        or model_config.type != expected_type
        or config.data_location == "local"
        and model_config.location != "local"
    ):
        raise MetadataError("execution_model_unavailable")
    # Credentials are bound to the current model configuration; old model revisions do not
    # silently inherit a newly saved key or endpoint. Rebind explicitly to use the new model.
    if model_record.revision != model_record.selected_revision:
        raise MetadataError("execution_model_revision_changed")
    return EffectiveModelPolicy(
        PolicySelection(reference, config), parent, model, model_config, task, limits
    )
