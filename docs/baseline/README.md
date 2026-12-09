# Canonical Baseline

CR-EXTERNAL-VISITOR was explicitly approved on 2026-12-09: eligible public-knowledge Agents can be
opened to visitors through public links; see the [approved CR](../tasks/CR-EXTERNAL-VISITOR-20261209.md).

CR-SINGLE-ENVIRONMENT was explicitly approved on 2026-12-09: the platform has one environment, the
stored value `TEST` is retained, `PROD` and promotion are removed, and pre-release test runs remain.
See the [approved CR](../tasks/CR-SINGLE-ENVIRONMENT-20261209.md) and the amendment sections in the affected baselines.

CR-K01-BPP-001 A–F was explicitly approved on 2026-10-23. It defines an independent Business-owned
policy registry, finite Business-targeted management permissions, immutable definitions intersected
with current runtime authority, bounded B03 UI and revocation/compatibility guarantees. Its new
management actions do not inherit installation-admin/menu/development automatic permission.
The Human authorized P1–P4 documentation and gated integration only; later implementation, K02,
target migrations and account grants have not started. See the [approved CR](../tasks/CR-K01-BPP-001-business-permission-policy-20261023.md),
[cards](../tasks/K01-BPP-IMPLEMENTATION-CARDS-20261023.md), Domain, Access and Architecture baselines.
This entry records approval, not implemented behavior, release acceptance or deployment.

CR-DEMO-14-ACCOUNT-LABEL-001 option A was explicitly approved on 2026-10-18: an independent
read-only Human login-account label projection and a dedicated minimum-read Keycloak client.
Stable Platform User IDs, original DTOs and profile permissions remain unchanged. The owning
[Access Control baseline](ACCESS_CONTROL_BASELINE.md) and [approved CR](../tasks/CR-DEMO-14-ACCOUNT-LABEL-001.md)
record the exact visibility and local activation boundary; implementation is still pending.

CR-S6-MODEL-REVEAL-001 and the Human's editor-reopen clarification permit an owner-only,
separately enabled saved-Key display in the existing model editor. See
`contracts/model-key-reveal.v1.md`; live activation remains separate.

CR-S6-MODEL-PERSISTENT-KEY-003 approves encrypted persistent model credentials and
same-form save/preflight before explicit test confirmation. Actual master-key creation
and deployment remain separately gated. See `contracts/model-credentials-persistent.v1.md`.

CR-S6-MODEL-FORM-002 (2026-10-11) explicitly approves the unified optional-Key form
and exact current execution qualification code/isolated validation. Existing security
and external approval gates remain. The subsequent bounded local deployment approval
covers verified 0071 and matching API load; real runtime admission remains separate.
See `contracts/model-configuration.v2.md` and the approved task CR.

This directory is the repository's canonical product and engineering baseline. It exists so
design and implementation work can proceed from repository evidence without relying on chat
history.

CR-PLATFORM-SIMPLIFY-001 A1–A4 was explicitly approved on 2026-11-06: consolidated navigation
entries, platform-managed login accounts and identity bindings through the Keycloak Admin API
(no operator Keycloak console use), a built-in changeable `admin`/`admin123` account without forced
first-login change, and hidden Platform Role UI with backend authorization retained. It supersedes
the conflicting navigation and administrator-setup rules noted in the UI, Frozen UI and Access
Control baselines. Scope: `docs/tasks/CR-PLATFORM-SIMPLIFY-001-20261106.md`.

## Authority

When sources disagree, stop and apply this order:

1. **P0 — Frozen Baseline and accepted ADRs**: this directory and `docs/adr/`.
2. **P1 — Figma Formal Boards**: file `P3nNWP4bZcvk4AezStR52E`, formal groups 10–85.
3. **P2 — Contracts and schemas**: versioned public contracts, OpenAPI and migrations.
4. **P3 — Current production code**: implemented behavior that is not contradicted above.
5. **P4 — Mock and test data**: examples and fixtures, never product definition.
6. **P5 — Model assumptions**: lowest authority and never a basis for product expansion.

An explicit approved exception is part of P0. The current exception is D01: use actual
fact/readiness states instead of undefined Business percentage progress while preserving the
formal surrounding layout. CR-S1-03-001 option A is the approved staged Outbox exception recorded
in the Architecture Baseline: role mutations persist events now; dispatch and the existing S1
retrofit remain separately tracked and do not waive final V1 gates.
CR-S1-AC-001 A1+A2 was explicitly approved on 2026-09-22. Its exact Data Scope and administrator
initialization/preservation rules are now in the [Access Control Baseline](ACCESS_CONTROL_BASELINE.md).
CR-S2-001 A1+A2 was explicitly approved on 2026-09-22: Business Version distinguishes immutable
Frozen candidates from Published releases, and the existing Designer may expose a bounded
`冻结用于测试` action. See the Domain/Product baselines, Frozen UI Rules and
`docs/tasks/S2-business-modeling-core.md`; no Runtime or Figma-file change is authorized.

## Baseline documents

CR-S6-C5-001 A1+A2+A3 was explicitly approved on 2026-10-08. It authorizes versioned
generic-plugin contracts, independently granted plugin permissions and additive platform
journal/Outbox persistence. It does not qualify Calendar, send notifications, grant execution
or rewrite Blueprint v1-v4. Scope and retained gates:
`docs/tasks/CR-S6-C5-001-generic-runtime-closure.md` and its execution record.

CR-S6-001 A1+A2+A3 was explicitly approved on 2026-10-04 at 04:51:11 UTC.
It authorizes bounded Model Registry/Platform/Agent policy metadata, independent
administration grants and additive platform persistence. Drafts remain unverified,
non-effective and unusable for model execution. Exact scope:
`docs/tasks/CR-S6-001-model-metadata.md` and `contracts/model-governance.v1.md`.

CR-S5-002 A1+A2 was explicitly approved on 2026-09-24. Opt-in Blueprint v4 distinguishes
Business-owned authorization requirements from exact-version live grants. Confirmation/freeze
never grants execution; legacy v1-v3 and unresolved references remain unchanged. Exact scope:
`docs/tasks/CR-S5-002-capability-authorization-requirement.md`.

CR-S5-001 A1+A2 was explicitly approved on 2026-09-24. It permits separate evidence-based TEST
publication/Agent availability, finite independently granted S5 actions, owner-only Conversation
and explicit entry policy. Frozen is still not Published; bootstrap grants and PROD gates stay
unchanged. Exact scope: `docs/tasks/CR-S5-001-test-publication-and-authority.md`.

CR-S4-002 A1+A2 was explicitly approved on 2026-09-23. Existing I02/I04/I07 dialogs may collect
bounded mandatory governed Binding fields; no new navigation, backend DTO, migration, dependency,
permission or operator-network admission. See UI Baseline and `docs/tasks/CR-S4-002-integration-configuration-ui.md`.

CR-S4-001 A1+A2+A3+A4 was explicitly approved on 2026-09-23. It permits opt-in Blueprint v3
Enterprise Capability runtime declarations, independently granted capability actions and mandatory
egress enforcement, the existing Psycopg driver's governed external PostgreSQL adapter use, and
the old S1 Identity/Organization atomic Outbox retrofit with separate delivery state. Exact scope,
compatibility, security and rollback constraints: `docs/tasks/S4-capability-integration-runtime.md`.
Existing versions/facts/grants remain unchanged; no new dependencies, PROD execution or S5.

CR-S3-001 A1+A2 was explicitly approved on 2026-09-23: a versioned typed runtime-definition
extension preserves Blueprint v1 and immutable snapshots; the Human Task action catalog adds
explicit independently granted actions without expanding existing grants or bootstrap authority.
See `docs/tasks/S3-workflow-runtime.md`. S3 is TEST-only; PROD and S4 remain excluded.

- [Product baseline](PRODUCT_BASELINE.md)
- [Domain model](DOMAIN_MODEL.md)
- [Architecture baseline](ARCHITECTURE_BASELINE.md)
- [Access Control baseline](ACCESS_CONTROL_BASELINE.md)
- [UI and Figma baseline](UI_BASELINE.md)
- [Frozen UI rules](FROZEN_UI_RULES.md)
- [Technology stack](TECH_STACK.md)
- [Dependency baseline](DEPENDENCY_BASELINE.md)
- [V1 definition of done](V1_DOD.md)
- [Execution protocol](EXECUTION_PROTOCOL.md)
- [Accepted ADR index](../adr/README.md)

## Change control

These files record decisions; they do not create new ones. A material change requires an
approved Change Request that identifies the rule, reason, affected contracts/UI/code/tests,
migration or compatibility impact, validation plan and rollback plan. Update the owning
baseline, related ADRs and acceptance evidence in the same approved change.

If P0, Figma, a contract or existing implementation materially conflicts, create a `CONFLICT
REPORT` containing exact source references, affected behavior, risk and available options, then
stop before choosing an interpretation or changing product behavior.

## Evidence used for this consolidation

- `AGENTS.md`, `CONTEXT.md` and `docs/PROJECT_STATUS.md`
- `docs/tasks/` foundation, S1 and Phase 3 spike records
- `docs/frontend/F9-*`, `docs/frontend/FROZEN-UI-RULES.md`, the current Figma mapping and route
  coverage
- Phase 3 Spike 2 and Spike 3 boundaries, results and immutable pin records under `spikes/`
- `THIRD_PARTY_MANIFEST.yaml`, `LICENSE_INVENTORY.md`, `THIRD_PARTY_NOTICES.md`, lockfiles and
  `infra/images.lock`
- accepted ADRs 0001–0007

Run `python tools/validate_baseline.py` after changing this directory or `AGENTS.md`.

## 2026-10-08 Channel authority continuation

CR-S6-C5-003 was explicitly approved: TEST local-notification-intent Channel metadata,
independent Human Platform read/create/update/publish/disable, immutable creator owner.
No automatic grants, external delivery, model-secret authority or Calendar qualification.
Exact contract: `contracts/notification-channel.v1.md`; implementation/evidence:
`docs/tasks/S6-channel-governance-20261008.md`.

## 2026-10-11 model re-enable exception

CR-S6-MODEL-ENABLE-001 option A was explicitly approved: independent Human Platform
`model_registry/enable` plus read, closed confirmation and TEST-only immutable revision /
Outbox transition. No implicit reactivation via edit or credential save. Actual database
migration, account grants, old-record enable and supplier calls are excluded from this
code/disposable-test approval. See the [approved CR](../tasks/CR-S6-MODEL-ENABLE-001.md).
