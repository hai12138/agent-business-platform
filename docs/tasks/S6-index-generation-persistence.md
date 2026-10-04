# S6 IndexGeneration and durable processing governance

Status: **DESIGN READY / PERSISTENCE BLOCKED BY PAUSED-PATH OWNERSHIP**.
Start HEAD `f24444d45322021412615ac2c38b8f75798082c6`, branch
`codex/s5-remediation-real-test-delivery`. This is the next slice of the
[V1 execution plan](V1-reuse-first-execution-plan.md), following the
[offline adapter checkpoint](S6-knowledge-engine-adapter.md).

## Authority and start gate

The coordinating thread explicitly instructs continued ordinary technical design,
contracts, isolated additive migration tests, implementation and local commits, including
IndexGeneration, processing intents and existing-page wiring. It also explicitly retains
the 41 protected paths and nine paused drafts and requires immediate reporting if these
prevent reuse. Those instructions supersede historical technical-CR approval wording;
they do not silently release paused paths or waive real engine/model/safety gates.

Read AGENTS, baseline README, CONTEXT, historical PROJECT_STATUS, current S6/V1 tasks,
Product/Domain/Architecture/Access/Execution/UI/Frozen UI/Tech Stack/Dependency/V1 DoD,
ADRs 0005/0006, the offline engine contract, paused content sources and the K01/K04/K06/
K07/K09/K10/K14/K15/K16 mapping. Source order remains P0 > P1 > P2 > P3 > P4 > P5.
Current branch/HEAD and dirty paths were checked before editing. Protected PROJECT_STATUS
and provider drafts are not current implementation authority and remain untouched.

## Exact overlap and requested path disposition

There is no content repository, public router, production composition or applied content
migration yet. The nine paused files already reserve the content package and 0050–0052
schema ownership. Creating a second File/Knowledge module, alternate schema or later
migration to work around them would duplicate authority. It is not the chosen solution.

The following is a concrete proposed release of the pause, **not an applied edit or
implicit permission**. Before any revision retain a byte-for-byte ignored snapshot and
the nine existing hashes. Do not delete any original path, rewrite committed migrations,
touch the separate 41 protected paths or execute a destructive down outside a newly
owned disposable fixture. The preserved draft is never accepted as tested code.

| Original paused path | Proposed disposition | Reason |
| --- | --- | --- |
| `apps/api/agent_platform_api/content/__init__.py` | Reuse unchanged after pause release; include with validated package | Existing inert package marker; no alternate content package. |
| `apps/api/agent_platform_api/content/domain.py` | Revise in place | Reuse independent File/asset validation and command concepts; remove local parser/chunk/method implementation from the executable revision, replace local index/job DTOs with exact generation/intent/status contracts. Original bytes remain in the retained snapshot. |
| `apps/api/agent_platform_api/persistence/content_migrations.py` | Reuse current explicit 0050–0052 runner after validation; change only if tested ownership handling requires it | No second runner, startup DDL or new migration numbering to bypass the pause. |
| `migrations/platform/0050_content_files.up.sql` | Revise in place before first application | Preserve immutable File/byte quota/receipt/Outbox ownership; align finite processing/reconciliation receipt operations and tested upload capabilities. No published/runtime grants or engine tables. |
| `migrations/platform/0050_content_files.down.sql` | Reuse unchanged if 0050 object inventory remains compatible | Existing reverse ownership; exercise only on new disposable fixtures. |
| `migrations/platform/0051_knowledge_drafts.up.sql` | Revise in place before first application | Preserve exact asset revision/source edges; assign durable platform source IDs for the existing KnowledgeSource port and enforce complete immutable captured sources. |
| `migrations/platform/0051_knowledge_drafts.down.sql` | Reuse unchanged if object inventory remains compatible | Existing reverse ownership; no cleanup of existing resources. |
| `migrations/platform/0052_knowledge_processing.up.sql` | Replace the unexecuted draft body in place | Local normalized_source/chunk/index ownership and simple failed-to-queued retry do not model an external engine. Own immutable generation manifests, durable intents/attempts/observations and private engine mappings instead. No platform search index. |
| `migrations/platform/0052_knowledge_processing.down.sql` | Revise to match reviewed 0052 object inventory | Paired isolated teardown must match new ownership and fail on unknown dependents. Never operational rollback. |

The nominal change is five revised files and four reused files; runner/down details may
change only when required by verified object ownership. Reuse includes importing/testing
and staging these formerly unverified paths, so it also needs the pause disposition.
Until that is explicit, all nine remain byte-identical, unrun and unstaged.

## Platform contract design

File and Knowledge Asset identities remain separate. Original bytes and their server
digest are immutable; a source relationship is an explicitly authorized selection of an
exact File into an asset draft revision. Upload cannot imply ingestion, publication,
Business requirement satisfaction or an Attachment in a Conversation/Instance.

`IndexGeneration` is a platform UUID plus an immutable manifest: asset ID and exact
draft revision, ordered platform source IDs/File IDs/digests, selected engine artifact
and adapter profile identities, parser configuration digest and exact model/policy
references when configured. Capturing a candidate profile does not admit it. Missing
mandatory references leave an intent blocked without manufacturing a ready generation.
An existing generation is never overwritten when a source, model or profile changes.
Draft revision is explicitly not a Published Knowledge Version.

Private dataset/document mappings belong to the engine adapter and reference generation
and source IDs. Each mapping is immutable after its accepted correlation observation;
foreign, duplicate or ambiguous IDs reject the observation. Engine-private schemas are
never read. Public status/citation output contains platform identities, not engine IDs.
The existing `KnowledgeGeneration` retrieval port remains a bounded projection of an
exact stored generation, only eligible after current state and authorization checks.

`ProcessingIntent` captures the Human, request/idempotency digest, exact asset revision,
source manifest and requested processing configuration. It owns lifecycle separately
from content and eventual publication. A blocked intent reports missing configuration,
engine admission or model/egress admission; it cannot dispatch merely because it exists.
All accepted transitions commit an immutable observation, receipt and Outbox together.

| State / event | Allowed consequence |
| --- | --- |
| blocked; missing configuration/admission | Retain reason and captured revision; no engine operation or speculative success. Re-evaluation requires current authority and exact configuration. |
| queued; admitted exact request | Claim under a finite lease/fencing token, persisting dispatch intent before external I/O. No DB transaction remains open across engine/model calls. |
| dispatching; timeout, exception after send, or expired lease | Pending verification, never automatic re-enqueue or fabricated failure-with-no-effect. Persist the attempt and safe diagnostic. |
| engine acknowledgment | Retain exact mapping/correlation and continue status verification; HTTP success alone does not establish complete parsing/indexing. |
| verified complete | Retain engine/source/config observation for this exact generation; does not publish it or satisfy a requirement. Changed draft remains changed; old completion cannot become current by implication. |
| verified no-effect/retryable rejection | A separately authorized, revision-bound retry may create a new attempt using the retained intent. No blind write replay. |
| unknown or unverifiable external effect | Read-only reconciliation of exact supported correlation; if absence cannot be proven, remain pending verification. No name-based lookup guess, destructive engine cleanup or duplicate upload. |

Leases fence platform commits; they cannot fence an external engine by themselves.
Therefore expired dispatch is ambiguous even if the worker may have crashed before send.
Late results are retained as observations only when exactly correlated, and cannot mutate
newer attempts/current draft. A stale token never publishes or marks current completion.
Safe idempotency capabilities of each actual engine endpoint remain a live qualification
gate; the platform does not assume RAGFlow supports arbitrary idempotency headers.

Current Human and independent asset/File grants are checked at request acceptance,
dispatch and final observable result. Use the existing AuthorizationService and security
latch with platform_connection; no new policy engine or implicit ADMIN_ACTIONS grant.
Changes in current authority, File disable or asset disable block new dispatch/reads.
History is retained without widening its current visibility. Lists omit inaccessible
records/counts. Query/content/provider errors stay out of events and routine diagnostics.

## Existing-page and API integration design

Retain K01/K06 asset creation, K04 upload, K07 source/version/status, K09 failure and
K10 processing-complete/unverified structure. API mode uses authoritative File/draft/
intent reads and closed transport DTOs; no Mock fallback or local synthetic processing.
Existing source settings show actual selected metadata and unavailable admission reasons.
K08 retrieval remains unavailable until a real admitted generation is usable. K11/K16
verification/publication never becomes enabled from a blocked intent or offline double.
No new route/sidebar, manual Knowledge Requirement or Figma write is introduced.

Public contract changes are recorded in the existing content lifecycle design before
implementation: ingest returns durable intent ID and exact captured revision, status
distinguishes blocked/queued/dispatching/pending verification/failed/complete, retry and
reconcile are separate guarded commands, and receipt lookup resolves uncertain API writes.
An API mode save cannot invent parser/model/capacity settings from preview defaults.
Unsupported PDF/DOCX/FAQ/web processing stays explicit until its real acceptance passes;
the required full product format scope is unchanged.

## Validation, rollout and independent work

Required implementation evidence: new owned isolated PG migration up/down and failed
transaction rollback; immutable manifest/source/mapping constraints; exact idempotency
and digest conflicts; current permission/disable races; lease/crash/late result/unknown
matrix; receipt/Outbox atomicity; API restart, persistent PG restart and separate restore;
real HTTP and existing-page browser scenarios for save/reload/409/403/blocked/unknown.
Transport/engine doubles are labeled and never counted as real parsing/RAG/SSO evidence.
Run focused then applicable regression/static/frontend/build checks; protect all hashes.

No schema or page implementation has begun while paused-path disposition is unresolved.
Design/evidence checkpoint validation: `python tools/validate_baseline.py` PASS;
`git diff --check` and staged whitespace checks PASS; complete staged diff reviewed;
41 protected hashes and nine paused hashes all match. Four owned task documents only.
No new runtime/PG/browser test was run or claimed for this documentation change; the
121-test offline adapter result belongs to the preceding `f24444d` implementation.
Independent work remains allowed: finish this design, verify public immutable artifact
metadata and security/provenance evidence without image installation, secrets or calls.
Operational rollback leaves new entry/worker consumption disabled and retains history;
it never runs schema down, removes File content or resets existing containers/volumes.

Gate A remains NOT_PASSED, Gate B NOT_STARTED, S6/S7/V1 incomplete. This record is not
a new full-V1 approval request. The only immediate ownership decision is whether the
nine specifically listed paused drafts may be reused/revised as above with their original
bytes preserved. No automatic approval-review rejection occurred.
