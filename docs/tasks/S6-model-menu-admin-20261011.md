# S6 V1 model menu, deployment admin and probe readiness

Status: implementation checkpoint; actual approved promotion/loading tracked separately below.
Branch: codex/s6-c5-runtime-20261008. Authority: CR-S6-V1-MENU-ADMIN-001 and explicit
Human approval for only the existing local-access-admin promotion. No other R&D.

Start gate read AGENTS, baseline README/Source-of-Truth order, CONTEXT, PROJECT_STATUS,
active model/credential/access task records, Product/Domain/Architecture/UI/Frozen UI/
Tech Stack/Dependency/Execution/V1 DoD, access baseline, ADR 0004/0005 and relevant
contracts/frontend mapping. P0 approved CR refines frozen per-action/default-admin rules;
no unresolved source conflict. Preserve all 46 pre-existing dirty files, S7/0068, data,
Keys and credentials. No push/reset/clean/stash or other containers.

## Implemented slice

- Central finite TEST model-menu mapping with legacy compatibility, plus reserved Human
  installation admin. DENY, current facts, owner, unknown action and Business/state
  boundaries remain mandatory. Escalation protection applies to privileged role/grant/
  assignment and identity-binding mutations; menu is not a provider authorization.
- Additive 0070 activation/setup journal and deferred last-admin guard. Fresh-deployment
  initializer creates one verified username admin with deployer-supplied temporary
  password / mandatory first-login change. Explicit repeat/partial resumption never
  resets, recreates or silently restores revoked assignments. Existing collisions fail.
  CLI defaults to plan-only. No actual new default identity/password was created.
- Model-menu policy-editor preset preserves the full current policy set and DENY.
  Model/Key language explains menu authority. Readiness reports eight exact conditions;
  missing budget differs from exhaustion. Admin-only preparation derives an exact
  current-model draft, with no admission, policy/egress write or dispatch.

## Evidence and limits

Private, ignored evidence is retained in `.local/model-menu-v1-20261011/`: protected
inventory, targeted Python/Web/static/build logs, isolated PostgreSQL test, synthetic
browser screenshot/results, current full backup and verified isolated restore.
170 tables match row counts/hashes; schema differs only in four equivalent PostgreSQL
AND parenthesis normalizations. Backup is private 0600 in a 0700 directory.
The restored promotion preserves 76 existing rules, the other Human and 163 other
tables, adding one dedicated role/assignment and 47 rules; policy version 4 to 5.

Synthetic tests cover no secret/network dispatch, HTTPS/closed response, read/admin
boundaries, repeated/partial setup, collision/no password reset, indirect escalation,
last-admin concurrent revocation, scoped query/Owner/DENY/unknown facts, and draft
validation. Browser uses synthetic HTTPS origin and mocks; local source TLS validates
against the existing CA. This does not prove a real user's browser trust or provider call.
Web build retains its existing large-chunk warning. Full project tests are not rerun.

Supported code remains TEST/cloud/Chat/DeepSeek, deepseek-chat/1, deepseek-flash and
https://api.deepseek.com/chat/completions. Commercial supplier/model qualification is
unverified; other model IDs/protocols are not enabled. No real Key is read or entered,
no paid supplier request, Analyst or historical queue scan occurs. Actual call still
requires exact qualified model and tariff/currency/validity, per-call/total/attempt
ceilings and expiry, provider/destination/budget versions, current public IP pins,
Public probe egress, operator approval, current revision binding and explicit runtime
loading. Key entry and the final one-shot confirmation/click belong to the Human.

Validation at code checkpoint: 210 targeted Python checks passed, plus one additional
profile/egress/capacity/permission diagnostic case (9 readiness tests total). The isolated
PostgreSQL scenario passes with real migrations, initialization, escalation guards and
concurrent last-admin checks. Web targeted suites: 97 passed; five synthetic browser
checks passed. Scoped Ruff, strict mypy (10 production files), ESLint, typecheck/build
and baseline validation pass. No full-project rerun or real provider test is claimed.

New-deployment hook is explicitly invoked with
`python -m tools.local_acceptance.default_admin --profile infra/local-acceptance/profile.example.json`.
That command is plan-only. Execution requires an already reviewed/migrated fresh database,
trusted local Keycloak realm, `--execute --operator-record <private approval record>` and
an interactive terminal for double password entry. A configured existing installation
is refused; this is not an account reset or alternative public bootstrap endpoint.
