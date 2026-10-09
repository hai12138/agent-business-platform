# S6 — five exact model credential permissions

Status: **PASS_WITH_LIMITATIONS** — local operator submission is ready; actual named-Human
grant application must be confirmed by the submission result and subsequent readback.

## Authority and bounded operation

Human `Sentinel_c6f80eb4f8808191bba1eecd6dd463ad` explicitly approved at 2026-10-09
09:55 UTC the five permissions in `Sentinel_feb8b323d0f481918c82e617265c6b9e`:
only local-access-admin, only the selected TEST Registry, using an independent role that
is not shared with tester. The exact stable IDs remain in the approved operator link and
ignored evidence, not committed as customer identity data. No fee/probe/runtime approval
is implied; only the Human may enter the real Key in the trusted product page.

Branch `codex/s6-c5-runtime-20261008`, entry `8f09ef1`. Sources: AGENTS, baseline
README/Access/Architecture/UI/Frozen UI/Execution, CONTEXT and protected PROJECT_STATUS,
ADR0003, `contracts/access-control.v1.md`, `contracts/model-credentials.v1.md`, role/identity
contracts and mapping, existing product-grant and local-model CR records. The existing
Source-of-Truth order and explicit-path local-commit protocol remain controlling.

The temporary DEV-only operator link is:
`/security/platform-roles?approvedModelCredentialAccess=<approved-Human-UUID>&registryId=<approved-Registry-UUID>`.
It opens a separate review modal in the existing authenticated role page. The same exact
local HTTPS origin, configured realm/client and real API mode gates apply as for the earlier
product helper. Link IDs select the reviewed target; they never confer authority. The
server independently checks the current Human and permissions for every request.

The review shows both IDs, actual model name/provider/model ID and current TEST revision.
Import/open/inspect performs no write. Clicking the explicit submission button creates
only `local-model-credential-test-20261009`, containing exactly these Platform ALLOW
policies, each TEST and `explicit_resources=[approved Registry ID]`:

- `model_credential`: read, provision, use, revoke.
- `model_registry`: test_connection.

No new parent Registry read/update, ALL/SELF scope or other model is included. The grant
follows the stable Registry ID including future revisions; credential commands still
enforce current revision, generation and owner. Existing shared product role, both its
members, bootstrap policies, Business authority and PROD remain untouched.

## Readback, race and failure behavior

The operation binds the two IDs, verified Human/session generation and reviewed current
metadata. It rejects absent/foreign/disabled/PROD/historical models, unreviewed submission,
same-code roles and metadata drift. It creates a fresh role, confirms empty policy/member
lists, writes the five policies with optimistic version checking, rereads them, and assigns
only the verified current Human. It rereads exact policies, sole assignment, active role
and current version before reporting completion.

Five advisory requests carry the precise Registry resource ID. Their actual ALLOW/DENY
results are displayed without granting extra permissions to turn them green. With no
credential child, read/provision can allow while generic use/revoke/test_connection deny.
The internal first-provision path separately requires explicit use permission; prospective
ownership cannot satisfy SELF. Existing parent read/update intersections and DENY remain.

Every await checks session/lifecycle state. A synchronous attempt lock prevents duplicate
writes; unmount cancels later steps and the busy modal cannot be dismissed. Unknown writes,
403/409, identity changes and unexpected policy/member/version drift stop without retry,
overwrite or cleanup. Separate public requests are not an atomic multi-step transaction;
partial records remain for inspection. Subsequent authorized edits are separate changes.

This helper does not call a credential write/read endpoint, connection-test endpoint,
Provider transport or execution-admission API. The user returns to the model form for Key
entry. Five grants alone do not approve price, ceiling, probe contents, destination,
execution policy or runtime activation.

## Validation and preservation

- **1300 Web tests / 113 files**, including **56 focused helper tests**, PASS.
- Nonincremental TypeScript, scoped ESLint and Vite build PASS; existing chunk advisory.
- Five isolated ARM PostgreSQL/ASGI/Casbin tests PASS: exact policies/member, preservation
  of the shared 25 policies and both members plus original administration policies,
  tester/foreign-model/PROD/Business/DENY negatives, absent-child advisories, denied first
  provision with missing/SELF/DENY use, synthetic provision/revoke and assignment revocation.
  No Provider transport was configured; connection-test table remains empty; persisted
  metadata/events contain no synthetic secret. Ruff/format PASS.
- Independent read-only review found no confirmed P0/P1/P2 in this helper slice.
- Actual isolated Mac Chrome 154.0.8037.99: **three groups PASS**, using production
  review/operation modules and synthetic loopback HTTP only. At 760x600, five rows and the
  submit action remain reachable; opening is read-only; held create blocks repeat clicks,
  Escape and close; exactly one role/policy/assignment mutation sequence; two ALLOW and
  three DENY advisories displayed faithfully. No credential or test POST. Source hashes
  match; generated screenshots and the 23-request summary stay ignored.
- Anonymous verified-TLS public module probes at **2026-10-09 10:03:06 UTC** returned
  200 and all three new helper/entry markers from the actual running acceptance instance.

Generated evidence remains ignored. Original protected41/dirty42/archives9/locks5/backups2
must match before and after checkpoint. No dependency, baseline permission, contract,
migration, token handling or existing grant changes; no real credentials, paid calls,
external notifications, push or PR. The separately reported SSO retry issue belongs to its
own repair checkpoint, not this grant operation.

## Human steps and exact rollback

Open the approved link as the nominated administrator, compare both stable IDs and the
five listed policies, then submit once. Retain the displayed role/assignment/version and
actual advisory matrix. An unconfirmed result is a stop-and-readback condition, not a
reason to repeat. Reopen the model's API Key dialog after success; test admission may remain
unconfigured. Actual grant completion and user-facing acceptance are not inferred from
the synthetic tests.

If rollback is separately requested, first inspect the recorded new role and assignment
through existing public Role/Policy APIs. Require the exact new code, five policies for the
same Registry and sole approved Human member. Revoke only that recorded assignment via
`DELETE /v1/platform-roles/<new-role>/assignments/<recorded-assignment>` and, after rereading
its retained disabled membership with unchanged policies, disable only that new role via
the existing lifecycle API. Preserve history. Unexpected extra members or policy drift
requires review; do not run the older 25-policy helper rollback or modify the shared role.

Next ready: Human submission and exact persisted grant/advisory readback; actual model
execution remains behind its independently approved fee/content/runtime gates.
