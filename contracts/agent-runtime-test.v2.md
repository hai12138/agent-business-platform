# Agent TEST execution evidence and availability — v2 supplement

Authority: Human-approved CR-S6-AGENT-INTENT-REAL-001 A1+A2 (2026-10-15). This supplement
replaces only the evidence-kind rule of the v1 "Trusted model binding" section. Request,
delivery, result, availability and every other v1 rule are unchanged. It does not activate
PROD, grant Business access or prove model quality.

## Evidence kind

`model_evidence.evidence_kind` is `test_adapter` or `real_provider`. Existing claims, results
and hashes keep `test_adapter`. An operator composes `real_provider` only for a provider that
executes through the provider ledger with the `agent-intent-classification/1` profile; a fake
or marker adapter keeps `test_adapter`. Clients reject any other value and must show the two
kinds distinctly (测试适配器 versus 真实模型). Neither kind is model-quality evidence.

## Real provider intent call

One committed `real_provider` routing claim admits at most one provider claim
(`source=agent_intent`, same identity), attempt limit 1 and no automatic retry. The provider
receives only the Agent instruction, the presented capability publication IDs with their
public name, kind and description, and the user input. History, runtime projections,
Business facts, knowledge, references and secrets do not leave the platform; unresolved
knowledge or external content denies before any call. Approved CR-WORKORDER-AGENT-REPLY-001
allows exact published knowledge references only after a separate platform-local resolver
checks their current authorization and source integrity; neither those references nor source
text enter the provider prompt. The closed JSON classification may additionally contain an
explicit bounded `dialogue_reply` for an empty match with no clarification. Business matches
and clarification cannot carry this reply; it never confirms or executes an Action. Legacy
responses without this field remain valid. The exact Agent policy, its
`fast` binding, its enabled platform `agent_runtime` parent, platform Public egress, the
current credential and a passed connection proof are required; Agent policy limits that
this single call cannot enforce deny. The ledger records the operator credential owner; the
routing claim records the Conversation or TEST owner. Unknown outcome fails the turn closed
and remains accounted.
