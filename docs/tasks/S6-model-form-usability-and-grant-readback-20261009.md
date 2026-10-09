# S6 — model form usability and grant readback

Status: **PASS_WITH_LIMITATIONS**. Branch `codex/s6-c5-runtime-20261008`, base `489263e`.
Authority: Human's 09:21–09:23 model-dialog feedback and supplied screenshot; coordinator's
explicit basic-fields/advanced-options/inline-validation/Key-next-step scope. Sources:
AGENTS, baseline README/Architecture/Access/UI/Frozen UI/Execution, current model-governance
and model-credentials contracts, M01/M02/M05/M16/M17 frontend mapping, product-repair task.
P0 > P1 > P2 > P3 > P4 > P5. No contract, permission, schema, protocol or dependency change.
Protect original41/dirty42/archives9/locks5/backups2. No production/push/PR, real Key/token
inspection, paid request or notification. Independent writer owns only the listed model
components/styles/tests in an ignored worktree; main writer reviews and imports explicitly.

## Actual permission readback supersedes earlier pending observation

The Human confirmed submitting the approved helper at 09:31 UTC,
`Sentinel_fdbaa97cb75481919ca488ea2ab31fac`. Independent read-only verification at 09:33:14
reported exact **25/25** policies, TEST Platform ALLOW, 19 ALL plus 6 Business SELF_OWNED,
current policy version **2**, original 46 management grants retained (71 for the admin),
no DENY. `business_definition/read` at 09:31:21 is ALLOW/filtered_query. The previous
09:29:56 pending observation remains historical; do not ask for repeat submission or
attribute later 403s to these 25 absent grants. Actual remaining routes need separate facts.

## Second member provenance — no automated revocation

At 09:36:54 a dedicated database READ ONLY query confirmed two active members of the
approved product role: the intended `local-access-admin`, created 09:29:59.018188 UTC,
and `local-model-tester`, created 09:30:37.853918 UTC. These names resolve from the earlier
explicit named-account/platform-binding evidence; no Keycloak credential/config read.
Exact UUIDs and role/assignment IDs remain in ignored operator evidence.

Each retained assignment Outbox event was joined to authorization decisions with the same
PostgreSQL inserting transaction (`xmin`) in this fresh snapshot. The second event matches
one Human decision: actor **local-access-admin**, `platform_role_assignment/assign`,
target the exact product role, **ALLOW**, policy version **2**, 09:30:37.847947 UTC.
The first intended assignment similarly matches the admin at 09:29:59.009882 UTC. This
establishes a separate authorized command roughly 39 seconds later, not a tester self-grant.
This transient transaction correspondence is diagnostic evidence, not a new public audit API.
Evidence: ignored `product-grants-member-origin.json` plus source authorization transaction.

The supported command is `POST /v1/platform-roles/{role_id}/assignments` with an exact
`platform_user_id`; code has no batch fan-out. The helper checks current Human equals its
expected target, calls assign once with that target, and refuses existing same-code roles.
Its exact-target/no-tester tests already passed. A repeated helper invocation cannot add
the tester to the existing role. General role assignment UI can assign separately selected
users via the same command. Neither the retained Outbox nor decision schema records browser
click origin or HTTP path, so **the evidence cannot prove a particular manual UI click**.
No raw application/access logs, Human token or cookie was inspected to bridge that gap.

The second member is outside the original narrow helper approval, but the evidence does not
show helper-caused over-grant. Preserve the assignment pending Human confirmation of the
later admin operation; do not revoke a potentially intentional manual grant, repeat the
helper, disable the shared role or weaken its exact-member rollback checks. Existing grants
remain effective despite the later membership change. No permission data was mutated here.

## Model form delivered

Imported seven explicit component/style/test files from independently reviewed worktree
commit `c951cb8747417bc3f015f5c58756349f2ff5c233`, based on `b1f90c2`, without overwriting
subsequent auth work. Basic fields are provider, model ID, name and API endpoint; defaults
are editable DeepSeek metadata examples consistent with the existing deepseek-chat/1
adapter's bounded model. Advanced environment/type/credential reference stays folded.
TEST defaults; initial audit reason is explicit fixed text, later modifications still need
reason. Validation appears on blur or submit, not on opening. Save is single-flight and
opens credentials for the exact returned Registry ID/revision; cancel never saves drafts.
Credentials retain separate authority, TEST volatile memory, expiry and test admission.
No provider support is inferred from metadata. Unknown admission is shown as unconfirmed,
not unconfigured. Initial and replacement provision both require use authority server-side.

Mac Chrome ran actual React components against explicit synthetic HTTP fixtures, isolated
from Human SSO and Provider. Six groups passed: four-field defaults/no initial errors;
blur/submit blocked invalid writes; 780x620 advanced form/footer; Key initial scrollTop=0
and bottom controls above footer; exact returned Registry/revision with denied Key/test
permissions; cancel/no Provider request. New-model dialog measured 620x667. Main writer
inspected four screenshot states, including the repaired top and bottom Key view. Evidence
in ignored `.local/model-form-usability-20261009/`: `visual-result.json`,
`01-create-desktop.png`, `02-advanced-short-viewport.png`, `03-key-step-permission.png`,
`04-key-step-bottom.png`. These are actual browser UI evidence with synthetic data, not
Human visual approval, real credentials or real Provider connection.

After main import: **1246 tests / 110 files**, nonincremental tsc, scoped ESLint and build
passed. Existing large-chunk advisory remains. Independent read-only review found no
confirmed P0/P1/P2; whitespace and obsolete copy observations corrected. At 09:41:04 UTC,
verified-TLS anonymous reads of the actual running 19443 launcher confirmed Registry,
Credentials, preset, stylesheet and retained logout modules all 200 with expected markers.
Baseline, diff and protected-path checks are required for this checkpoint. Rollback only
reverses these seven UI files; metadata, credential history and grants remain intact.

## New refresh-login defect — diagnosed, next bounded fix

Human `Sentinel_fe45c5a0a0e08191bcec76e689517ab4` reports refreshing forces password login.
Source and independent review confirm: memory access token naturally resets on document
reload; VerifiedIdentityGate sends the unauthenticated document to `/login?reason=session`;
RealLoginView starts Code+PKCE; `OidcLogin.prepare` unconditionally sets `prompt=login`.
Thus a still-valid Keycloak SSO session is also forced to reauthenticate. This is distinct
from hint loss (which affects native logout confirmation) and from product permission 403.

Next fix within the existing authorized repair: ordinary bootstrap omits `prompt`, retaining
the fixed issuer's existing SSO behavior and full Code+S256/state/iss/platform-Human checks.
Explicit logout re-entry must force `prompt=login` using **explicit entry intent OR shared
logout pause**, so another tab clearing the shared pause cannot remove account-switch
intent in an already displayed logout page. Do not use prompt=none, persist bearer/ID
Token, add cookie/BFF/scope, extend TTL or bypass provider expiry. Clarify the logout CR's
mandatory prompt wording to this logout-reentry context. No new approval is needed for
this existing authentication repair. This checkpoint records diagnosis; the parameter
change is **not implemented yet**.

Required follow-up regression: reload/new tab, explicit logout, back/forward, cross-tab
pause clearing, callback/state/issuer/expiry, stale exchange/Human results and failure
without automatic loops. Real SSO-cookie reuse needs Human/browser evidence; anonymous
probes or mocks cannot prove it. Ordinary refresh may briefly redirect through IdP; do not
promise zero navigation. Human confirmation below closes the later tester-assignment question. Next ready: bounded refresh fix,
actual remaining 403 routes and Human one-click/logout acceptance, with no repeat grant.

## Later Human confirmation closes the member question

At **09:41 UTC**, `Sentinel_9800efdd262881918f05ebd9ca08efaf` answered “是的” to
`Sentinel_16fb3224ffa88191a2ccdaeb400f9e9e`, which explicitly asked whether they manually
assigned the product TEST role to local-model-tester. The later admin assignment is
therefore confirmed intentional. Preserve both current members; no revocation, extra grant
or helper repair is needed. The earlier pending paragraphs describe the investigation
before that answer; this confirmation resolves the scope question.
