# S6 exact reference resolution and processing bridge

Status: IN_PROGRESS. Start 7b9363c942bde3b9994c749289e61b0d0c0a8545 on
codex/s5-remediation-real-test-delivery. Current parent continuation explicitly selects
reference resolution, qualification contract and connection to existing processing governance.
Use V1 plan delegated technical authority, CR-S6-002 current override/platform A1/A3 boundaries,
CR-S6-001 existing model read authority, AGENTS/P0 > P1 > P2 > P3 > P4 > P5.

## Concrete gap, scope and alternatives

0054 captures unresolved references; G1/G2 accepts legacy intent IDs only. Resolve actual
Model Registry and current egress policy under their existing independent read permissions,
plus exact local engine/processing descriptors. Do not create another model registry or
promote draft metadata. Define/test finite qualification correlation/expiry and connect
configured targets to the existing journal/kernel, including cancellation and receipt recovery.

Chosen 0055: new target/evidence receipt tables, backfill unchanged legacy IDs, future legacy
insert trigger, exact journal-target guard and retargeted journal FK. No old migration-file
edit, old journal payload rewrite, new grant or destructive backfill. Rejected alternatives:
fabricating old unconfigured captures to carry new meaning; duplicating the journal/state
machine; or claiming fixture qualification is real admission. Ordinary additive schema and
compatibility work is within the explicitly selected package and V1 plan authority. No
protected-path change is needed. Exact contract: content-admission.v1.md.

Only owned isolated fixtures apply DDL. Down must reject configured history rather than
remove it; operational rollback retains history and disables new composition. Preserve the
41 protected dirty paths and nine archived originals, previous logs and all old resources.
No install/pull/full engine startup, parsing/retrieval/model/Embedding call, generated real
credentials, resource/network/security change, provider/DSH Core edit, push/PR or PROD.

## Acceptance and meaningful outcome

- Actual stored Embedding/egress reference resolution, exact digest/revision/type/environment,
  current Human/read/ingest/File/model/egress checks; draft remains non-effective.
- Qualification is distinct from config/result; wrong provider/model/endpoint/dimension,
  expired/future/foreign evidence, reference drift/revocation and caller ready flags deny.
- Existing kernel/journal handles configured targets with atomic qualification receipt,
  duplicate/conflict, lease/unknown/no-blind-retry, cancel, old attempt/foreign generation,
  and read-only reconciliation with post-I/O authority/CAS checks.
- Migration preserves legacy identities/behavior and immutable history; negative downgrade
  and unknown-dependency tests; no startup DDL or live qualification source in real factory.
- Explicit synthetic positive seam has execution_allowed=false and no engine transport.
- Focused real PG/non-model regression, Ruff/mypy, baseline/workflow/lock and exact staged
  diff/protection checks. No unrelated test/assertion weakening or whole-file formatting.

New capability is server-side preflight with real registry resolution and recoverable
configured processing governance, not a new user-facing parsing or retrieval flow. No
new HTTP/UI action is planned. Report this distinction, not just test totals. After this
bounded package, real integration needs qualified artifacts/resources and exact admitted
Embedding/credential/budget/egress input; do not keep adding empty readiness layers.

## Sources and evidence

Read current AGENTS/baseline README, CONTEXT/protected historical PROJECT_STATUS, relevant
Product/Domain/Architecture/Access/Tech/Dependency/Execution/V1 DoD and ADR 0005/0006;
model governance, content lifecycle/configuration/processing contracts and active V1/S6
plans. New evidence: .local/s6-admission-20261004/. No previous evidence is rewritten.
Final handoff records exact commands, commits, changed files, migration application,
conflicts/limitations, real unavailable links and next minimum decision. Stop after it.

## Validation checkpoint, 2026-10-05 UTC

Focused final run: 196 PASS in 61.20 seconds, including 37 new tests (14 pure evidence
contract cases and 23 real PG/bridge/production-composition cases), overlapping the
existing 159 configuration/content/processing cases. First focused run retained 192 PASS
before four bridge-specific checks were added; no failed test/assertion was discarded.
Ruff and strict mypy PASS (seven changed Python files, including main); baseline PASS;
REST-only workflow boundary PASS (978 code files); uv offline lock check PASS (31 packages).
Full applicable backend regression is running, excluding the same four paused
provider/model groups. No real engine/model, frontend/browser, persistent restart or
SSO/human visual acceptance is claimed.

The original 41 dirty paths and nine archived originals hash-match. Existing PG/runner
IDs, immutable images, labels, namespace, memory limits and read-only source mount match
prior ownership evidence; only the guarded synthetic s1_identity_test fixture is used.
0055 is additive executable migration work under this package/V1 delegated scope, not
a rewrite of 0050-0054 or a business/old/persistent database deployment. No startup DDL.
Its target table/legacy backfill/insert trigger and FK/guard are tested in up/down/up;
unknown dependent view and configured history reject downgrade atomically. Fixture
teardown explicitly removes its own new admission receipts and 0053 journal before
bridge teardown; that is not an operational data-retaining downgrade. Normal rollback
disables the new composition and retains all schema/data/history.

Plan scope includes the new content-admission contract and small continuation notes in
the two existing internal content contracts, plus this task and V1 plan. Implementation
owns four new modules, two test modules, main.py and the 0055 pair. No existing state
transition kernel, legacy repository, permission catalog/middleware, public API/UI, model
registry or provider source is changed. No alternative engine or new dependency is built.

Live qualification remains unavailable by construction. A test source returns only
contract_fixture evidence; its provider/dimension/receipt data is synthetic and all
admission rows/statuses retain execution_allowed=false. Actual registry resolution is
not verification of model dimensions or permission to send content. Existing Model
Registry drafts remain unverified, non-effective and runtime-ineligible.
