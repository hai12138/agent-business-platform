"""Pure synthetic confirmation tests; no supplier, service or real credential access."""

import json
import os
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from pydantic import ValidationError
from test_deepseek_protocol import configured
from test_model_credentials import Repository

from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.model_credentials.domain import CredentialBinding, CredentialError
from agent_platform_api.provider_execution.configured_model import ModelExecutionPolicy
from agent_platform_api.provider_execution.probe_confirmation import (
    ConfirmConnectionProbe,
    ConnectionProbePolicy,
    confirmed_admission,
    make_offer,
)
from agent_platform_api.provider_execution.probe_policy_file import ConnectionProbePolicyReader


def fixture():
    now = datetime.now(UTC)
    owner = uuid4()
    config = configured()
    options = config.deepseek.model_copy(update={"price_valid_until": now + timedelta(minutes=10)})
    policy = ConnectionProbePolicy(
        id=uuid4(),
        endpoint=config.endpoint,
        provider=config.evidence.provider,
        destination=config.evidence.destination,
        budget=config.budget_reference,
        currency="USD",
        max_cost_minor_units=10,
        total_minor_units=20,
        attempt_limit=2,
        deepseek=options,
        allowed_addresses=("1.1.1.1",),
        expires_at=now + timedelta(minutes=5),
        approved_by="synthetic test",
        approval_reference="synthetic-only, no real spending",
    )
    record = Repository(owner).record
    record = record.model_copy(
        update={
            "revision": 2,
            "selected_revision": 2,
            "configuration": record.configuration.model_copy(
                update={
                    "provider": "DeepSeek",
                    "model_id": "deepseek-flash",
                    "endpoint": config.endpoint,
                }
            ),
        }
    )
    binding = CredentialBinding(
        record.id,
        2,
        uuid4(),
        owner,
        uuid4(),
        "DeepSeek",
        "deepseek-flash",
        config.endpoint,
        now,
        now + timedelta(minutes=3),
    )
    model_policy = record.model_copy(update={"id": uuid4(), "revision": 3})
    offer = make_offer(policy, record, binding, model_policy)
    command = ConfirmConnectionProbe(
        expected_revision=2,
        credential_generation=binding.generation,
        idempotency_key=uuid4(),
        offer_hash=snapshot_hash(offer.model_dump(mode="json")),
        confirmed=True,
    )
    return policy, record, binding, model_policy, offer, command


def test_new_generation_binds_offer_and_allocates_one_attempt():
    policy, _, binding, _, offer, command = fixture()
    identity = uuid4()
    admission = confirmed_admission(
        policy, offer, command, identity=identity, owner=binding.owner_id, trace=uuid4()
    )
    assert admission.credential_generation == binding.generation
    assert admission.attempt_limit == 1
    assert admission.total_minor_units == policy.max_cost_minor_units
    assert admission.configuration.budget_reference.resource_id == policy.budget.resource_id
    assert admission.configuration.budget_reference.version == str(identity)
    assert admission.probe_budget_parent_version == policy.budget.version
    assert admission.probe_policy_hash == offer.operator_policy_hash
    assert admission.business_id is None
    assert "secret" not in json.dumps(admission.model_dump(mode="json"))


@pytest.mark.parametrize(
    "field,value",
    [
        ("model_id", "not-supported"),
        ("provider", "OpenAI-compatible"),
        ("endpoint", "https://different.invalid/chat/completions"),
        ("type", "Embedding"),
        ("location", "local"),
        ("environment", "PROD"),
    ],
)
def test_unsupported_configuration_cannot_make_offer(field, value):
    policy, record, binding, model_policy, _, _ = fixture()
    changed = record.model_copy(
        update={"configuration": record.configuration.model_copy(update={field: value})}
    )
    with pytest.raises(CredentialError, match="unconfigured"):
        make_offer(policy, changed, binding, model_policy)


@pytest.mark.parametrize("mutation", ["generation", "revision", "hash", "expired", "policy"])
def test_changed_confirmation_fails_closed(mutation):
    policy, _, binding, _, offer, command = fixture()
    if mutation == "generation":
        command = command.model_copy(update={"credential_generation": uuid4()})
    elif mutation == "revision":
        command = command.model_copy(update={"expected_revision": 3})
    elif mutation == "hash":
        command = command.model_copy(update={"offer_hash": "0" * 64})
    elif mutation == "expired":
        offer = offer.model_copy(update={"expires_at": datetime.now(UTC) - timedelta(seconds=1)})
    else:
        policy = policy.model_copy(update={"total_minor_units": 100})
    with pytest.raises(CredentialError, match="conflict"):
        confirmed_admission(
            policy, offer, command, identity=uuid4(), owner=binding.owner_id, trace=uuid4()
        )


def test_reentry_requires_new_offer_and_never_reuses_old_generation():
    policy, record, binding, model_policy, _, old = fixture()
    replacement = replace(binding, generation=uuid4())
    offer = make_offer(policy, record, replacement, model_policy)
    with pytest.raises(CredentialError, match="conflict"):
        confirmed_admission(
            policy, offer, old, identity=uuid4(), owner=binding.owner_id, trace=uuid4()
        )


@pytest.mark.parametrize(
    "addresses", [("127.0.0.1",), ("10.0.0.1",), ("::1",), ("224.0.0.1",), ("1.1.1.1", "1.1.1.1")]
)
def test_operator_policy_never_allows_private_or_ambiguous_destination(addresses):
    policy, *_ = fixture()
    with pytest.raises(ValidationError):
        ConnectionProbePolicy.model_validate(policy.model_dump() | {"allowed_addresses": addresses})


def test_private_policy_missing_expired_symlink_and_permissions(tmp_path: Path):
    policy, *_ = fixture()
    os.chmod(tmp_path, 0o700)
    path = tmp_path / "probe.json"
    reader = ConnectionProbePolicyReader(path)
    assert reader.read() is None
    path.write_text(policy.model_dump_json())
    path.chmod(0o600)
    assert reader.read() == policy
    path.chmod(0o644)
    assert reader.read() is None
    path.chmod(0o600)
    link = tmp_path / "alias.json"
    link.symlink_to(path)
    assert ConnectionProbePolicyReader(link).read() is None
    path.write_text(
        policy.model_copy(
            update={"expires_at": datetime.now(UTC) - timedelta(seconds=1)}
        ).model_dump_json()
    )
    assert reader.read() is None


def test_unversioned_budget_is_rejected():
    policy, *_ = fixture()
    with pytest.raises(ValidationError):
        ConnectionProbePolicy.model_validate(
            policy.model_dump()
            | {"budget": ResourceReference(resource_id=uuid4(), version="latest")}
        )


@pytest.mark.parametrize("value", [False, 1, "true", None])
def test_confirmation_requires_literal_boolean_true(value):
    *_, command = fixture()
    with pytest.raises(ValidationError):
        ConfirmConnectionProbe.model_validate(command.model_dump() | {"confirmed": value})


@pytest.mark.parametrize("reference", ["", " ", "\t\n"])
def test_configured_execution_requires_nonblank_independent_approval(reference):
    policy, record, *_ = fixture()
    with pytest.raises(ValidationError):
        ModelExecutionPolicy.model_validate(
            policy.model_dump()
            | {
                "purpose": "configured_model_execution",
                "registry_id": record.id,
                "execution_approval_reference": reference,
                "allow_analyst": True,
            }
        )


def test_configured_execution_is_limited_to_one_registry():
    policy, record, binding, model_policy, _, _ = fixture()
    fields = policy.model_dump() | {
        "purpose": "configured_model_execution",
        "execution_approval_reference": "one synthetic registry only",
        "allow_analyst": False,
    }
    with pytest.raises(ValidationError):
        ModelExecutionPolicy.model_validate(fields)
    scoped = ModelExecutionPolicy.model_validate(fields | {"registry_id": record.id})
    assert scoped.supports(record)
    assert scoped.supports(record.model_copy(update={"revision": record.revision + 1}))
    other = record.model_copy(update={"id": uuid4()})
    other_binding = replace(binding, registry_id=other.id)
    assert not scoped.supports(other)
    with pytest.raises(CredentialError, match="unconfigured"):
        make_offer(scoped, other, other_binding, model_policy)


def test_bailian_embedding_probe_matches_only_text_embedding_v4():
    from agent_platform_api.provider_boundary import DashScopeEmbeddingOptions

    policy, record, binding, model_policy, _, _ = fixture()
    now = datetime.now(UTC)
    embedding = ConnectionProbePolicy.model_validate(
        policy.model_dump(exclude={"deepseek"})
        | {
            "provider_name": "阿里百炼",
            "protocol": "dashscope-compatible/1",
            "endpoint": "https://dashscope.aliyuncs.com/compatible-mode/v1",
            "embedding": DashScopeEmbeddingOptions(
                dimensions=1024,
                input_minor_units_per_million=policy.deepseek.input_minor_units_per_million,
                price_reference=policy.deepseek.price_reference,
                price_valid_until=now + timedelta(minutes=10),
            ).model_dump(mode="json"),
        }
    )
    vector = record.model_copy(
        update={
            "configuration": record.configuration.model_copy(
                update={
                    "provider": "阿里百炼",
                    "type": "Embedding",
                    "model_id": "text-embedding-v4",
                    "endpoint": embedding.endpoint,
                    "embedding_dimensions": 1024,
                }
            )
        }
    )
    vector_binding = replace(
        binding,
        provider="阿里百炼",
        model_id="text-embedding-v4",
        endpoint=embedding.endpoint,
    )
    chat = vector.model_copy(
        update={
            "id": uuid4(),
            "configuration": vector.configuration.model_copy(
                update={"type": "Chat", "model_id": "qwen-plus", "embedding_dimensions": None}
            ),
        }
    )
    assert embedding.supports(vector)
    assert embedding.supports(chat)
    assert not embedding.supports(record)
    offer = make_offer(embedding, vector, vector_binding, model_policy)
    assert offer.protocol == "dashscope-compatible/1"
    assert offer.model_id == "text-embedding-v4"
    assert offer.endpoint.endswith("/embeddings")
    chat_binding = replace(vector_binding, registry_id=chat.id, model_id="qwen-plus")
    chat_offer = make_offer(embedding, chat, chat_binding, model_policy)
    assert chat_offer.model_id == "qwen-plus"
    assert chat_offer.endpoint.endswith("/chat/completions")
    command = ConfirmConnectionProbe(
        expected_revision=vector.revision,
        credential_generation=vector_binding.generation,
        idempotency_key=uuid4(),
        confirmed=True,
        offer_hash=snapshot_hash(offer.model_dump(mode="json")),
    )
    admission = confirmed_admission(
        embedding,
        offer,
        command,
        identity=uuid4(),
        owner=vector_binding.owner_id,
        trace=uuid4(),
    )
    assert admission.model_name == "text-embedding-v4"
    assert admission.configuration.protocol == "dashscope-compatible/1"
    assert admission.configuration.allowed_context == "embedding-probe/1"
    dumped = admission.configuration.model_dump(mode="json")
    assert dumped.get("deepseek") is None
    assert dumped.get("execution_profile") is None
    assert dumped["allowed_context"] == "embedding-probe/1"
    assert dumped["embedding"]["dimensions"] == 1024


def test_existing_deepseek_policy_allows_a_saved_bailian_model(monkeypatch):
    from agent_platform_api.provider_execution.configured_model import (
        ModelExecutionPolicy,
        connection_policy_for,
    )

    monkeypatch.setattr(
        "agent_platform_api.provider_execution.configured_model.current_global_addresses",
        lambda host: ("1.1.1.1",),
    )
    policy, record, *_ = fixture()
    scoped = ModelExecutionPolicy.model_validate(
        policy.model_dump()
        | {
            "purpose": "configured_model_execution",
            "registry_id": record.id,
            "execution_approval_reference": "synthetic registry",
            "allow_analyst": True,
        }
    )
    bailian = record.model_copy(
        update={
            "id": uuid4(),
            "configuration": record.configuration.model_copy(
                update={
                    "provider": "阿里百炼",
                    "type": "Chat",
                    "model_id": "qwen-plus",
                    "endpoint": "https://dashscope.aliyuncs.com/compatible-mode/v1",
                }
            ),
        }
    )
    assert scoped.supports(record)
    assert not scoped.supports(bailian)
    adapted = connection_policy_for(scoped, bailian)
    assert adapted is not None and adapted.supports(bailian)
    assert adapted.allow_analyst is False
    assert scoped.supports(record)
