# S6 shared TEST model credential integration

Status: **PASS_WITH_LIMITATIONS — shared integration checkpoint; manual real-model work continues**.
Task branch: `codex/s6-c5-runtime-20261008`. Entry `7597183`, following integrated preparation
`a054797`, implementation `6337d91`, authority/recovery fixes `7597183` and finite Runtime
qualification `48a12e6`. This record supersedes the isolated record's unintegrated status.

## Authority and scope

The coordinating Human approved CR-S6-LOCAL-MODEL-001 A1+A2+A3 and requested model/manual
entry priority. Shared writes belong to this sole integration owner. Sources: AGENTS,
baseline Source-of-Truth order and Access/Architecture/UI/Frozen UI/Execution/DoD,
CONTEXT/current task records, formal V1/S6/S7 plan, CR/model credential/governance/access
contracts and existing OIDC/bootstrap/Provider sources. No baseline or contract conflict
was resolved by assumption. No dependency, Figma layout, bootstrap grant or original
migration was replaced. 0060 Runtime drafts remain unapplied and outside this checkpoint.

Owned changes: authorization catalog/facts/advisory/middleware; main and explicit HTTPS
launcher; credential first-provision authority; 0061 migration/runner; integration tests;
Web first-provision hint; contracts/access baseline/migration notes and preparation records.
Original 42 dirty/41 protected paths, 9 archives, 5 locks and 2 historical backups are retained.
Four Provider drafts have not yet been changed. No push/PR, browser/CUA, real secrets,
paid model call, external notification or old-volume operation occurred.

## Result and rules

- Five independent Human TEST actions; no automatic grant. Registry stays ownerless,
  child owner comes from SQL. First provisioning checks ALL/explicit-ID read/provision/use
  with owner=None. Service/foreign owner and generic missing-child use fail closed.
- Exactly five HTTPS credential routes retain current authentication and transaction latch.
  Outer buffering is 16,384 bytes; success, authentication/authorization, oversize, handler,
  rollback and final-commit failure responses are code-only/private as applicable.
- Seven non-secret metadata tables have source/atomic/history/TRUNCATE guards. Explicit
  transactional up/down; RESTRICT late dependency failure restores every table/constraint/
  trigger. No migration at startup, secret column, fake integration or synthetic real label.
- Default factory remains unconfigured. Explicit launcher verifies normal runtime TLS
  before assembly and forces one loopback process, no reload/proxy/access log. Health and
  secured OpenAPI are attached to every factory instance. No actual server has been started.
- Disabled models retain authorized state/revoke/history reads, while new provision/tests
  remain blocked. Staged material requires independently committed binding before use;
  process restart requires Web re-entry. TTL is a validity limit, not guaranteed memory erasure.

## Validation and evidence

All database tests used the existing isolated ARM synthetic fixture via the approved local
wrapper; fixtures were serialized. First shared suite: **346 PASS** (real PG/latch/HTTP,
credential unit/authority/repository, launcher/health and access regressions). Added guards:
**48 PASS** credential PG/ingress suite (overlaps 39 tests from the first run; do not sum as
independent tests). Web: **111 PASS**, TypeScript without incremental writes, scoped ESLint
and production build PASS; existing chunk warning only. Strict mypy **19 files PASS**.
Scoped Ruff, pure preflight, baseline validator and final protection check recorded at commit.
Existing model governance domain/HTTP regression: **38 PASS**.

Actual populated 0061 backup/restore: seven tables equal (owner/generation/binding/test =
1 each, test revisions 3, receipts 2, Outbox 4); history reads and immutable guards preserved;
new session unavailable until explicit re-entry; next sequence advances. Retained dump SHA-256
`5dc831aab03d46f812d5880810c9d53292488f90e8ed3a1cb974d43883218e2a`.
Evidence is ignored under `.local/s6-c5-runtime-20261008/`: model-shared-pg-final,
model-shared-extra-pg, model-shared-static-final, model-web-{tests,types,lint,build},
model-backup-restore-evidence and model-governance-regression. No fixture secrets or machine
paths enter committed documents.

Independent read-only review closed two P2 findings (prospective SELF ownership and disabled
history-read hints), with no remaining confirmed P0/P1/P2 in that boundary. Launcher health
registration P2 was fixed and socketless-tested. Review did not itself run PG; root's test
results are the execution evidence. SQL review recommended the extra rollback/NULL cases,
which passed. No human visual, actual certificate trust/login, live provider or V1 acceptance.

## Remaining work and next ready

Continue approved Provider/Analyst development: durable budget/attempt reservation and
unknown accounting, exact current authority/credential/admission, destination/TLS guard,
job-bound real_provider evidence and receipt source checks, explicit same-process worker.
Use synthetic transport to validate; real calls remain unarmed. The existing Analyst only
accepts test_adapter and current connection tests only synthetic_transport; do not relabel.

Concrete local route: HTTPS Web → same-origin /api → HTTPS API, browser → HTTPS Keycloak.
Suggested isolated ports 19443/19444/19445 and 55434/55435 are unverified. Complete closed
startup/profile/proxy/identity preparation before operator approval; actual controlled names,
certificate trust, fresh resources, nominated Human/grants and supplier/tariff/budget/egress
need precise operator decisions. No Calendar or additional Runtime expansion is required
for this bounded manual-test slice. Do not claim the user can test a real model yet.

## Recovery provenance addendum

The successful retained recovery run is now linked to checkpoint
`9d6823434d918352717fb9ef865142185c7ffe58` in ignored
`model-backup-restore-provenance.json`. The run occurred before commit, on base 7597183
with the subsequently committed 0061 implementation; the addendum verifies the current
bytes equal the commit. 0061 up SHA-256:
`75bd37fe942f7fea24669dd7677a88256cccfa0327f7c99cee140c7043599874`;
down SHA-256: `aac91660e2befbebf5c9a2ac08b191ddace0dcfd2530801d93f2ab1612cda5ac`.
It records the successful wrapper command/time, retained script/log hashes, exact Docker
pg_dump/createdb/pg_restore argv, seven per-table comparisons expanded from the executed
ordered-array dictionary equality, and semantic assertions. Individual subprocess stdout
was captured but not separately retained; this limitation is explicit. No dump was read
or transmitted and no database operation or test was repeated for this addendum.
