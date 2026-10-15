# S6 bounded owner-requested model Key reveal

Status: SYNTHETIC_VALIDATED; taken over and committed by BACKEND-CLOSURE-20261015.
Real activation excluded; trusted composition still defaults `reveal_enabled=false`.
Drafted on: codex/s6-c5-runtime-20261008 at 3add19e528ae2b67459988b12071e4657ad0c091.
Committed on: codex/backend-closure-20261015 after 7038f05.

Takeover corrections: the explicit reveal response now also carries
`X-Content-Type-Options: nosniff` as this contract requires, and the existing OpenAPI
inventory test names both reveal routes, the closed literal-true reveal body and the
secret-free status schema. Formatting/import order only otherwise.

Validation (synthetic only): reveal plus existing credential/API/ingress tests 198 passed;
full API suite against a disposable PostgreSQL 16.15 with 68 fresh migrations 3022 passed,
33 skipped, 1 failed (`test_local_test_admin_grant_plan`, identical at the pre-change HEAD,
recorded as B19); strict mypy clean; ruff clean on changed files; web tsc, eslint and
Vite build pass; vitest 1871 passed, 4 failed (identical at the pre-change HEAD, recorded as
B18); baseline validator PASS. No browser, real Key, Provider, target DB or server action.

## Approved exception — CR-S6-MODEL-REVEAL-001

The Human explicitly requested viewing the complete stored Key for later comparison.
The delegated continuation authorizes a minimum contract, API, same-form UI and
synthetic positive/negative tests. This is the explicit narrow exception to the earlier
no-plaintext-read rule, not a silent reinterpretation. Implementation defaults off;
actual account capability and deployment require a separate Human decision.

Only the immutable credential-saving Human, currently enabled and authorized to read
and update the exact TEST model and read/use its credential, may explicitly reveal its
current unrevoked generation. Existing menu, scope, DENY, session and owner invariants
remain. No new permission action, role, grant, schema, MFA or approval product is added.
Default list/edit/status remains non-secret. Secret response serialization is limited
to the dedicated explicit route, with no-store/redacted errors and no logs/telemetry.

Browser plaintext is transient and separate from the replacement-Key input. Hide,
close/cancel, model/revision/session/generation change, dirty edits and unmount abort
pending reads and clear it. Fixed masking is never sent as a replacement Key. No
localStorage/sessionStorage, persisted browser cache, suffix or secret-derived hash.

Sources: AGENTS, canonical README/P0 order, CONTEXT, protected PROJECT_STATUS,
Architecture/Access/UI/Frozen UI/Execution baselines, existing model contracts,
M01/M02 Figma mapping and the Human's exact continuation. Existing Provider, monetary,
egress, TLS and real-account gates remain; no Figma file or unrelated module change.
All 46 pre-existing dirty files and other worktrees are protected by private hashes.

## Validation and stopping

Use only synthetic Keys, mock ports/HTTP and isolated browser transport. Never read,
reveal, screenshot or migrate the user's actual Key. Run affected existing unit tests,
new reveal permission/lifecycle/no-leak tests, narrow lint/type/build and baseline
validation. No target database, server restart, real feature enable or Provider call.
The authorized short network fact check reads only sanitized system proxy/DNS/process
metadata; no secret network files/logs, connections to denied addresses or setting changes.
Detailed host facts belong in the ordinary task reply, outside repository documentation.

Stage only owned files, inspect complete staged diff and checkpoint locally. No push,
PR, reset/clean or protected changes. Stop after this code-and-synthetic handoff; real
activation and any network resolution/trust changes are separate approvals.
