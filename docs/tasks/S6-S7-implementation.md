# S6/S7 implementation and acceptance

Task status: S6.1 bounded implementation PASS_WITH_LIMITATIONS; S6 overall incomplete;
S7 NOT_STARTED. Latest checkpoint details follow at the end of this record.
CR-S6-001 A1+A2+A3 was explicitly approved on 2026-10-04 at 04:51:11 UTC by
the user's “同意”. The initial preparation checkpoint below is historical;
its pending-approval statements do not block the now-approved S6.1 implementation.

## Current authority and order

The coordinating thread relayed the user's instruction of 2026-10-04 04:22:45 UTC:
“按照你的建议，进行S6和s7的实施和最终核验吧，完成s7后给我汇报”.
This authorizes proceeding with S6/S7 implementation, subject to repository change
control and the retained external/protected-work boundaries. Older S5 instructions
to stop before automatically starting S6 do not cancel this new direction.

The user further instructed at 04:28:39 UTC:
“好，那等s6开发完成，先开发模型配置页面吧，然后既可以测试模型的连通等，也可以测试调用效果如何”.
The coordinator clarified that model configuration pages already exist and must be
reused. Current order is:

1. S6 implementation and non-model verification.
2. Existing model configuration/policy page readiness check, including persistent
   metadata and the explicitly admitted connection-test boundary.
3. User securely configures credentials and confirms executable paid-call budget,
   endpoint/provider/model and permitted fictitious data; no secret in chat/repository.
4. Small official DeepSeek `deepseek-flash` connectivity/output/timeout/error/usage
   exercise after those gates; verify official API facts when this work is admitted.
5. S7 and final complete acceptance, with all remaining gates reported separately.

The named model is a requested future target, not verified availability or a current
integration result. No budget (including a 20-yuan ceiling) is approved here.
The four paused provider drafts remain protected; a future connection-test batch
must name any required overlap and credential-store/permission change before edits.
This order does not authorize current model calls or advance S7 past the model gate.

## Start gate and preserved work

Branch: `codex/s5-remediation-real-test-delivery`.
Start HEAD: `7240b0299157c826312074a4d070e83e8ad4c70e`.
All 41 protected hashes matched `.local/s5-cp3-20261004/protected-start.json`.
They include protected historical PROJECT_STATUS/reviews/spikes and the four paused
model drafts. No active Git/Python test writer was observed; unrelated node/Vite
services remain running. The predecessor was explicitly stopped by the user.

Read AGENTS, baseline README/SoT, CONTEXT, protected historical PROJECT_STATUS,
active S5 closure and readiness record, Product/Domain/Architecture/Access Control/
UI/Frozen UI/Tech Stack/Dependency/V1 DoD/Execution rules, ADR index and PostgreSQL/
immutable-version decisions, existing Agent/access contracts and frontend formal
mapping/gap/route records. Inspected branch/status/log, owning source and migrations.
No original dedicated S6/S7 task/approved detailed CR was found in docs/tasks.

P0 > P1 > P2 > P3 > P4 > P5 remains in force. Current preview forms do not authorize
inventing HTTP contracts, grants or schemas. `EXECUTION_PROTOCOL.md` requires:
“Before changing any frozen product rule, domain boundary, architecture choice,
permission model, public Backend Contract, schema/migration, Figma formal board,
technology/dependency status, hard gate, V1 DoD or acceptance criterion, prepare a
Change Request and stop for approval.”

Historical preparation state (superseded for S6.1 by approval above):
The earlier recommendation was to prepare a minimal proposal for confirmation.
The stage instruction did not contain the new route/action/table design. Therefore
[CR-S6-001](CR-S6-001-model-metadata.md) is explicitly proposed, not retroactively
approved. Preparation/documentation is authorized; dependent implementation waits
for its bounded decision. This is a repository approval gate, not an automatic
tool-review rejection or a request to reauthorize all of S5/S6/S7.

## Delivery batches and concrete next decisions

| Batch | Existing implementation / owning surface | Required result and gate |
| --- | --- | --- |
| S6.1 Registry and policy metadata | System.tsx / ModelRegistryView, AgentModelWorkspace, real Agent exact ResourceReference, platform PG/auth | CR-S6-001 A1+A2+A3 approved and implemented: closed APIs, independent grants, 0048/0049 storage, draft-only policy, real save/reload/conflict/revocation. No active provider. See latest checkpoint below. |
| S6.2 File / Attachment / Knowledge lifecycle | KnowledgeWorkspace/resources.ts preview; S2 authoritative resource/binding seam | Separately owned File content and contextual Attachment, durable ingestion/recovery, exact immutable Knowledge source/index/citations. Storage ownership, bounded upload/types/retention and parser/index dependency contract need a concrete follow-up CR; do not inherit mock 5 MB/random index/PDF-success behavior. |
| S6.3 Retrieval and binding | Existing generated requirements + S2 confirmed binding/readiness; catalog currently resolves roles/services | Current document/version authorization before retrieval/citation; coverage/validity/access confirmation, expiry/revocation and cross-Business isolation. Define retrieval contract/access scopes and exact catalog adapter alongside S6.2; search hits never satisfy requirements automatically. |
| S6.4 Generic plugin/dependencies | Contextual IntegrationWorkspace and resource-registry; existing exact bindings | Typed manifest/config/schema/exact version and impact graph with current scope; no business-specific template/plugin and no arbitrary code-upload executor. Lifecycle/actions/schema need separate concrete CR. Do not represent a registry alone as functioning SLA/Calendar/Notification/Trigger execution. |
| Model readiness/interlude | Existing M01/M03/A02/M13 and four paused provider drafts | Metadata first; then separately admitted protocol/credential resolution, explicit test rights, timeout/error/usage and secure credential ownership. Real model test remains blocked until S6 completes and user configures credentials/budget. |
| S7 release/channels | ReleaseWorkspace/release.ts/release-snapshot.ts/deployment-policy.ts preview; S5 real immutable versions/TEST availability | New release/audience/channel permissions and persisted command/routing/receipt contract; preserve same immutable snapshot and separate current entry vs Business actions. No inferred release.publish from bootstrap/Agent administration. |
| S7 runtime/operations | Existing Runtime Tasks/Instances/commands/diagnostics/outbox | Reuse authoritative facts and current scopes for operational projections. Missing aggregates stay unknown. Channel adapters share Conversation API; no duplicate Task/Instance, guessed signatures or external sending. |

S6.2–S6.4 still require concrete designs, not blanket approval of this table. Approved
PG can store metadata; choosing file storage/parser/index implementation is not
already frozen. LiteLLM/RAGFlow are non-consumable candidate pins. A dependency gate
must precede consumption. A text-only or manifest-only implementation may be a useful
checkpoint, but cannot be called complete Knowledge/Plugin functionality.

For S7, current `release.ts` explicitly rejects real release commands and stores
synthetic confirmations/snapshots. Current S5 TEST publication/availability must not
be relabeled a PROD release. The release CR must specify version/dependency digest,
preflight evidence freshness, revision-bound confirmation, idempotent route change,
independently authorized rollback, recovery and historical instance retention.
Implementing the mechanism is distinct from executing PROD promotion or an external
WeCom/Feishu send. Real channel credentials/ownership are external gates.

## Validation, acceptance and stopping

Each approved implementation batch requires real isolated PG/public HTTP tests and
relevant lint/typecheck/regression/browser tests, with actual source/artifact hashes.
Test doubles are labeled; missing external services are never simulated as acceptance.
No test deletion/assertion weakening. Commit explicit owned paths only; inspect full
staged diff and verify protected hashes after each checkpoint. No push/PR.

The historical preparation checkpoint changed only the two new task/CR documents. Its checks
are baseline validation (PASS), whitespace check (PASS), full staged diff review
and all 41 protected hashes (41 matched; zero mismatches). Only these two new paths
are staged for the local checkpoint; no implementation/migration has been applied.
No product code changed, so no new API/frontend/PG/browser/model pass is claimed.
Prior checkpoint evidence remains in `S5-nonmodel-closure-and-S6-readiness.md`.

Overall S5 remains FAIL; Gate A NOT_PASSED and Gate B NOT_STARTED. S6/S7 development
does not replace complete three-Business Web/H5/Flowable/Gateway journeys. The third
Business must come independently from the acceptance owner after Core freeze.
No invented blind test. Real SSO, human visual approval, formal artifact/readiness/
persistence-restart evidence, channel E2E and required external model evidence remain
separate. Gate B does not start before Gate A without an explicit gate change.

Historical preparation stop instruction (now superseded for S6.1): stop dependent implementation at the pending CR; resume the bounded batch when its
decision arrives, then continue independently authorized work. Final S6/S7 completion
cannot be reported until its required product behavior and stated tests actually
exist. At this checkpoint the next ready action is approval of CR-S6-001 A1+A2+A3,
followed by S6.1 implementation on the same task branch with all 41 paths preserved.

## S6.1 implementation checkpoint — 2026-10-04

Outcome: **PASS_WITH_LIMITATIONS** for CR-S6-001 A1+A2+A3 metadata scope only.
Implementation starts from `5799b0184ffcffc2d2681c87358b5f67b70dd8f9` on
`codex/s5-remediation-real-test-delivery`. The local checkpoint containing this
section is the implementation commit; no push/PR or protected-path change.

Implemented closed registry/policy HTTP contracts, independent current Human grants,
immutable revisions, optimistic conflicts, disable, exact model/parent/Agent references,
unit-qualified limits and non-effective projection. Parent/child constraints are
checked after inheritance as well as individually, including output/context consistency.
The two additive migrations own a new platform schema and atomic append-only Outbox;
explicit local journal delivery uses existing future-only subscription/retry/dedup.
Existing bootstrap, Agent freezing/runtime admission and older migrations are unchanged.
Every response stays unverified/unresolved/non-effective/non-runtime-eligible.

Owning files: new `model_governance/`, persistence repository/migration runner and
0048/0049 SQL; bounded integration in main/auth/event delivery; existing Web route
branches plus `RealModelRegistry`, `RealModelPolicy` and typed metadata transport;
new domain/HTTP/client/browser tests; contract, baseline and frontend mapping records.
The Agent policy editor saves a policy draft and shows the current assembly reference;
it does not silently edit or activate Agent assembly. Unsupported verification,
gateway synchronization and full reference-impact graph remain explicitly unavailable.

Validation and evidence (all under ignored `.local/s6metadata-20261004/`):

| Check | Actual result and boundary |
| --- | --- |
| Complete applicable backend suite | `api-regression.txt`: 1328 passed in 650.79s. `python -m pytest -ra -p no:cacheprovider tests` in the isolated runner, excluding the four paused dedicated model modules listed below. Run preceded the final isolated inherited-limit fix. |
| Final metadata regression | `pg-http-inherited-final.txt`: 30 passed in 19.44s after that fix; 20 domain cases and 10 real TCP HTTP/PG cases, including API subprocess stop/restart and current revocation. Synthetic verifier replaces only external IdP. |
| Frontend suite/build | `web-test.txt`: 79 files / 466 tests; `web-build.txt`: PASS. Existing large-chunk build warnings remain. `pnpm --dir apps/web test` and `build`. |
| Frontend lint/typecheck | `web-lint.txt`, `web-typecheck.txt`: PASS with existing pnpm scripts. |
| Backend static checks | `api-lint.txt`: Ruff PASS for all owned changed/new Python files; `api-mypy.txt`: strict mypy, `--follow-imports=silent`, 9 metadata/test source files PASS. Not a blanket static pass for protected provider drafts. |
| Browser | `browser-final.txt` and `browser-1791093494603-a6237e31/result.json`: 8 groups PASS; existing Edge, dedicated port, actual App and public HTTP transport doubles. Create/reload, 409 input retention, stale-read/current-revocation handling, exact platform/Agent draft and editor clearing. Four scoped screenshots inspected; no human visual approval. |
| Architecture/baseline | `baseline.txt` PASS; `workflow-boundary.txt`: 929 code files / REST-only PASS. `python tools/validate_baseline.py` and `python tools/validate_workflow_boundary.py`. |
| Protected work | `protected-final.json`: all 41 original hashes match. Four paused provider paths, historical PROJECT_STATUS and other protected paths untouched. |

Excluded backend modules: `test_agent_model_policy.py`, `test_provider_boundary.py`,
`test_provider_http.py`, `test_deepseek_protocol.py`. The first three are dedicated
model-boundary suites and the fourth belongs to the protected paused draft. Existing
controlled runtime-port tests in the applicable suite are not real model evidence.
Earlier failing test iterations are retained, not deleted; corrections addressed a
test grant-ID collision, dispatch clock ordering, exact DB error attribution and
browser required-label matching without weakening assertions.

Isolation: `isolation.json` records checked labels, exact cached image/container IDs,
network/mount state and no secrets. `s6metadata-20261004-pg` has no published port,
network `none`, loopback-only PG 55432 and task-owned tmpfs; runner shares only its
network namespace and mounts this repository read-only. Fixture DB is independently
owned `s1_identity_test`, never an old/shared database. The new runner uses already
installed, validated Python site-packages copied read-only from the prior CP3 runner;
`pip check` passed, no dependency downloads or manifest/lock changes. Old containers,
volumes, Vite 40840/43320 and host security settings remain unchanged.

API subprocess restart proves persisted metadata survives API restart only. The test
PG is ephemeral: this is not formal persistent-volume/database restart, unified image,
readiness or Gate B evidence. Delivery is a local journal, not a gateway/provider call.
No secrets, paid calls, model activation, SSO or external channel acceptance occurred.

Sources/rules: approved CR-S6-001, `contracts/model-governance.v1.md`, P0 baselines
and existing Agent/access contracts; exact frozen UI route mapping; current source
and tests remain lower authority. No unresolved source conflict or approval denial.
S5 overall remains FAIL, Gate A NOT_PASSED, Gate B NOT_STARTED. S6 overall and S7
remain incomplete; knowledge/plugin storage and public contracts require the next
concrete CR. Next ready: prepare that bounded decision packet without implementing
its new permissions, storage, ingestion/retrieval or plugin execution in advance.

## Next decision packet

S6.1 implementation commit: `8bafc1d2d2f4e04c6ee0aa4e9c59b82d1d7cb723`.
The worktree after that commit contained only the 41 protected paths.

`CR-S6-002-content-lifecycle.md` now proposes A1+A2+A3: independent File storage,
explicit Knowledge draft ingestion, durable local UTF-8 text processing, literal
retrieval/exact citations and draft human verification on existing Knowledge pages.
It names exact routes/actions, 0050–0052 storage ownership, limits, retry/lease,
current access, UI availability, rollback and real validation. It is NOT APPROVED.
No dependent source/schema/permission changes were made while preparing it.

The proposed local text mode does not represent vector/RAG, Knowledge publication,
Business requirement satisfaction or complete S6. It keeps required follow-ups for
contextual Attachment, publication/binding/runtime access and Generic Plugin execution
visible. RAGFlow remains a non-consumable candidate and no real model call is allowed.
Recommendation: approve this concrete content batch to proceed without dependencies
or model egress. Alternative: first prepare separate RAGFlow promotion/model-admission
evidence. Decision is required by EXECUTION_PROTOCOL for the new public contracts,
permissions, storage and conditional UI availability; there is no automatic-review
rejection and no request to reauthorize the already completed S6.1 work.
