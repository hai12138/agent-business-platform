# Reusable current-local knowledge execution /1

Authority: approved ordered local-system plan L04, including normal repeated source processing,
current-service additive storage and online retrieval. This is a new normal execution protocol;
old finite rc2 qualifications, F/G/H receipts, published versions and pending-admission profile
remain unchanged. This document records implementation direction, not deployed capability or fees.

## Identity and immutable input

A processing command binds the authenticated Human, exact configured generation, all original
File IDs/hashes, extraction profile/digests, exact installed engine/model configuration and a
server-quoted finite budget. Updates create another source revision and another generation; old
publications continue to reference their original generation. No latest-version fallback occurs.
Only current knowledge ingest + source read permits processing. Current retrieve + source read and
an exact published reference permit ordinary retrieval. A prepared configuration is not execution.

Normal execution uses the installed rc2's public dataset/document/parse/retrieval/readback APIs.
Original files are retained independently; an engine acknowledgement is not completed processing.
Completion requires terminal document states plus read-back chunks attributable to retained source
text. PDF/DOCX quotations identify the derived extraction profile and original page/paragraph;
TXT/MD keep original source references. Whitespace normalization must be explicit and checked.
Unmatched text or absent completion cannot become a citation or published successful index.

## Budget and accounting

A server-generated offer identifies the engine, model revision, credential-generation reference,
rate/currency, source digest, purpose, maximum requests, input/tokens and cost. Human confirmation
can only accept/tighten this offer. Confirmation is retained and never inferred from a saved source,
old qualification or read-only preview. New actual spending for this task awaits a concrete approved
execution batch; the exhausted L03 batch cannot be reused.

Each operation has a durable identity before engine I/O. A normal engine workload is exclusively
bound to one retained command. Embedding requests are attributed to that command using the fixed
installed engine identity and active workload; the engine never receives a supplier credential.
The platform retains exact ordered request digest, bounded input, reserved cost, dispatch claim,
actual supplier outcome/usage and response bytes. It checks current model/credential/source
availability before dispatch. One request digest in a workload has one possible supplier dispatch;
completed duplicate requests read the retained response, unknown requests cannot dispatch again.
Parent budget reservations serialize across concurrent requests and survive restart. An unknown
claim continues to hold its reservation. Engine parse retries do not create another paid request.

Online retrieval can use an owner-confirmed knowledge budget shared with current authorized
knowledge readers; this is explicit cost delegation, not a knowledge/File/Agent permission grant.
The caller remains the requesting Human in audit. Billing/credential ownership stays with the
budget owner, whose current model and credential authority is checked separately. Budget sharing
cannot bypass current knowledge/Agent access. Default budget visibility is owner-only; shared
consumers receive only remaining availability and request result, never credential information.

## Command lifecycle and recovery

Queued commands atomically record immutable input, budget reference and Outbox. A unique durable
claim precedes a possible engine write. Request transport failures leave that operation unknown;
only exact readback/reconciliation can resolve it. Unknown create/upload/parse commands are not
silently repeated, and an unfinished engine workload is not reassigned to another command.
HTTP response loss after completed local work is recovered by the original actor/key GET receipt.
Browser locks retain command identities through reload/expiry and never manufacture success.

Processing verification and publication are separate. Publication records exact completed source,
configuration, readback/citation digest and explicit coverage decisions for any bound Business
requirements. No parser or model declares semantic coverage. Retrieval records exact published
version, caller, query, actual result/no-hit and citations. No-hit is a successful empty result,
not a provider failure or invented answer. Online Agent and node reads cite only current-authorized
retained evidence and cannot alter workflow roles, rules or completion state.

## Local rollout

Additive journal and budget storage is validated by transactional reversal and retained-row
fingerprints in the existing database, preceded by a readable backup. No environment reset or new
ports. Existing F/G schemas and receipt semantics are not weakened to fit normal execution. Load
only reviewed files through the current closed launcher. Dependency findings remain recorded;
the latest local plan does not require their remediation for this functional work. Actual
engine/Agent/visual acceptance is recorded separately after the normal implementation is loaded.

The installed normal workload declares its data classification explicitly (default `Internal`).
The budget offer's execution-binding digest includes that classification, and each confirmed budget
retains it. Current checks require the same installed classification and evaluate both existing
engine/provider policies with it. Public synthetic acceptance content uses an explicit `Public`
installation; neither a browser field nor an automatic fallback downgrades content classification.
Legacy F/G configuration and policy revisions remain unchanged.

## Journal implementation boundary

`platform_knowledge_execution` contains budget, command, state, dispatch, claim, result,
embedding_origin, embedding_reuse, engine_recovery and publication tables.
The command's current state is only a projection of its immutable revision history. PostgreSQL
enforces one active command per engine, exact generation/budget context, immutable dispatch bodies,
parent-budget reservations and one claim/result per dispatch. Every mutation has an atomic content
Outbox reference. The SQL down refuses retained budgets/commands; rollback is not a history eraser.

Successful embedding outcomes retain actual measured usage, including an overrun. Missing/unknown
or failed outcomes keep the reserved amount; an unclaimed cancellation alone releases token/cost
reservation (request/input allowances remain consumed). A command with any unresolved claimed
dispatch cannot release engine ownership as completed/failed. These records do not themselves prove
engine completion or allow publication. Original unknown results stay immutable. Exact dataset-name,
document-name and parse-status readbacks append separate recovery observations and reconstructed
acknowledgements; absent or ambiguous originals cannot unlock a repeated write. SQL checks that
recovery is an engine fact and cannot clear an unknown supplier charge.

An exact installed model/credential/owner/configuration and ordered embedding input has one global
origin per engine. Later commands reuse successful bytes with an independent attribution event and
no new charge; unknown origins are never resent. Wire model names include the immutable configuration
digest, separating changed configurations and retained F/G calls. Source/reader authority is checked
before reuse; no cross-owner or changed-model cache reuse is inferred.

Normal publication references the exact completed report and source generation. A general index may
publish without a Business coverage claim. Any such claim additionally retains current Business
revision/digest, requirement identity/description and explicit Human-selected original quote IDs.
The common publication read union recognizes this distinct origin and still rejects ambiguous
multi-origin versions. Historical origins are neither rewritten nor given invented coverage.

Normal retrieval filters the exact published dataset/documents and accepts only measured chunk IDs
and unchanged engine text hashes. Answers use retained original quotations/locations, including
explicit PDF/DOCX projection provenance. Empty hits are a successful result. A lost platform HTTP
response can read the retained command; a lost engine retrieval response currently has no original
rc2 receipt endpoint and stays unknown without an automatic second query. This limitation must be
shown accurately until a separate concrete recovery behavior is implemented.

## Text projection and selected-engine readback

Normal processing uploads `platform-document-text/1;pypdf=6.21.4` text projections as UTF-8 TXT,
with stable file-ID filenames, retaining the original format/hash and projection digest separately.
For TXT/MD the text bytes are the original UTF-8 bytes; Markdown is indexed literally rather than
silently removing formatting syntax. For text PDF/DOCX the platform extracts page/main-body text;
this is not a claim that rc2 parsed the original binary or that OCR/headers/footers are supported.

The new `whitespace-only/1` mapping ignores whitespace only for comparison, retaining exact source
quotations and UTF-8 ranges in the original text/projection. Repeated passages map to distinct
positions before overlap is reused. Full processing coverage requires all non-whitespace characters
to be covered by attributed engine chunks; missing words, punctuation or repeated passages do not
become complete. This measured fidelity is still separate from Human semantic requirement coverage.

Normal dataset names bind the immutable command, upload names bind retained File IDs, and public
document/chunk reads bind exact engine identities. Chunk reads page at 20 records, bounded at 1,000
per source. Terminal status and exact count are checked independently of parse acknowledgements.
The original finite transport/edge defaults stay unchanged; an explicit normal-readback composition
adds bounded document and chunk-page GETs on the existing localhost edge, without another port.

## Normal HTTP and worker composition

The authenticated TEST surface is `/v1/knowledge-assets/{asset_id}/execution`:

| Method / suffix | Behavior |
| --- | --- |
| GET `offer?generation_id=…&kind=process\|retrieve` | Exact installed binding digest, model/rate, source and finite ceilings; no dispatch |
| POST `budgets` | Confirm offer digest, smaller/equal limits, absolute expiry and owner/shared-query audience, with original key |
| GET `budgets?generation_id=…&kind=…&limit=…&offset=…` | Owner or explicitly shared reader budgets, paginated; no credential/endpoint disclosure |
| GET `budget-receipts/{key}` | Original owner receipt, including expired budgets without extending them |
| POST `commands` | Queue exact generation/budget/kind and, for retrieve, publication/query/limit |
| GET `commands/{id}` / `receipts/{key}` | Original actor result only; no worker wake or engine/provider call |
| POST `commands/{id}/resume` with `{}` | Explicitly wake the same nonterminal command after current checks; no new identity |
| GET `reports/{id}` | Completed original-source report and digest under current source read permission |
| POST `publications` | Exact report/revision and optional explicit requirement decisions |
| GET `publication-receipts/{key}` | Original publication response, including after a newer draft |
| GET `publications?revision=…` | Exact version publication metadata under source read permission |

Only documented parameters are accepted; duplicate query keys and unknown payload fields are
rejected. Command/publication writes and Outbox share the HTTP transaction. A worker in a fresh
transaction context observes only committed commands. An HTTP response lost after commit can
recover by its original GET receipt. No different key is generated to resolve an unknown result.
An already-published source revision cannot start another processing command; an exact old command
still reads its original receipt. A new processing configuration requires an unpublished revision.

The normal worker owns one in-process loop and discovers durable queued/running/waiting work after
restart. SQL still arbitrates the engine across processes. Unknown work retains ownership and waits
for an explicit same-command resume; a lost retrieval reply never launches a second engine query.
Failed current checks on an unstarted command stop it before network use. Current checks or readback
failures during active work retain unknown ownership, because the engine may still be running.

The existing local broker listener dispatches a distinct normal engine credential to the normal
broker. Legacy credentials retain the original G identity/budget path; a normal failure never falls
back to it. Construction performs no DDL, secret resolution, network request or budget creation.
Normal startup begins only the journal worker. Operator provisioning uses the selected rc2 public
provider-instance codec and a separate explicit once-only intent; secret-bearing readbacks remain
ephemeral, and a model registration is not supplier execution or a successful connection test.


## Agent online source answers (L04)

The normal runtime installs one shared knowledge port before startup. Existing assembly, entry,
model-policy, historical-read and conversation services retain that port; this avoids loading a
new resolver only into a state field while the actual workers still hold the legacy resolver.
Default installations retain the local TXT/MD path. The normal installation also validates text
PDF/DOCX and captured HTML projections; original source hashes, exact revisions and current File
rights remain necessary. Source projections stay within the existing extraction bounds.

A language question over an exact normal publication creates an ordinary retrieve command using
exactly one unexpired, owner-confirmed shared query budget for its published generation. Shared
confirmation explicitly includes the reader's Agent searches. Missing or overlapping live shared
budgets reject execution instead of silently selecting a different funding source. Owner-only
budgets are never automatically spent by Agent queries. Retrieval still checks caller/source rights
and the budget owner's model rights independently. Commands and ordinary greetings do not query.

The actor, publication, exact question and routing trace determine the original command key.
Routing's second authority check reads that same completed result, including after budget expiry;
it does not enqueue, wake a worker or spend again. A queue-response loss also reads the same receipt.
The initial routing worker waits at most 45 seconds outside platform transactions. A pending or
unknown result retains its command and returns a technical failure, never a fabricated no-hit or
a second query. Current limitation: a late result can be read through the command, but a failed
Agent routing turn is not automatically resumed. No engine-query loss recovery is claimed.

Hits quote source slices rechecked against the retained extraction digest and exact byte range,
with file label/name/hash, page/paragraph, source revision and command receipt. Quotes are not sent
to the Agent intent model. A normal empty hit list does not fall back to lexical matching of that
same source; existing legacy references keep their original local selector. No-hit can continue
ordinary intent/dialogue routing under its own model budget. Citations never cause Business writes.

The existing detail and retrieval pages resolve exact normal publications on reload. Explicit
unpublished generation selections are kept in the URL; no unique old generation is silently
converted to a normal execution selection. Historical revisions allow read/query selection while
processing and publication remain current-draft commands. Selected normal processing hides obsolete
legacy index/model state. New publication updates the same page's status from the actual readback.

## Exact rc2 tenant model and observed insert rejection

Normal dataset creation sends the immutable tenant model ID returned by provisioning, bounded to
128 identifier characters. The composite model/instance/provider display string is a separate exact
readback value, never the value inserted into rc2's `embd_id` column. Other model names fail readback.

An explicit local operator can reconcile rc2's specific MySQL 1406 `embd_id` insert failure only with
the original exact-name server diagnostic, matching dispatch timestamp/body, current authority and
a fresh empty dataset lookup. This appends an observed-rejection envelope to engine recovery and
marks the command failed, retaining the original unknown receipt. It is neither a successful engine
acknowledgement nor an automatic retry; absence alone or an unrelated error is insufficient. SQL
still refuses a terminal state if any other claimed dispatch is unresolved. The normal page may
then start a new corrected command for the same unpublished source generation and remaining budget.

Normal retrieval now uses a combined relevance floor of 0.3 with the existing 0.3 vector weight.
The response must carry a finite numeric similarity in [0,1]; malformed scores are failures, and
verified chunks below the floor are excluded. A zero-hit result stays empty. This normal setting
does not change the retained legacy rc2 codec. It is a conservative current-local default, not a
claim of general semantic QA quality or support for all cross-language paraphrases.

## 修订：安装管理员可确认知识预算，预算最长 90 天 — 2026-11-19

用户决定（2026-11-19）：“允许安装管理员确认”；“放宽到 90 天”。本节修订上文预算“由模型所有者确认”和一次预算最长 31 天（2678400 秒）的规定，原文保留为历史记录。

- 预算报价（`offer`）与确认（`POST budgets`）除已安装嵌入模型的所有者外，也接受安装管理员（沿用既有 `installation_admin/access` 判定，显式 DENY 仍然优先）；其他人员仍返回 `knowledge_budget_owner_required`。
- 预算记录的所有者仍是已安装模型的所有者（数据库约束要求预算所有者等于模型所有者，计费与凭据权限仍按其当前权限核验）；实际确认人记入事件上下文（审计）。
- 管理员只能确认共享的检索预算（`retrieve` + `authorized_knowledge_readers`）；`owner` 受众的处理预算仍只能由所有者使用。 （已由下方“追加（2026-11-19）：安装管理员也可确认处理预算”取代。）
- 预算最长存续由 31 天放宽到 90 天（7776000 秒）：报价字段 `max_lifetime_seconds`、预算领域校验同步修改；数据库只要求到期晚于创建，无需迁移。上限、幂等与其他确认校验不变。

### 追加（2026-11-19）：安装管理员也可确认处理预算并启动知识处理

用户决定（2026-11-19）：“也允许安装管理员”。预算仍归已安装模型的所有者（花费记在嵌入模型上），受众仍为 `owner`；实际执行人（安装管理员）作为命令的真实执行人记录，不冒充所有者。

- 授权：预算确认、命令启动与续跑接受预算所有者或安装管理员（`installation_admin/access`，显式 DENY 优先）。
- 数据库：迁移 `0100_knowledge_command_installation_admin` 只放宽命令守卫的“预算所有者必须是命令执行人”规则：执行人还可以是持有生效的 `installation_admin/access` 允许策略的平台角色成员；其余守卫（代数、配置摘要、过期）不变。降级时若存在仅由该规则允许的命令则拒绝。
- 不变：上限、费率、幂等、生成/配置摘要与出口检查。

## 修订：知识运行时按策略 ID 跟随当前出口策略 — 2026-11-20

用户批准（2026-11-20，“批准”）：已安装配置与生成中固定的出口策略修订不再要求与当前修订一致。

- 生成的出口引用与安装配置只按策略 `id` 比对（引擎、处理方案、嵌入模型仍精确比对）；安装时的 `revision`/`sha256` 保留为安装证据，不改写。
- 每次命令（处理、检索、预算报价与确认）检查：该策略存在，读取权限仍在，且当前决定仍允许引擎与模型两个目的地对安装分类放行；策略缺失、停用、被拒绝、目的地或分类被移除，仍返回 `knowledge_egress_changed`。
- 追溯：每个启动的命令在内容事件中记录实际检查的出口策略修订（`knowledge_execution.egress_checked`，含 `egress_engine_revision`、`egress_provider_revision`）；不新增列、不改命令载荷。
- 未改变：旧版 RC2 内容准入路径（`reference_resolution`）仍按精确修订固定。

## 不再有花费限额（R4，迁移 0105）

处理与检索不再需要用户创建预算：`POST …/commands` 的 `budget_id` 可省略，服务端为该命令自动创建一条归属模型所有者的记录性预算
（上限取表约束的最大值，仅作用量/归属记录）。`dispatch_guard` 不再检查预算耗尽或到期；`DispatchPlan.permits`/`execution_authority`
不再比较预算上限。预算行与实际用量继续保留。
