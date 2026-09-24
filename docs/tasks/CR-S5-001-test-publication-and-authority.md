# CR-S5-001 — TEST publication eligibility and Agent authority

## Decision state

APPROVED - user explicitly approved `CR-S5-001 A (A1+A2)` on 2026-09-24.
S5 start point: `9e419f7`; report checkpoint: `51b959d`. The proposal below is retained as
decision history. A1 and A2 may now be implemented; alternative B is not selected.
Approval is not S5 acceptance and does not expand the stated TEST boundary.

## CONFLICT REPORT / exact sources

S5 requires Published Business Capabilities assembled into an immutable Agent Version and
available through a TEST Conversation, without beginning S7 PROD Release. This is authorized
feature scope. Missing CRUD, repositories, migrations and ordinary APIs are not blockers.
Two decisions affect frozen cross-module semantics rather than merely missing implementation:

1. **What makes a candidate assemblable in TEST?**
   `docs/baseline/DOMAIN_MODEL.md:154-160` distinguishes immutable content from publication
   lifecycle: Frozen alone confers neither Published Business Capability nor Agent assembly
   eligibility. `docs/baseline/PRODUCT_BASELINE.md:60-69` preserves that distinction and the
   same-version promotion rule. Approved CR-S2-001 in
   `docs/tasks/S2-business-modeling-core.md` deliberately leaves publication outside S2.
   `contracts/business-modeling.v1.md` defines freezing, not a publication command or its test
   evidence. `apps/api/agent_platform_api/business/version.py` still exposes only Frozen.
   The current task authorizes TEST Runtime but does not specify whether TEST publication
   is environment-scoped or whether it establishes later PROD release eligibility. Choosing
   that gate silently would decide publication/readiness semantics. An S3 TEST deployment
   is already authorized and is **not** itself this conflict or publication evidence.
2. **Which independent authority admits Agent administration and capability execution?**
   `docs/baseline/ACCESS_CONTROL_BASELINE.md`, A2 and Compatibility, defines bounded explicit
   actions, no future bootstrap grants and Platform/Business separation.
   `apps/api/agent_platform_api/authorization/catalog.py:31-89` contains no Agent administration,
   Business publication or Business Capability Query/Action resources. Unknown actions deny.
   Reusing modeling freeze, generic Business execute, Enterprise Capability publish or role
   administration would broaden an old grant. Adding finite actions and deciding Conversation
   ownership/Agent entry policy requires the permission decision required by
   `docs/baseline/EXECUTION_PROTOCOL.md:31-62`.

The formal Agent/Portal mapping in `docs/frontend/FIGMA_IMPLEMENTATION_MAP.md`, sections
30-32 and 83-84, is currently Mock-backed. Those synthetic grants/publication labels cannot
decide either question. No live Figma modification or visual-conformance claim is made here.

## Recommended option A — approve A1 and A2 together

### A1 — explicit TEST-only publication and runtime availability

- Keep every existing Frozen Business Version ID, payload, Blueprint schema version and
  integrity hash unchanged. Store publication evidence/lifecycle separately; never rewrite
  Frozen payloads or auto-publish on freeze, deployment, successful test or Agent selection.
- Add an explicit, Human-authorized **TEST publication** operation. It pins the exact Business
  Version, explicit Business Capability declarations, runtime execution mapping and dependency
  hashes. A Published Business Capability is immutable; it cannot be a raw Enterprise Capability
  alias. Business-owned mappings may select existing S3 query/start/task commands and governed
  S4 dependencies; an Agent Builder cannot author or change those mappings.
- Publication requires deterministic current dependency validation and persisted passing TEST
  execution/contract evidence for the exact candidate mapping and hashes. A caller-supplied
  `passed` flag, deployment success alone, conversation summary or fixture catalog is insufficient.
  Candidate testing is a separately authorized TEST operation, not normal Agent assembly or
  a grant to an end user. Missing evidence or a changed mapping requires testing again.
- Only explicitly TEST-published capabilities may be assembled into S5 TEST Agent Versions.
  Freeze an exact immutable Agent configuration/dependency snapshot, then separately admit it
  to TEST Runtime after deterministic checks and persisted matching Agent test evidence.
  Draft testing cannot silently publish the Agent, its Businesses or capabilities.
- TEST runtime configuration references the exact Agent Version and exact capability versions;
  Web/H5 entry and audience/access/exposure references are separate from immutable content.
  No PROD release, production readiness, S7 approval or automatic promotion is implied.
  Later PROD work must reuse immutable IDs/hashes and apply its own separately approved gates.
- Disabling publication/runtime availability denies new Agent dispatch and routing, retaining
  versions, conversations, invocations and existing S3/S4 facts. It does not cancel workflows
  or remove independently authorized My Work access. No implicit historical migration.
- Enable the already-declared `conversation` start source only through a trusted S5 application
  command tied to a stored Conversation/Turn and explicit Human confirmation. Preserve existing
  `api`/`admin_test` behavior and keep event/schedule disabled. Do not mislabel a conversation
  as `admin_test`, accept a client-asserted actor or expose a worker bypass.
- Use existing B12/B15/A03/A05/Agent test/version and Portal contexts. Clearly label TEST
  publication/availability; never display PROD success. No new navigation or Figma-file edit.
  Individual exact capability selection stays inside the existing assembly capability controls.

### A2 — finite grants and non-delegable Human intent

Proposed additions to the current catalog, **not** to ADMIN_ACTIONS or bootstrap:

| Domain | Resource | Finite independent actions |
| --- | --- | --- |
| Platform | business_publication | read, test, publish, disable |
| Platform | agent_definition | read, create, update, freeze |
| Platform | agent_test_runtime | read, test, deploy, disable |
| Business | business_capability | query, action |

- Publication targets an exact stored Business Version; Agent runtime targets an exact stored
  Agent Version. TEST is mandatory. Business Capability decisions additionally pin Business ID,
  Business Version and exact capability identity/version. The owning application resolves all
  identities/ownership/scope facts; request claims cannot supply them.
- Catalog membership grants nothing. Installation administrators acquire no new authority.
  Existing independently administered roles/policies/assignments provision explicit test grants;
  no new built-in role, wildcard, name-based inference or permissions in prompts.
- Agent entry is a separately checked, closed access/exposure policy: explicit enabled Human
  IDs or current enterprise-global Business Role selectors, intersected with the configured TEST
  audience and Web/H5 channel. Missing/unresolved policy denies. An administrative owner is
  not automatically an audience member. These selectors confer entry only, never a Business
  action or a cross-Business policy scope. This introduces no new permission domain/data scope.
- Conversation create/read/send/cancel/archive is owner-only under the current verified Human
  and current Agent entry policy. There is no administrator read-all, shared conversation,
  Service-as-Human or implicit audit-export access. Archive removes it from active use but
  preserves referenced Business/Task/Audit facts; permanent retention/erasure policy is deferred.
- Router filters authorized exact candidates before classification. Every dispatch, retry and
  confirmed command rechecks current S1 identity/role/policy, Agent/channel availability and
  Business/task state. Business Capability query/action is an **additional** gate: existing
  S3 business_resource and exact Human Task action permissions, or S4 machine/egress admission,
  still apply. An old execute grant is not an automatic capability grant.
- Human confirmation binds actor, object, action, exact versions, current revision and idempotent
  intent. Model text cannot create that record. DSH transports the stored invocation reference;
  it cannot nominate a Human actor or manufacture confirmation. A worker processing a previously
  authenticated Human command revalidates that Human; it does not turn a Service Identity into
  an approver. S4 external effects retain their separate real machine identity and Human cause.
- Business Analyst reuses S2 create/propose/confirm/bind/freeze authority. Conversation ownership
  or Agent entry does not grant modeling authority or enterprise-global resource creation.

## Alternatives

**B — prerequisite governance task:** define publication and Agent authority in a separately
authorized task before S5. Preserve the same fail-closed boundary; S5 remains incomplete.

Neither treating Frozen as Published nor using generic/admin permissions is an acceptable
implementation shortcut. Option A is recommended because it bounds the decision to S5 TEST
and leaves PROD/model/knowledge/channel governance in their explicitly deferred Epics.

## Authorized ordinary implementation, not additional blockers

The S5 request already authorizes Agent/Conversation models, additive owned persistence,
public contracts, Router, Analyst, structured interaction and the DSH Tool-to-Platform direction.
The current Gateway registers conformance tools only (`contracts/dsh-gateway.v1.md`, Execute;
`services/dsh-gateway/src/gateway.mjs` and `worker.mjs`). Adding reviewed Platform-forwarding
tools and an authenticated, correlated Platform invocation seam is S5 implementation work,
not permission for tools to access databases/Flowable/providers directly.

Keep `platform-dsh-gateway/1` compatibility, frozen DSH Core/source pin and existing conformance
behavior. Build a separately versioned reproducible Gateway artifact with actual hashes and
provenance; retain the accepted Gate artifact/pin as historical evidence. Never claim modified
bytes have the old hash or weaken the original fixed-hash regression. A non-compatible wire
change or newly required dependency would trigger a separate stop, not be covered by this CR.

S5 explicitly permits a test model adapter. No LiteLLM/RAGFlow dependency, real model account or
S6 gate waiver is requested. Evidence must distinguish test-adapter language behavior from
actual Gateway, PostgreSQL, authorization and Workflow execution; no real-model quality claim.

## Impact, compatibility and validation after approval

- Update only the owning baseline clauses, additive public S5 contracts, task/mapping records and
  domain glossary terms that are actually resolved. Prior approved S1-S4 contracts/versions keep
  their semantics; document the narrow conversation-source extension explicitly.
- Add isolated platform publication/Agent/Conversation/invocation objects and atomic Outbox;
  never rewrite old migrations or provider-private schemas. Restrictive references preserve
  historical actors/tasks/versions. No ORM, dependency or middleware added.
- Public-seam red-before-green tests: Frozen rejects assembly; mismatched/missing/stale test
  evidence rejects publication; independent grant/deny and no bootstrap expansion; TEST/PROD
  isolation; owner/cross-conversation denial; revoked actor before dispatch; explicit Human
  confirmation; no Service impersonation; exact idempotency and retained unknown effects.
- Verify migrations up/down/up and restrictive downstream references only in the existing guarded
  disposable PostgreSQL test database. No production down or customer-data operation.
- Run unchanged S1-S4/Gateway regression, real PostgreSQL/Flowable/Gateway E2Es, both S5 user
  journeys, three-business reuse, browser/Web/H5, Figma anti-drift and static/build/baseline gates.
  A scripted adapter is not owner blind acceptance or human visual approval.
- Roll out opt-in TEST composition only after migration and explicit grants/configuration. No
  automatic migration, account nomination, grant installation or runtime activation on startup.
  Rollback pauses admission/dispatch and retains data/evidence. Never expose a pre-enforcement
  build or replay/undo an uncertain external Action as rollback.

## Recorded decision

`批准 CR-S5-001 A（A1+A2）` authorizes only the above TEST publication/entry/permission semantics
and corresponding baseline/contract implementation. It does not approve PROD, S6, new dependencies,
Figma redesign, destructive operations, push or PR. The approval resolves this stop;
implementation resumes with the already-confirmed public test seams.
