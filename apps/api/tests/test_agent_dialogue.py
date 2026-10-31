"""Approved reply behavior through the real routing worker with memory-only boundary ports."""

from contextlib import nullcontext
from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError
from test_agent_context import frozen_agent

from agent_platform_api.agent.context import ContextBuilder, ConversationContent
from agent_platform_api.agent.errors import AgentError, PublicationError
from agent_platform_api.agent.intent_workload import routing_workload
from agent_platform_api.agent.knowledge_admission import validated_knowledge
from agent_platform_api.agent.model_policy import AgentTestModelBinding, AgentTestModelPolicies
from agent_platform_api.agent.router import AgentRouter, IntentClassification
from agent_platform_api.agent.routing import ConversationRouting
from agent_platform_api.agent.routing_domain import AssistantResponse, RoutingClaim
from agent_platform_api.agent.runtime_composition import _ExactPolicyIntent
from agent_platform_api.agent.turn_domain import ConversationMessage, ConversationTurn
from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.provider_execution.agent_intent import intent_prompt
from agent_platform_api.runtime.query_models import InstancePage


class Knowledge:
    def __init__(self, answer=None):
        self.text, self.enabled, self.readers = answer, True, []

    def validate(self, references, *, subject, trace_id):
        self.readers.append(subject)
        if not self.enabled:
            raise AccessDeniedError()

    def answer(self, references, text, *, subject, trace_id):
        self.validate(references, subject=subject, trace_id=trace_id)
        return self.text


class Model:
    def __init__(self, response, during=None):
        self.response, self.calls, self.during = response, 0, during

    def classify(self, context):
        self.calls += 1
        if self.during:
            self.during()
        return self.response


class Memory:
    def __init__(self, turn, message):
        self.turn, self.message_value = turn, message
        self.claim, self.answer = None, None

    def transaction(self):
        return nullcontext()

    def get(self, identifier):
        assert identifier == self.turn.id
        return self.turn

    def save(self, turn, expected):
        assert self.turn.revision == expected
        self.turn = turn

    def message(self, identifier):
        assert identifier == self.message_value.id
        return self.message_value

    def claim_for_turn(self, identifier):
        return self.claim

    def add_claim(self, claim):
        assert self.claim is None
        self.claim = claim

    def response(self, identifier):
        return self.answer

    def add_response(self, answer):
        assert self.answer is None
        self.answer = answer


def scenario(*, knowledge=None, with_reference=False, reply=None):
    agent = frozen_agent()
    if with_reference:
        agent = agent.model_copy(
            update={
                "configuration": agent.configuration.model_copy(
                    update={
                        "extra_knowledge": (
                            ResourceReference(resource_id=UUID(int=50), version="2"),
                        )
                    }
                )
            }
        )
        agent = agent.model_copy(
            update={"integrity_hash": snapshot_hash(agent.model_dump(mode="json"))}
        )
    subject = Subject(UUID(int=41), SubjectKind.HUMAN)
    conversation = SimpleNamespace(
        id=uuid4(), revision=1, status="active", agent_id=agent.agent_id, agent_version_id=agent.id
    )
    conversations = SimpleNamespace(
        repository=SimpleNamespace(transaction=nullcontext),
        get=lambda *a, **k: conversation,
        entry=SimpleNamespace(
            administration=SimpleNamespace(agents=SimpleNamespace(version=lambda *a: agent))
        ),
    )
    ref = agent.capabilities[0]
    candidate = SimpleNamespace(
        id=ref.candidate_id,
        digest=ref.digest,
        business_hash=ref.business_hash,
        mapping=SimpleNamespace(
            business_id=ref.business_id,
            business_version_id=ref.business_version_id,
            operation="instances",
            node_id=None,
        ),
        declaration=SimpleNamespace(
            id=ref.capability_id,
            version=ref.capability_version,
            name="Work status",
            semantics="Read work status",
            kind="Query",
        ),
    )
    available = [candidate]

    def resolve(_):
        if not available:
            raise PublicationError("publication_unavailable")
        return available[0]

    queries = SimpleNamespace(
        publications=SimpleNamespace(resolve_available=resolve),
        query=lambda *a, **k: InstancePage(items=()),
    )
    model = Model(reply or IntentClassification(dialogue_reply="你好！今天想聊些什么？"))
    router = AgentRouter(conversations, queries, model, knowledge=knowledge)
    now = datetime.now(UTC)
    turn = ConversationTurn(
        id=uuid4(),
        conversation_id=conversation.id,
        conversation_revision=1,
        owner_id=subject.id,
        agent_version_id=agent.id,
        agent_hash=agent.integrity_hash,
        message_id=uuid4(),
        idempotency_key="one-input",
        input_hash="a" * 64,
        revision=1,
        trace_id=uuid4(),
        created_at=now,
        updated_at=now,
    )
    message = ConversationMessage(
        id=turn.message_id,
        conversation_id=conversation.id,
        turn_id=turn.id,
        owner_id=subject.id,
        text="你好，今天天气真好。",
        created_at=now,
    )
    memory = Memory(turn, message)
    turns = SimpleNamespace(
        repository=memory, conversations=conversations, get=lambda *a, **k: memory.turn
    )
    routing = ConversationRouting(memory, turns, router, model_evidence="test_adapter")
    return SimpleNamespace(
        agent=agent,
        subject=subject,
        conversation=conversation,
        model=model,
        router=router,
        memory=memory,
        routing=routing,
        available=available,
    )


@pytest.mark.parametrize(
    "patch",
    [
        {"matching_publication_ids": (uuid4(),)},
        {"clarification": "Which task?"},
        {"dialogue_reply": "x" * 4001},
        {"dialogue_reply": "   "},
    ],
)
def test_dialogue_is_bounded_and_cannot_accompany_business_or_clarification(patch):
    with pytest.raises(ValidationError):
        IntentClassification.model_validate({"dialogue_reply": "Hello"} | patch)


def test_plain_dialogue_is_no_match_without_offer_or_effect_and_replay_does_not_call_model():
    case = scenario()
    response = case.routing.run(case.memory.turn.id)
    assert response.text == "你好！今天想聊些什么？"
    assert response.business_effect == "none"
    assert response.decision.model_dump(mode="json") == {
        "outcome": "no_match",
        "choices": [],
        "requires_confirmation": False,
        "clarification": None,
    }
    assert "dialogue_reply" not in response.model_dump_json()
    assert snapshot_hash(response.model_dump(mode="json")) == response.integrity_hash
    assert AssistantResponse.model_validate_json(response.model_dump_json()) == response
    assert case.routing.run(case.memory.turn.id) == response
    assert case.model.calls == 1



def test_dialogue_with_no_current_business_candidates_still_replies_without_effect():
    case = scenario()
    case.available.clear()
    response = case.routing.run(case.memory.turn.id)
    assert response.text == "你好！今天想聊些什么？"
    assert response.decision.outcome == "no_match"
    assert response.decision.choices == () and not response.decision.requires_confirmation
    assert response.business_effect == "none" and case.memory.claim.allowed == ()
    assert case.routing.run(case.memory.turn.id) == response
    assert case.model.calls == 1


def test_empty_candidate_dialogue_cannot_select_an_unavailable_business():
    case = scenario(reply=IntentClassification(matching_publication_ids=(UUID(int=10),)))
    case.available.clear()
    with pytest.raises(AgentError, match="router_selection_invalid"):
        case.routing.run(case.memory.turn.id)
    assert case.memory.answer is None and case.memory.turn.status == "failed"
    assert case.memory.claim.allowed == () and case.model.calls == 1
    with pytest.raises(AgentError, match="routing_already_claimed"):
        case.routing.run(case.memory.turn.id)
    assert case.model.calls == 1


def test_empty_candidate_dialogue_still_requires_current_entry_authority():
    case = scenario()
    case.available.clear()

    def revoked(*args, **kwargs):
        raise AccessDeniedError()

    case.router.conversations.get = revoked
    with pytest.raises(AccessDeniedError):
        case.routing.run(case.memory.turn.id)
    assert case.memory.claim is None and case.memory.answer is None
    assert case.model.calls == 0


def test_empty_candidate_dialogue_still_requires_an_exact_configured_model_policy():
    case = scenario()
    case.available.clear()
    case.router.intent = _ExactPolicyIntent(AgentTestModelPolicies(()))
    with pytest.raises(AgentError, match="agent_model_policy_unresolved"):
        case.routing.run(case.memory.turn.id)
    assert case.memory.answer is None and case.memory.turn.status == "failed"
    assert case.memory.claim.allowed == () and case.model.calls == 0


def test_business_selection_retains_existing_response_and_confirmation_rules():
    case = scenario(reply=IntentClassification(matching_publication_ids=(UUID(int=10),)))
    response = case.routing.run(case.memory.turn.id)
    assert response.decision.outcome == "single_match"
    assert response.text == "已识别可用能力；尚未执行业务操作。"
    assert response.business_effect == "none"


def test_knowledge_original_text_never_calls_model_and_revocation_blocks_retained_history():
    knowledge = Knowledge("原文：由当班人员处理。\n来源：演示知识，修订 2，source.txt")
    case = scenario(knowledge=knowledge, with_reference=True)
    response = case.routing.run(case.memory.turn.id)
    assert response.text == knowledge.text and response.decision.outcome == "no_match"
    assert response.decision.choices == () and not response.decision.requires_confirmation
    assert response.business_effect == "none" and case.model.calls == 0
    assert knowledge.readers and all(reader == case.subject for reader in knowledge.readers)
    knowledge.enabled = False
    with pytest.raises(AccessDeniedError):
        case.routing.get(
            case.conversation.id, case.memory.turn.id, subject=case.subject, trace_id=uuid4()
        )
    assert case.memory.answer == response


def test_unconfigured_knowledge_is_rejected_before_claim_or_provider():
    case = scenario(with_reference=True)
    with pytest.raises(AgentError, match="agent_knowledge_policy_unresolved"):
        case.routing.run(case.memory.turn.id)
    assert case.memory.claim is None and case.model.calls == 0


def test_revoked_capability_during_model_latency_cannot_be_echoed_by_dialogue():
    case = scenario()
    case.model.during = case.available.clear
    response = case.routing.run(case.memory.turn.id)
    assert response.decision.outcome == "no_match"
    assert response.text == "当前没有匹配的可用能力，请补充你的需求。"
    with pytest.raises(AccessDeniedError):
        case.routing.get(
            case.conversation.id, case.memory.turn.id, subject=case.subject, trace_id=uuid4()
        )


def test_failure_does_not_retry_model_or_create_response():
    case = scenario()

    def fail():
        raise AgentError("provider_unknown")

    case.model.during = fail
    with pytest.raises(AgentError, match="provider_unknown"):
        case.routing.run(case.memory.turn.id)
    assert case.memory.turn.status == "failed" and case.memory.answer is None
    with pytest.raises(AgentError, match="routing_already_claimed"):
        case.routing.run(case.memory.turn.id)
    assert case.model.calls == 1


def test_current_knowledge_validation_is_call_local_and_prompt_omits_sources_history_and_refs():
    knowledge = Knowledge()
    case = scenario(knowledge=knowledge, with_reference=True)
    context = ContextBuilder().build(
        agent=case.agent,
        user_input="Hello",
        history=(
            ConversationContent(message_id=uuid4(), role="assistant", text="PRIVATE_HISTORY"),
        ),
    )
    references = case.agent.configuration.extra_knowledge
    with pytest.raises(AgentError, match="agent_knowledge_policy_unresolved"):
        intent_prompt(context)
    with validated_knowledge(knowledge, references, subject=case.subject, trace_id=uuid4()):
        prompt = intent_prompt(context)
        assert set(prompt) == {"schema", "task", "agent_instruction", "capabilities", "user_input"}
        assert "PRIVATE_HISTORY" not in str(prompt)
        assert str(references[0].resource_id) not in str(prompt)
    with pytest.raises(AgentError, match="agent_knowledge_policy_unresolved"):
        intent_prompt(context)


def test_exact_model_binding_revalidates_current_claim_owner_before_each_call():
    knowledge = Knowledge()
    case = scenario(knowledge=knowledge, with_reference=True)
    context = ContextBuilder().build(agent=case.agent, user_input="Hello")
    model = Model(IntentClassification(dialogue_reply="Hello"))
    policy = case.agent.configuration.model_policy
    policies = AgentTestModelPolicies(
        (AgentTestModelBinding(policy, "test", "1", model),), knowledge=knowledge
    )
    resolved = policies.resolve(
        policy, pool="agent_runtime", task="intent_classification", environment="TEST"
    )
    with pytest.raises(AgentError, match="agent_knowledge_policy_unresolved"):
        resolved.classify(context)
    claim = RoutingClaim(
        id=uuid4(),
        turn_id=uuid4(),
        conversation_id=case.conversation.id,
        owner_id=case.subject.id,
        agent_version_id=case.agent.id,
        agent_hash=case.agent.integrity_hash,
        message_id=uuid4(),
        input_hash="b" * 64,
        context_hash=snapshot_hash(context.model_dump(mode="json")),
        allowed=(),
        evidence_kind="test_adapter",
        trace_id=uuid4(),
        created_at=datetime.now(UTC),
        integrity_hash="0" * 64,
    )
    with routing_workload(claim):
        assert resolved.classify(context).dialogue_reply == "Hello"
        knowledge.enabled = False
        with pytest.raises(AccessDeniedError):
            resolved.classify(context)
    assert knowledge.readers == [case.subject, case.subject] and model.calls == 1
