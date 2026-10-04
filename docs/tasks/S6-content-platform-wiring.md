# S6 bounded knowledge platform wiring — 2026-10-04

Status: PASS_WITH_LIMITATIONS for the directly authorized bounded platform wiring;
local checkpoint recorded in Git. Not S6/S7 or Gate A/B acceptance.
Follow-up at f31dc5f: [content wiring closure](S6-content-wiring-closure.md) corrects
the capability query's create-authority gate and completes upload/association receipt
recovery. The original test counts and evidence below are historical, not overwritten.
Start branch `codex/s5-remediation-real-test-delivery`, complete HEAD
`245ebda85ab8acdad7cce81a77129d65010c2b17`. The human directly authorized the seven named
API composition files, existing knowledge pages, isolated tests and local commit. Old
task idle; single implementation owner, no delegated writers, no forced version rollback.

## Sources / implementation

Read AGENTS/baseline README/source order; CONTEXT and protected historical PROJECT_STATUS;
V1 mature-reuse plan, S6 index task and CR-S6-002; Product/Domain/Architecture/Access/UI/
Frozen UI/Tech Stack/Dependency/Execution/V1 DoD; ADR0005/0006; content/KnowledgeEngine
contracts; formal K01/K04/K06/K07 contexts/screenshots and implementation mapping.
P0 > P1 > P2 > P3 > P4 > P5. Forty-one protected hashes and nine archived-original hashes
match at start. Existing content domain/service/repository/migrations reused unchanged,
per recorded nine-path disposition; no duplicate module or snapshot deletion.

Implemented closed content router, authenticated configured service/error assembly and
secured OpenAPI; eight independent file/knowledge_asset actions, not ADMIN_ACTIONS or
bootstrap/default grants. Exact routes rely on current Human/environment/resource/source
checks under the existing latch. Upload envelope ≤3MiB, other requests ≤1MiB, lowerable
tested settings. Disabled downloads deny, original bytes use attachment/octet-stream/
nosniff/no-store. Content Outbox is a fixed platform stream and explicit local journal,
future-only by default, never an engine worker or automatic replay.

Existing KnowledgeWorkspace API branch uses one typed ContentClient, no content Mock
fallback: exact source/history/blocked facts; unavailable models/formats/retrieval/
verification/publication honest and disabled. Mock/Hybrid unchanged. Route/token guards,
denial clears protected state,409 preserves input. Pending recovery retains only actor/
key/operation/scope per tab, no bytes/input/bearers; explicit receipt, not automatic resend.
Upload/association are separate commands; failed association retains File and open-editor ID.

## Isolated ownership

All new resources label task=v1content-20261004,owner=knowledge-wiring:

| Resource | Actual ID / isolation |
| --- | --- |
| v1content-20261004-pg | 5207c8146ea5b99bc6f60ad129c60062db8edbc930011730ae2c6e71333ec2bc; tmpfs; namespace loopback55432; no DB publication. |
| v1content-20261004-runner | ad9f33eb9a0219116e8c61e1275c0a22b053f6df35694c57b85b8f47e927dff1; exact new PG namespace; source read-only. |
| v1content-20261004-regression-pg | de6c5c1a5624abb336a2aef1984a848de3c79eb3e71beb7c289d44a1128f041d; separate tmpfs; network none; no ports. |
| v1content-20261004-regression-runner | 47d76135c3b6b1e6ec6549e7f235d271acd823d989272c884453f9af621f4399; exact regression PG namespace; source read-only. |

Cached approved PG sha256:1a66d744c1b459e13b05a8fca341da84cb63383e99ce262210efee5a319d4551
and Python sha256:1c44018d7eb40488f29e7c6ad4991d3200507e14dca71b94fe61011815e98155.
No pull/build/install/dependency change; locked package cache copied, pip check PASS.
Ownership/mount/network inspected before fixtures. Strict validated_test_dsn unchanged.
No existing service/shared DB reused. Internal Docker network initially suppressed HTTP
publication; in-container200, host refused. Added a new task-owned bridge, restarted only
the two new browser containers to apply localhost18876 HTTP mapping; tmpfs synthetic
fixture reinitialized, not durable-restart evidence. DB remains unexposed. Vite strict18878,
envDir=false/no personal.env, browser external requests denied, only own Vite stopped.
Test-only IdP/entry is never a normal deployment or real Keycloak SSO.
After validation the four exact owned containers above were stopped, not deleted.
Their tmpfs fixture data is ephemeral and not retained after stop; browser evidence,
cached test dependencies and container/network definitions remain in the ignored local
area/Docker. No existing container, volume or service was stopped or reset.

## Validation / evidence

| Check | Actual result / boundary |
| --- | --- |
| Focused | 91 PASS/20.36s: 9 new real PG/TCP HTTP,16 existing PG,17 domain,49 offline codec. No overlapping counts added. |
| Applicable API regression | 1421 PASS/675.59s in the separate owned regression database; the four paused model test groups below excluded, not claimed validated. |
| Frontend | 473 PASS/80 files,7 public ContentClient tests; lint/typecheck/build PASS; unchanged large-bundle warning. |
| Static | Scoped Ruff + strict mypy (--follow-imports=silent,no-incremental) PASS/9 affected Python files. |
| Repository | Baseline PASS; REST Workflow boundary PASS/956 files; offline uv lock PASS/31 packages; F9 self-test PASS, not product acceptance. |
| Browser | 5 groups PASS; real API/PG; only IdP and deliberate lost reply synthetic. `.local/v1content-20261004/browser-1791111029985/result.json` + create/blocked/conflict/denied PNGs. |

Focused: `python -m pytest -o addopts= -q -p no:cacheprovider tests/test_content_http.py
tests/test_content_persistence.py tests/test_content_domain.py tests/test_knowledge_engine_contract.py`,
API/tests PYTHONPATH in new runner. Ungranted/admin denial, explicit resource/TEST-PROD
isolation, sparse pages, bytes/safe download, exact source/history/blocked capture, revision/
digest conflict, actor receipt/idempotency, revocation/disable, redacted closed input,
upload-only size bound, lowered settings and local delivery pass. Real fixture DB trigger
rejects receipt insertion after generation/intent/event writes: all rollback, receipt404,
explicit command passes after removing fault. No private-method mocks or weakened assertions.

Browser uses tests/content_browser_server.py (explicit CONTENT_TEST_OWNER and validated DSN)
plus `node tools/frontend-s6-content-browser.cjs` (installed PLAYWRIGHT_MODULE,port18878).
These are test harnesses, not deployment commands. Real create/upload/source/blocked→reload,
exact history, concurrent409/input retention, committed201/lost reply→reload→receipt/no
duplicate, actual role-assignment revoke/no protected sources pass. Screenshots inspected
against formal compositions, not pixel-identical or human-approved. Failed attempts kept:
initial port issue, correct administrator policy-edit denial (used existing assignment revoke,
no grant expansion), list assertion racing refresh (waits before original assertion now).

Initial full API:1417 PASS/1 FAIL/665.84s. Existing metadata process-restart child lacked
tests PYTHONPATH. Reproduced alone; child log identified module import error; only runner
path correction made unchanged test PASS/8.37s. No model source/assertion changes. Full
applicable suite passed in separate new DB:1421 PASS/675.59s. Four paused groups excluded:
test_provider_boundary,test_provider_http,test_deepseek_protocol,test_agent_model_policy.

Tool refused an atomic whole-file patch to remove automatic formatting noise in main/http
as too broad. Patch unapplied; action stopped, not split/retried through alternate tools.
Earlier authorized formatting remains; full differences reviewed with static/regression.
Read-only AST comparison additionally confirms every prior route and unchanged middleware
method retains its semantics; only create_app, the content prefix, upload-bound constructor/
call and byte-counting helper have intended semantic changes.

Before checkpoint: all41 protected hashes and all9 original snapshot hashes again match,
zero mismatches; branch/HEAD unchanged from start. Existing dirty provider_boundary.py,
provider_http.py, deepseek_protocol.py and test_deepseek_protocol.py remain paused, plus
PROJECT_STATUS, prior reviews/Phase3 task documents/spikes. None is staged. Only the seven
composition files, new public-boundary test/client/browser files, existing knowledge page,
content contract and task/Figma-mapping documentation belong to this checkpoint. `.local`
evidence and generated build artifacts are not committed.

## Limits / stop

No migration/dependency/DSH Core change. RAGFlowv0.27.2 unpromoted; no real parsing, custom
chunk/retrieval engine, Embedding/model, engine worker/reconciliation, citation/publication,
requirement binding or full formats. Latest100 intents, last100 history choices bounded;
older exact-revision API remains. Disabled-source reads strictly deny; no exemption.
Bytes quota not WAL/backup/capacity proof; prior durable-volume/restore not repeated, tmpfs
restart not counted. SSO/model/engine, human visuals, mirror/PROD pending. Gate A NOT_PASSED;
Gate B NOT_STARTED; S6/S7/V1 incomplete. Stop after local handoff; 小蓝 coordinates follow-up.
