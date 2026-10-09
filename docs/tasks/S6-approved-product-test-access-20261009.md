# Approved product TEST access — 2026-10-09

Status: **PASS_WITH_LIMITATIONS — submission entry ready; actual grant pending Human execution**.
Branch `codex/s6-c5-runtime-20261008`, base `f9cee97`. This task supersedes the untested
helper draft noted in the logout checkpoint. It does not claim the 25 grants are applied.

## Authority and boundaries

The Human approved P1–P4 plus P5 at 08:41 UTC, message
`Sentinel_10a267aa86c08191855ec7bb21493f06`. The coordinator then explicitly requested
completion of the finite helper, exact identity verification and a minimal submission
through the Human's own signed-in product, with review and readback. This temporary local
operator entry is limited to that approved operation; it adds no permanent product navigation,
formal board change, new backend endpoint, permission action or offline grant authority.

Sources: AGENTS; baseline README/Access/Architecture/UI/Frozen UI/Execution; ADR0003;
access-control.v1 and role-catalog.v1; formal role/permission mapping; existing public
Role/Policy APIs; real-product repair and logout task records. P0 > P1 > P2 > P3 > P4 > P5.
Preserve original protected41/dirty42/archives9/locks5/backups2; explicit staging only;
no credentials, paid call, external notification, bootstrap modification, push or PR.

## Identity evidence and operator entry

The original approved named-Human binding result was matched to current platform facts
using a read-only transaction on the dedicated 55434 database. At **09:01:33 UTC**, both
known Human/provider bindings remain exact and enabled. `local-access-admin` retains
46 original TEST administration actions; `local-model-tester` has zero Platform roles.
No existing Business-role assignment or provider execution was found. Stable target IDs
are in ignored operator evidence, not committed as customer identity data. Evidence:
`product-grants-identity-preflight.json` and the earlier named binding result.

The current verified target's exact UUID is supplied in the approved operator link:
`/security/platform-roles?approvedProductTestAccess=<verified-target-UUID>`.
The existing authenticated role page opens the local review modal. Outside DEV, the
exact local web origin, configured local realm/client and API mode, the entry fails closed.
The backend verifies the caller on every operation. The selected UUID is not authority:
`/access/session` must resolve a current Human with that exact ID, and existing server
permissions must admit each create/policy/assignment request. A target belonging to another
Human, Service caller, expired login or tester without role-administration authority fails.
No password or bearer is read by the agent; the existing application HTTP boundary uses
its current memory session normally. Nothing mutates on module import or review opening.

The review shows the target label and stable UUID, every resource/action/scope and one
explicit submit button. Actual approved plan: 25 **Platform ALLOW / TEST** policies:

| Resource | Actions | Scope |
| --- | --- | --- |
| business_definition | create | all |
| business_definition | read, update, propose, confirm, bind, freeze | self_owned |
| agent_definition | read, create, update, freeze | all |
| model_registry | read, create, update, disable | all |
| model_policy | read, create, update | all |
| knowledge_asset | read, create, update, ingest | all |
| file | read, create | all |
| plugin_manifest | read | all |

Business/version qualifiers are null and resource-ID lists empty, matching the approved
Platform plan. Existing DENY still wins. No tester membership, original bootstrap-role edit,
PROD, publication, credential use/provision or Provider execution is included.

## Submission, readback and failure handling

The helper creates only `local-product-test-20261009`, reads empty policies/membership,
writes the exact plan with current optimistic policy version, rereads it, and assigns
only the verified current Human. It then rereads policy/member records and 11 current
server advisory decisions, with a final stable-version read. Review displays the real
ALLOW/DENY responses without treating policy presence as universal effective access.
SELF_OWNED and business requirements still need actual targets; collection advisories do
not certify those operations. The original administration role/policies remain untouched.

Each await is fenced by the current identity generation. Duplicate submit is blocked;
unknown writes, same-code role, concurrent policy changes or unexpected members fail
without blind retry, overwrite, adoption or silent cleanup. These existing APIs are separate
transactions: partial history can remain. The helper cannot lock out other authorized
administrators across the entire sequence and does not claim atomic batch grant. Current
version/final readback must agree before success. Any subsequent administrator edit is a
separate authorized change. Retain the role/assignment IDs and inspect uncertain outcomes.

Rollback is a separate explicit operator operation through existing public APIs. It first
checks the exact role code/description, 25 policies, target and recorded sole membership,
then revokes only that assignment and disables the role. It preserves role/policy/member
history; no database down or deletion. Unexpected concurrent changes stop rollback.

## Validation

- **1211 Web tests / 108 files passed**; 22 focused helper/review tests cover exact finite
  plan, Human target, no opening writes, identity replacement, current DENY, partial failure,
  repeat protection, concurrent drift, result display and scoped rollback.
- Nonincremental TypeScript, scoped ESLint and production build passed; existing chunk
  advisory remains. Ruff and baseline/diff validation passed.
- Isolated ARM PostgreSQL test passed using existing authenticated HTTP Role/Policy APIs,
  actual persisted principals/policies and Casbin. It validates all 25 permitted TEST
  combinations with typed synthetic resources; denies tester, PROD, Business-domain and
  foreign/missing SELF owner; proves DENY dominance, omitted sensitive/publish actions,
  preserved bootstrap policies, audit records, and revoked membership with history retained.
  This is synthetic integration evidence, not actual named-Human grant execution.
- At **09:10:54 UTC**, verified-TLS public probe fetched six running modules with expected
  helper/logout markers (all 200). Native anonymous logout returned the exact `/login`
  URI and one matching state (302). Evidence: `product-grants-public-delivery.json`.
- Browser/visual and signed-in grant submission remain Human steps; no CUA/browser automation.
  The historical 55432 container operation was neither inspected nor changed by this task.

## Logout continuation and next ready

Human message `Sentinel_43df4ef732a88191b5d037a941f309b0` confirms the current complete
logout works, and requests removing the second native confirmation. Record this as Human
functional evidence for `f9cee97`, not comprehensive visual or old-token proof. The running
login page includes the same-SSO-client impact warning; the native confirmation template
was not changed. A session-scoped RP logout can also end clients attached to that SSO
session; no realm-wide/all-device logout is invoked.

Removing ordinary confirmation via standard ID-token hint requires retaining a new token
in volatile runtime memory; the coordinator explicitly requires confirmation for that
storage difference. The exact proposed change is
`CR-S6-AUTH-LOGOUT-001-id-token-memory.md`. It is not implemented by this checkpoint.

Next ready: Human opens the exact target link and submits the already approved plan;
re-read actual named-user policies/assignment/audit and endpoint matrix after submission.
Separately confirm the narrow ID-token-memory logout proposal, then implement and test its
normal one-click path. Do not repeat the 25-policy approval request.
