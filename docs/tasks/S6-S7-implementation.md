# S6/S7 implementation and acceptance

Task status: **FAIL — implementation blocked on the concrete initial CR**.
Preparation checkpoint: PASS_WITH_LIMITATIONS. S6 product code NOT_STARTED in this
checkpoint; S7 NOT_STARTED. This is not a read-only mandate for the overall task.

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

The earlier recommendation was to prepare a minimal proposal for confirmation.
The stage instruction did not contain the new route/action/table design. Therefore
[CR-S6-001](CR-S6-001-model-metadata.md) is explicitly proposed, not retroactively
approved. Preparation/documentation is authorized; dependent implementation waits
for its bounded decision. This is a repository approval gate, not an automatic
tool-review rejection or a request to reauthorize all of S5/S6/S7.

## Delivery batches and concrete next decisions

| Batch | Existing implementation / owning surface | Required result and gate |
| --- | --- | --- |
| S6.1 Registry and policy metadata | System.tsx / ModelRegistryView, AgentModelWorkspace, real Agent exact ResourceReference, platform PG/auth | CR-S6-001 A1+A2+A3 proposes closed APIs, independent grants, 0048/0049 additive storage, draft-only policy, real save/reload/conflict/revocation. No active provider. Ready for decision. |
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

This preparation checkpoint changes only the two new task/CR documents. Its checks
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

Stop dependent implementation at the pending CR; resume the bounded batch when its
decision arrives, then continue independently authorized work. Final S6/S7 completion
cannot be reported until its required product behavior and stated tests actually
exist. At this checkpoint the next ready action is approval of CR-S6-001 A1+A2+A3,
followed by S6.1 implementation on the same task branch with all 41 paths preserved.
