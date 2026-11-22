from types import SimpleNamespace as NS
from unittest.mock import Mock
from uuid import uuid4

import pytest
from test_knowledge_execution import budget, command
from test_knowledge_execution_sources import document

from agent_platform_api.capability.egress import EgressPolicy
from agent_platform_api.content.configuration import ExactConfigurationReference
from agent_platform_api.content.domain import digest
from agent_platform_api.content.execution_authority import (
    InstalledKnowledgeExecution,
    NormalExecutionAuthority,
    normal_wire_model,
)
from agent_platform_api.content.execution_domain import ExecutionError
from agent_platform_api.content_provider.domain import sha
from agent_platform_api.knowledge_engine.normal_rc2 import projection_filename
from agent_platform_api.model_governance.domain import ModelConfiguration


class Fixture:
    def __init__(self) -> None:
        self.budget = budget()
        metadata = ModelConfiguration(
            name="Synthetic embedding",
            provider="synthetic",
            model_id="synthetic-embedding",
            endpoint="https://example.test/embeddings",
            type="Embedding",
            location="cloud",
            environment="TEST",
            embedding_dimensions=2,
        )
        reference = self.budget.model.model.model_copy(
            update={"sha256": sha(metadata.model_dump_json().encode())}
        )
        self.budget = self.budget.model_copy(
            update={"model": self.budget.model.model_copy(update={"model": reference})}
        )
        self.command = command(self.budget)
        policy = EgressPolicy(
            id=uuid4(),
            revision=1,
            scope="platform",
            environment="TEST",
            destinations=(uuid4(), uuid4()),
            classifications=("Internal",),
        )
        ref = ExactConfigurationReference(
            id=policy.id, revision=1, sha256=digest(policy.model_dump(mode="json"))
        )
        self.installed = InstalledKnowledgeExecution(
            engine_id=self.command.engine_id,
            engine=ExactConfigurationReference(id=uuid4(), revision=1, sha256="f" * 64),
            processing=ExactConfigurationReference(id=uuid4(), revision=1, sha256="e" * 64),
            engine_egress=ref,
            provider_egress=ref,
            engine_destination=policy.destinations[0],
            provider_destination=policy.destinations[1],
            model=self.budget.model,
            wire_model=normal_wire_model(self.budget.model),
            tenant_model="normal-model-id",
            ceiling=self.budget.limit,
        )
        self.asset = NS(disabled=False, environment="TEST", revision=1, sources=())
        self.content = NS(
            asset=Mock(return_value=self.asset),
            require=Mock(),
            human=Mock(),
            repository=NS(dsn="synthetic", asset=Mock(return_value=self.asset)),
        )
        configuration = NS(
            engine=self.installed.engine,
            processing=self.installed.processing,
            embedding=self.budget.model.model,
            egress=ref,
            reference=Mock(return_value=reference),
        )
        generation = NS(
            asset_id=self.command.asset_id,
            source_revision=1,
            source_digest=self.command.source_digest,
            configuration_digest=self.command.configuration_digest,
            sources=(),
            configuration=configuration,
        )
        self.configurations = NS(
            repository=NS(dsn="synthetic", generation=Mock(return_value=generation)),
            content=self.content,
            read=Mock(return_value=generation),
            catalog=NS(resolve=Mock()),
        )
        self.model_record = NS(configuration=metadata, id=reference.id, revision=1, disabled=False)
        self.models = NS(repository=NS(dsn="synthetic"), get=Mock(return_value=self.model_record))
        self.binding = NS(owner_id=self.budget.owner_id)
        self.credentials = NS(
            repository=NS(dsn="synthetic"),
            use_binding=Mock(return_value=self.binding),
            resolve_for_use=Mock(),
        )
        self.egress = NS(_dsn="synthetic", policies=Mock(return_value=(policy,)))
        self.repository = NS(dsn="synthetic", now=Mock(return_value=self.budget.created_at))
        self.publications = NS(require=Mock())
        self.authority = NormalExecutionAuthority(
            self.configurations,
            self.models,
            self.credentials,
            self.egress,
            self.repository,
            self.installed,
            self.publications,
        )


def test_shared_query_keeps_caller_source_rights_separate_from_owner_model_rights() -> None:
    f = Fixture()
    reader = uuid4()
    f.budget = f.budget.model_copy(
        update={"kind": "retrieve", "audience": "authorized_knowledge_readers"}
    )
    f.command = f.command.model_copy(
        update={
            "kind": "retrieve",
            "actor_id": reader,
            "publication_id": uuid4(),
            "query": "谁处理？",
        }
    )
    f.authority.require(f.command, f.budget)
    assert f.content.asset.call_args.args[1].id == reader
    assert f.models.get.call_args.args[2].id == f.budget.owner_id
    assert f.credentials.use_binding.call_args.args[3].id == f.budget.owner_id
    f.publications.require.assert_called_once_with(f.command)
    f.credentials.resolve_for_use.assert_not_called()


@pytest.mark.parametrize("change", ["disabled", "revision", "model", "source", "egress"])
def test_each_current_change_denies_before_secret(change: str) -> None:
    f = Fixture()
    if change == "disabled":
        f.asset.disabled = True
    elif change == "revision":
        f.asset.revision = 2
    elif change == "model":
        f.model_record.configuration = f.model_record.configuration.model_copy(
            update={"model_id": "another"}
        )
    elif change == "source":
        f.configurations.read.return_value.source_digest = "d" * 64
    else:
        f.egress.policies.return_value = ()
    with pytest.raises(ExecutionError):
        f.authority.require(f.command, f.budget)
    f.credentials.resolve_for_use.assert_not_called()


def test_credential_custodian_difference_does_not_deny_the_requester() -> None:
    """A9: the binding custodian is a recordkeeping fact, not the requester."""
    f = Fixture()
    f.binding.owner_id = uuid4()
    assert f.binding.owner_id != f.budget.owner_id
    f.authority.require(f.command, f.budget)
    assert f.credentials.use_binding.call_args.args[3].id == f.budget.owner_id
    f.credentials.resolve_for_use.assert_not_called()


def test_old_published_generation_remains_usable_after_new_draft() -> None:
    f = Fixture()
    old = NS(**vars(f.asset))
    f.asset.revision = 2

    def old_sources_only(asset, actor, trace, revision=None):
        assert revision == 1, "new draft files are not authorized for this published reader"
        return old

    f.content.asset.side_effect = old_sources_only
    f.budget = f.budget.model_copy(update={"kind": "retrieve"})
    f.command = f.command.model_copy(
        update={"kind": "retrieve", "publication_id": uuid4(), "query": "谁处理？"}
    )
    f.authority.require(f.command, f.budget)
    f.publications.require.assert_called_once()


def test_input_attribution_accepts_only_current_source_excerpts_and_generated_filename() -> None:
    f = Fixture()
    original = document("问题：谁处理？\n答案：调度人员。")
    f.authority.sources = Mock(return_value=(original,))
    f.authority.inputs(f.command, (projection_filename(original.file_id), "答案：调度人员。"))
    with pytest.raises(ExecutionError, match="not_attributed"):
        f.authority.inputs(f.command, ("答案：管理员。",))
    with pytest.raises(ExecutionError, match="not_attributed"):
        f.authority.inputs(f.command, ("file-" + uuid4().hex + ".txt",))


def test_owner_permission_revocation_is_checked_again_when_secret_is_resolved() -> None:
    f = Fixture()
    f.authority.require(f.command, f.budget)
    f.credentials.use_binding.side_effect = RuntimeError("synthetic revoked")
    with pytest.raises(RuntimeError, match="revoked"):
        f.authority.secret(f.budget)
    f.credentials.resolve_for_use.assert_not_called()


def test_public_workload_requires_explicit_installed_classification() -> None:
    f = Fixture()
    policy = f.egress.policies.return_value[0].model_copy(update={"classifications": ("Public",)})
    reference = ExactConfigurationReference(
        id=policy.id, revision=policy.revision, sha256=digest(policy.model_dump(mode="json"))
    )
    f.egress.policies.return_value = (policy,)
    f.installed = f.installed.model_copy(
        update={"engine_egress": reference, "provider_egress": reference}
    )
    f.authority.installed = f.installed
    f.configurations.repository.generation.return_value.configuration.egress = reference
    with pytest.raises(ExecutionError, match="knowledge_egress_changed"):
        f.authority.require(f.command, f.budget)
    f.authority.installed = f.installed.model_copy(update={"classification": "Public"})
    with pytest.raises(ExecutionError, match="knowledge_budget_context"):
        f.authority.require(f.command, f.budget)
    f.budget = f.budget.model_copy(update={"classification": "Public"})
    f.authority.require(f.command, f.budget)
    f.credentials.resolve_for_use.assert_not_called()


def test_public_workload_does_not_override_changed_or_denied_policy() -> None:
    f = Fixture()
    f.authority.installed = f.installed.model_copy(update={"classification": "Public"})
    f.budget = f.budget.model_copy(update={"classification": "Public"})
    with pytest.raises(ExecutionError, match="knowledge_egress_changed"):
        f.authority.require(f.command, f.budget)
    f.credentials.resolve_for_use.assert_not_called()


def _bump(f: "Fixture", **changes: object) -> EgressPolicy:
    policy = f.egress.policies.return_value[0]
    bumped = policy.model_copy(update={"revision": policy.revision + 1, **changes})
    f.egress.policies.return_value = (bumped,)
    return bumped


def test_a_loosening_or_noop_policy_revision_keeps_the_generation_usable_and_reports_it() -> None:
    f = Fixture()
    assert f.authority.require(f.command, f.budget) == {"engine": 1, "provider": 1}
    _bump(f)
    assert f.authority.require(f.command, f.budget) == {"engine": 2, "provider": 2}
    _bump(f, classifications=("Public", "Internal"))
    assert f.authority.require(f.command, f.budget) == {"engine": 3, "provider": 3}
    assert f.authority.generation(f.command) is f.configurations.repository.generation.return_value


@pytest.mark.parametrize("tightening", ["destination", "classification", "disabled", "deny"])
def test_every_tightening_policy_revision_fails_closed(tightening: str) -> None:
    f = Fixture()
    policy = f.egress.policies.return_value[0]
    if tightening == "destination":
        _bump(f, destinations=(uuid4(),))
    elif tightening == "classification":
        _bump(f, classifications=("Public",))
    elif tightening == "disabled":
        _bump(f, enabled=False)
    else:
        deny = policy.model_copy(update={"id": uuid4(), "revision": 1, "effect": "deny"})
        _bump(f)
        f.egress.policies.return_value = (*f.egress.policies.return_value, deny)
    with pytest.raises(ExecutionError, match="knowledge_egress_changed"):
        f.authority.require(f.command, f.budget)
    f.credentials.resolve_for_use.assert_not_called()


def test_a_different_egress_policy_id_is_a_context_mismatch() -> None:
    f = Fixture()
    generation = f.configurations.repository.generation.return_value
    generation.configuration.egress = generation.configuration.egress.model_copy(
        update={"id": uuid4()}
    )
    with pytest.raises(ExecutionError, match="knowledge_execution_context_changed"):
        f.authority.require(f.command, f.budget)
