"""Trusted workflow target resolution; a command never selects its own engine/environment."""

from dataclasses import dataclass

from agent_platform_api.environment import SINGLE_ENVIRONMENT, Environment
from agent_platform_api.request_scope import memoized

from .domain import BusinessInstance, CommandReceipt, RuntimeConflict, WorkflowDeployment
from .repository import RuntimeRepository

WorkflowEnvironment = Environment


@dataclass(frozen=True)
class WorkflowExecutionBinding:
    environment: WorkflowEnvironment = "TEST"

    def __post_init__(self) -> None:
        if self.environment != SINGLE_ENVIRONMENT:
            raise ValueError("workflow_environment_invalid")

    def require_deployment(self, deployment: WorkflowDeployment) -> None:
        if deployment.environment != self.environment:
            raise RuntimeConflict("workflow_environment_mismatch")

    def instance(
        self, instance: BusinessInstance, repository: RuntimeRepository
    ) -> WorkflowDeployment:
        deployment = repository.deployment(instance.deployment_id)
        self.require_deployment(deployment)
        if deployment.id != instance.deployment_id or (
            instance.business_id,
            instance.version_id,
            instance.definition_id,
        ) != (deployment.business_id, deployment.version_id, deployment.definition_id):
            raise RuntimeConflict("workflow_target_mismatch")
        version = memoized(
            ("frozen_version", id(repository), deployment.business_id, deployment.version_id),
            lambda: repository.version(deployment.business_id, deployment.version_id),
        )
        if version.integrity_hash != deployment.snapshot_hash:
            raise RuntimeConflict("workflow_snapshot_mismatch")
        return deployment

    def command(self, receipt: CommandReceipt, repository: RuntimeRepository) -> WorkflowDeployment:
        if receipt.kind == "deploy":
            deployment = repository.deployment(receipt.target_id)
            self.require_deployment(deployment)
            if deployment.id != receipt.target_id:
                raise RuntimeConflict("workflow_target_mismatch")
        elif receipt.kind == "start":
            instance = repository.instance(receipt.target_id)
            if instance.id != receipt.target_id or instance.applicant_id != receipt.actor_id:
                raise RuntimeConflict("workflow_target_mismatch")
            deployment = self.instance(instance, repository)
        else:
            raise RuntimeConflict("workflow_command_kind_mismatch")
        if (receipt.business_id, receipt.version_id) != (
            deployment.business_id,
            deployment.version_id,
        ):
            raise RuntimeConflict("workflow_target_mismatch")
        version = repository.version(deployment.business_id, deployment.version_id)
        if version.integrity_hash != deployment.snapshot_hash:
            raise RuntimeConflict("workflow_snapshot_mismatch")
        return deployment
