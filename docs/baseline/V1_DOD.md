# V1 Definition of Done

## Single environment — CR-SINGLE-ENVIRONMENT (approved 2026-12-09)

[CR-SINGLE-ENVIRONMENT](../tasks/CR-SINGLE-ENVIRONMENT-20261209.md) makes the platform single-environment. The only environment value is
`TEST`; it is kept unchanged in stored records, hashes and contracts, and `PROD` can no longer be
created (validation and migration 0149). In this document, "TEST" means that single environment;
statements about PROD, TEST-to-PROD promotion and separately qualified per-environment bindings
are superseded. Pre-release test runs (test entry, test audience, routing evaluation, admin test
instances, candidate tests) are retained and are not an environment. The authorization scope
string `PLATFORM_AUTHORIZATION_ENVIRONMENT` is a separate concept and is unchanged.

V1 is done only when the platform proves general dynamic-business behavior and the required real
integrations. A polished Mock/Hybrid preview alone is not V1 completion.

## Required acceptance businesses

### Real procurement

A real procurement Business is dynamically modeled, confirmed, versioned, tested, promoted and
operated end to end. It exercises human work, authorization, Business Rules, knowledge/capability
bindings, external integration, evidence and rollback semantics without relying on a hidden
procurement template.

### Real work order

A real work-order/ticket Business is dynamically modeled and operated end to end with a materially
different workflow, role/policy set, interaction schema, SLA/notification/trigger configuration,
external integration and task lifecycle. It is not a renamed procurement flow.

### Third unprepared Business

After development of the first two cases is complete, an acceptance owner supplies a third Business
that was not preloaded, hard-coded or known to the implementation. The platform must discover,
model, bind existing enterprise resources, generate requirements, publish capabilities, assemble an
Agent and execute the Business without adding Business-specific product code or a template.

Failure of this third case is a failure of the general platform claim.

## Client and channel acceptance

- Web and H5 complete the reference flows against real platform contracts.
- Conversation API supports identity-bound streaming/events, structured Interaction Schema,
  attachments, confirmation, task actions, result/error/retry and history.
- Agent Portal, Conversation, Global My Work and Agent-scoped My Work show consistent shared facts.
- At least one real end-to-end WeCom or Feishu adapter completes identity mapping, interaction,
  confirmation/action, result and audit without widening permissions.
- The other adapter may remain pending only if its exclusion is explicitly accepted for V1 scope;
  shared adapter contract tests still apply.

## Platform and integration acceptance

- Platform-native modeling, versioning, roles/policies, knowledge, Agent assembly, release, runtime,
  timeline/trace/audit and operations are verified.
- At least one real external system integration executes both read/query and idempotent write/action
  behavior, including timeout/unknown, reconciliation, duplicate callback and rollback-routing
  scenarios.
- Flowable, DSH Gateway, Keycloak, Casbin, PostgreSQL and any admitted model/RAG adapter pass their
  hard gates using promoted immutable artifacts.
- Publishing proves the same immutable version and dependency snapshot that passed pre-release test
  and preflight (single environment, CR-SINGLE-ENVIRONMENT).
- Rollback proves routing change while retaining existing-instance version, Business Facts,
  external-effect evidence and Audit Log.
- Transactional Outbox delivery, retry, deduplication and recovery are verified.
- Data Egress Policy is proven for allowed, denied and tightening-only policy cases.
- Independent single-customer deployment, backup/restore, upgrade and rollback are exercised.
- First private delivery does not start until the internal mirror gate passes.

## Evidence states

Every DoD row in the release evidence uses exactly one status:

- `Implemented`: product behavior exists; this is not validation evidence by itself.
- `Automated PASS`: reproducible automated acceptance passed against the stated artifact/environment.
- `Human Visual Approval Pending`: implementation/automation may pass, but required human visual or
  product approval has not been recorded.
- `Real Integration Pending`: mock/synthetic/contract evidence exists, but the required real service,
  channel, model or customer-system E2E has not passed.
- `Blocked`: a named dependency, conflict or decision prevents progress; owner and unblock condition
  are recorded.

Do not translate these into percentages or collapse them into “done”. Final V1 PASS requires all
required behaviors Implemented, all automatable gates Automated PASS, all required human approvals
recorded, no Real Integration Pending item in required scope and no Blocked item.

## Required evidence set

- immutable build/dependency manifest, licenses/notices, SBOM and vulnerability record;
- migration, backup/restore, upgrade, recovery and rollback evidence;
- security/identity/authorization positive and negative matrices;
- Web/H5/channel screenshots and interaction/accessibility evidence;
- API/contract, domain, integration, browser and performance/capacity results;
- exact Business/Agent/capability/knowledge/plugin/model dependency snapshots;
- Business Timeline, Technical Trace and Audit Log correlation for acceptance journeys;
- limitation register with no hidden substitution of mock evidence for real integration.
