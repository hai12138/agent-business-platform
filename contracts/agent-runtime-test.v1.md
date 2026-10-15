# Agent TEST execution evidence and availability — v1

Authority: S5 and approved CR-S5-001 A1+A2. These application contracts implement independent
TEST execution and explicit availability. They do not activate PROD, grant Business access,
prove model quality or replace the exact immutable Agent Version and its entry configuration.

## Trusted model binding

`AgentTestModelPolicies` resolves an explicit exact resource/version to an operator-composed
TEST intent-classification adapter. Missing, wildcard, duplicate or wrong-scope bindings fail
closed. Context must contain the same policy; unresolved knowledge cannot be smuggled through
the model binding. Adapter metadata is retained as `test_adapter`, not real-model quality proof.
CR-S6-AGENT-INTENT-REAL-001 adds `real_provider` evidence: see `agent-runtime-test.v2.md`.
No new S6 model registry, provider credential endpoint or arbitrary HTTP model output is added.

## Request, delivery and result

`AgentRuntimeTesting.request` requires current independent `agent_test_runtime/test` authority
and the current Human entry selector/audience/channel. A claim pins the entire configuration,
Agent Version, every assembled capability, exact model binding, original Human and trace.
Input contains only expected configuration revision, channel, user input and idempotency key.
Text uses the same whitespace canonicalization as Conversation before the claim is stored.
Replay rechecks current admission and exact sources before returning any previous claim.

`AgentRuntimeTestWorker.run(claim_id)` is a standalone trusted worker. It creates its own
candidate-test Conversation/Turn, commits a durable attempt, classifies through the exact model
binding and prepares its own selected Query invocation. Real pinned Gateway 1.1.0 delivery must
match the retained Platform receipt, execution and trace. Only then is a passing result saved.
Caller-provided success flags, another Conversation's invocation or a Business publication test
receipt are not substitute evidence. No transaction spans model/network latency.

Coverage is explicitly `selected_query`: one executed Query scenario, not all assembled Actions.
All dependencies are nevertheless checked at admission and deployment. A delivery/result storage
fault cannot manufacture success; retained invocations can recover through their existing
idempotent transport. Every replay checks the original Human's current test and Business authority.
Reading a claim requires independent read authority and its owner; model instructions and provider
objects are never a public response. This slice exposes public application services, not a new
Human HTTP testing/worker endpoint. Action-only evidence is a separate additive S5 slice.

## Explicit deployment and disable

`AgentRuntimeAvailability.deploy` separately requires current `agent_test_runtime/deploy`, exact
configuration and availability revisions, and the ID of an actually passing matching result.
It validates the full retained attempt/dispatch/invocation/receipt lineage and every current
publication and model dependency. Passing a test alone does not enable normal entry.

Normal entry uses the current enabled availability and unchanged configuration. It does not
borrow the historical tester's grants or expose that tester's receipt. Each audience member still
needs their own entry and Business/S3/S4 authority. Drift, a disabled publication or missing model
binding denies new entry. `disable` independently requires `agent_test_runtime/disable` and the
current availability revision; it remains possible when dependencies have broken, preserving the
former exact deployment and history. Nothing rewrites accepted Agent/Business content.

## Persistence and rollback

0040 adds owned `platform_agent` claim, attempt, dispatch, result and Outbox facts with restrictive
source associations. Recomputed hashes alone cannot substitute an unrelated actor, attempt,
Conversation, result or capability. 0044 adds immutable availability revisions, a current head
and atomic Outbox; independent database guards enforce exact source/result lineage.
All repository values use bound parameters and only platform-owned schemas.

Operational rollback disables admission and retains history. Migration down is for disposable
fixtures only: 0044 can remove its owned populated availability fixture; it is not a production
history-retention operation. Unknown downstream foreign keys block the transaction without
CASCADE. Tested up/down/up restores the guards. No startup migration or automatic grant occurs.

## Evidence boundary

Approved A2 target admission also retains the actual trusted forwarding profile's payload pin.
Query results and Action deliveries admit only the frozen Windows 1.1.0 payload
`fd1dab0ecf95de844cab0b2b474a2fba14d8653ca311e070fb02d32183404c05` or separately
reviewed Linux payload `e12d9dba1c8c28c2fe27a88defbb13383845a4946cf0625af304904d6224f672`.
Wire version remains 1.1.0. The operator selects the profile; request DTOs cannot select it.
Additive migrations 0046/0047 preserve previous constraints and all retained JSON/hashes.
Their downgrade rejects existing Linux evidence atomically instead of relabelling/deleting it.
Reading an existing result preserves its original target even if worker composition later changes.

Integration checks use real isolated PostgreSQL, the pinned built Gateway and signed Platform
HTTP forwarding. Test OIDC/model/Workflow Ports remain explicit substitutes; these checks do not
claim the complete real Flowable E2E, human visual approval or S5 acceptance.
