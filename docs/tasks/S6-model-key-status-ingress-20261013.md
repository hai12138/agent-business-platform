# Saved-Key status — missing authenticated ingress routes

Status: **PASS_WITH_LIMITATIONS** for the independent local diagnosis and minimal candidate
fix; **actual installed repair NOT_VERIFIED**. W04 continuation remains **FAIL / staging
approval blocked**. Entry `a9e2cc5f50f5528a4518cbb50c6dff9e41bf86c8`, branch
`codex/deepseek-connection-20261012`. No deployment, restart or real Provider call.

This is the historical pre-deployment checkpoint. Subsequent same-goal controlled API
activation is recorded in [activation](S6-model-key-status-activation-20261013.md);
real Human Key display and the real LLM Business journey remain unverified.

## Reported Human observation and scope

On 2026-10-13 the Human reported login `local-access-admin`, no Key replacement/save, and
the editor's saved-Key area showing “当前账号无权读取已保存 Key 状态，请核对会话和权限。”
The parent inspected the screenshot without Key content. The replacement input was blank;
the previous connection outcome remained unknown. The earlier record identifies this Human
as the credential owner; the present authenticated Platform identity/owner pair is not
newly read by this task. A login label alone is not a platform identity proof.

The task is narrowed to the core real LLM → Proposal → explicit confirmation → persistence
journey. This package repairs its saved-Key read ingress only. No other module, broad menu
acceptance or UI cleanup is started. Sources: AGENTS, baseline README, CONTEXT, historical
PROJECT_STATUS, Architecture/Execution/access baselines, ADR 0004, existing reveal contract,
activation/handoff records, actual middleware/router/service and Web client source.
P0 > P1 > P2 > P3 > P4 > P5 applies. Repository skill catalog is absent.

## Proven fault, distinct from unobserved session metadata

Public strict-CA HTTPS observation **2026-10-13 01:40:49 UTC / 09:40:49 +08:00**:
API health, public OpenAPI, Web root and Web→API health all return 200. OpenAPI version is
0.1.0, schema SHA-256 `2710ec5a02558b5aa8392e9f4def1e35862c0fe094dbb6af3b7683aa2d035c68`.
GET `.../credential/reveal-status` and POST `.../credential/reveal` are registered.
There is no broad dynamic route preceding these paths in the inspected registry Router.

The outer [AccessMiddleware](../../apps/api/agent_platform_api/authorization/http.py)
has a separate finite `_credential_route` admission list. **Both reveal routes are absent**.
The actual `_route` function returns Operation(resource_type=unknown, action=unknown) for
them; authorization refuses that operation before the credential Router/service executes.
The ordinary GET credential route correctly returns the authenticated service admission.
The pre-fix middleware file byte-matches the activated `1b16110` source, SHA-256
`570db78c97a76ffe87aa6bbac29ee0d9441bfbb12d7cb0b5885a907e5749e288`.
The API still has PID 22778 and the isolated source cwd; Web PID 23072 serves the retained
`web-release-1b16110` cwd with its previously verified display patch. Neither is reloaded.
Public schema/disk provenance is not a fresh proof of every loaded Python module.

The new full Middleware + credential Router regression reproduces **403 access_denied**
for both exact routes before the fix, then reaches the existing owner service after it.
The old reveal HTTP tests mounted only the inner Router; they did not exercise this gap.
Authentication and storage in the regression are synthetic; its middleware/Router/service
are the actual implementations. This proves the code defect, not live account acceptance.

The displayed text alone does not distinguish 401 from 403: Web `HttpRepository` maps both
to permission, and `SavedModelKey` renders that same message in its status phase. No real
token/request headers, authenticated status/reveal response, browser DOM/screenshot or live
credential row is read. Thus this task does not newly attest the current actor/owner/grants
or runtime feature flag. A disabled feature normally returns status metadata with false;
it is not the demonstrated outer unknown-route 403. Wrong scope/query/scheme/UUID and
owner/action denial retain their existing distinct fail-closed checks. The client uses the
existing `/api/v1/model-registry/{id}/credential/reveal-status` path and shared Bearer
transport; no new platform header, proxy trust, identity or parameter protocol is added.

## Smallest candidate fix and verification

Only exact GET reveal-status and exact POST reveal enter the existing authenticated service
boundary. No generic prefix/suffix admission is added. Wrong methods/suffixes remain denied;
all current owner, revision/generation, TEST, feature, disabled and action checks remain.
No DTO, contract, permission policy, credential storage or external-call accounting changes.
The function-local formatting and stale “five routes” comment are corrected; the remainder
of the middleware file is preserved.

**134 targeted tests PASS, zero skips** across the new ingress suite, existing reveal,
credential API and non-integration credential-ingress suites. The 11 new cases cover both
exact paths, missing session before service, foreign Human owner, Service Identity, current
credential-read denial, feature off, wrong method/suffix, no-store and zero Provider effects.
Tests run in an empty environment with only explicit public source paths; DNS/socket entry
points are denied. Ruff check, new-test format and modified-function range format pass;
strict mypy for the two Python files passes with imported-module diagnostics silent.
No unrelated whole-file format cleanup is performed. Baseline/diff/links/protected hashes
are checked. No Web build, browser, DB or real-LLM gate is claimed for this ingress package.
Evidence is ignored under `.local/key-status-ingress-20261013/`.

This is independently backportable to the retained API base: it depends on the already
registered reveal contract, not later observers, W19 copy, W22 tooling or blocked W04 code.
Any future load must review this exact middleware difference in a clean artifact, exclude
the 31 W04 paths and other undeployed candidates, and separately approve restart/rollback.
Current services remain unchanged; no real display success is claimed.

## W04 retry and menu/credential conflict — stopped

Before edits, all 31 candidate hashes matched fingerprint
`7da3d5160765a5b0d330d5c9b95988fc137186ee614ddbf77ceffc15a8435e89`; index was empty.
The Human's 2026-10-13 wording supplied to this task is: “权限部分，先从简，只对菜单做权限配置，
有菜单的权限就有当前菜单的全量权限”. One staging retry of the original candidate path set was
rejected again. Automatic review still classified the later Human transcript as untrusted
tool/assistant relay and retained the originating task's permission-semantic prohibition.
No path was staged; no alternate staging/checkout or second retry was used. The exact
original command/rejection remains in `.local/w04b-readonly-evidence/approval-request.json`;
this task retains its retry record separately. All 31 files remain unchanged and protected.

The preserved old candidate is not silently equated to today's full-menu rule: per-action
DENY can still defeat menu ALLOW, legacy exact grants can still allow API without a menu,
and some model-policy operations are outside its map. The new rule needs explicit recorded
resolution at that central boundary, not frontend-only visibility or account-name trust.

**Concrete secret boundary conflict:** both ModelCredentialService and AuthorizationService
currently refuse a nonowner even if model menu/admin grants allow the action. Making model
menu grant include another owner's plaintext would expand the existing reveal contract's
owner-only secret exposure. Candidate semantics/testing must name this change; actual
cross-owner Key activation requires the parent's additional specific confirmation. This
package neither removes that guard nor tests a fabricated new cross-owner rule while the
permission action remains rejected. Same-SHA W04 API/PG/browser acceptance is not completed.

## Core journey continuation and stop

Next ready: review/approve and load only the minimum core repair in a clean artifact, then
observe only allowlisted authenticated status metadata and let the Human privately verify
the saved Key without copying/screenshotting it. Do not ask the Human to resave to bypass
this routing defect. If the same status failure remains after that load, capture method,
path template, HTTP status, closed error code, approved actor/owner equality, decision and
feature booleans only; stop repeated fixes and hand off to the requested highest-capability
model. No real Key, ciphertext, token, private env or raw logs are needed.

The real model window expired at 2026-10-12 14:06 UTC / 22:06 +08:00; the two unknowns remain
reserved and must not be retried. A new finite real-call authorization is required before
one LLM → retained Proposal → Human review/confirmation → refreshed durable Business
Revision acceptance. That final core journey is **NOT_VERIFIED**, not inferred from mocks.
Stop after the independent local checkpoint; deployment, new grants, quotas and further
feature work remain unauthorized.
