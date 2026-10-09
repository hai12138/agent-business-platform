# S6 — TEST role matrix and model-grant diagnostics

Status: **PASS_WITH_LIMITATIONS** — bounded repair; full granular role authoring remains
unimplemented. Entry `8bc55e4`, branch `codex/s6-c5-runtime-20261008`.

## Authority and sources

The coordinator relayed the Human's failed model-grant review and disabled role controls,
and explicitly requested UI/adapter repair using existing public APIs. Sources: AGENTS,
CONTEXT and protected PROJECT_STATUS, baseline README/Access/UI/Frozen UI/Execution,
ADR0003, access-control/model-governance/model-credentials contracts, O10 mapping,
ACCESS_CONTROL_INTEGRATION and the approved five-grant/SSO task records.
P0 > P1 > P2 > P3 > P4 > P5, explicit-path local commits and original protection apply.

## Verified cause and bounded behavior

A narrow read-only check at 10:19:40 UTC found the approved Registry disabled at revision 2,
no same-code five-grant role, and ALLOW records for reading the Registry and role directory.
This is a local disabled-model guard, not evidence that the Human lacks read authority.
A second narrow read at 10:28:14 confirmed the immutable disable event at
**2026-10-09 10:07:26.798108 UTC**, authored by the nominated administrator. The replacement
Registry was created at **10:07:54.246066 UTC**, TEST, enabled revision 1, Chat/cloud, expected
provider/model/endpoint. Exact IDs and model names remain only in ignored operator evidence.
No credential fields were read; credential-generation and Provider-claim counts were zero.
The Human separately confirmed intentional disable and replacement; no error is inferred.

The public metadata contract has no enable operation. PUT retains `current.disabled`, and
the database prevents disabled-to-enabled transition. New Registry creation is supported;
restoring the old identity would require an independently approved contract/state change.
The old resource-specific approval is not transferred to the new Registry. A later approved
broader TEST administrator role is a separate task/checkpoint. No real grants were written here.

The helper now distinguishes current Human mismatch, role-directory failure, duplicate role,
model read failure, disabled current revision, historical revision and wrong environment.
Only bounded local diagnostics are shown; arbitrary server bodies remain hidden. Failed
reinspection clears the earlier reviewed snapshot. Import/open/check is read-only; disabled
model keeps submission blocked. Apply errors still report uncertain partial records, because
the public role/policy/assignment sequence is not an atomic multi-request transaction.

The original administrator has all/TEST policies and policy-update ALLOW. The matrix had
hard-coded `default`, falsely treating TEST itself as unsupported. It now derives the one
existing environment, displays it in the existing detail/impact view and retains it on PUT.
Empty roles retain the explicitly displayed pre-existing default behavior, never guessed TEST.
The finite security action mapping is unchanged. DENY and other actions remain intact.
Save rechecks permission, full snapshot/version and session generation; a synchronous UI
lock blocks double submission. Session replacement clears the reviewed matrix and changes.

SELF, explicit-resource, organization, Business-conditioned or multiple-environment roles
remain read-only in this simplified matrix. The existing impact view displays their exact
action/effect/environment/scope/resource conditions. This does **not** satisfy complete
granular role editing, nor add model/other menu actions to the coarse matrix. A reviewed
precise editing interaction preserving scope/environment/effect is the remaining UI gap;
no invented editor, flattening, or blanket button enablement is included.

## Validation and boundaries

- **1327 tests / 113 Web files PASS**, including 58 focused tests after the extra TEST
  HTTP-serialization case; nonincremental TypeScript, scoped ESLint and Vite build PASS.
- Independent source VM/review: no confirmed P0/P1/P2. It exercises TEST persistence,
  DENY/other action preservation, mixed/SELF/explicit refusal, version/session races.
- Five actual isolated Mac Chrome groups PASS at **10:30:05 UTC**, on synthetic loopback
  HTTP and production React modules. Disabled revision 2 causes zero mutation; TEST/all
  can edit and preview; the one PUT preserves TEST/DENY/other rules; SELF/explicit/mixed
  remain accurately read-only. At 760x600, preview and controls remain reachable. Fifty
  synthetic requests, six ignored screenshots, source hashes captured, services closed.
  The initial harness selector mistook the amber status for an alert; correcting the
  selector required no product change. This is not real-grant or Human visual acceptance.
- Baseline/diff checks and protection hashes PASS: 41 protected, 42 dirty snapshots,
  9 archives, 5 locks, 2 backups; ignored evidence retained.

No backend,
permission catalog, contract, migration, dependency, baseline or real data modification.
Protected paths, archives, locks and backups remain preserved; no push or PR.

Next ready: separately approved independent TEST administrator grant plan and its user
submission/readback, then exact granular-editor scope. Actual model execution retains
Human/owner, current revision, budget, provider admission and runtime gates.
