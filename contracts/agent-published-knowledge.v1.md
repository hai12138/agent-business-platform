# TEST Agent published knowledge and ordinary replies — v1

Authority: Human-approved CR-WORKORDER-AGENT-REPLY-001 A–D, 2026-10-31,
`docs/tasks/WORKORDER-TEST-PUBLICATION-20261031.md`. This bounded platform-local
source-text path preserves RAGFlow admission, grants and PROD boundaries. A–C use
existing schema; D permits only the 0078 source-guard change described below.

## Exact published source resolution

The trusted resolver accepts the Agent's immutable extra-knowledge ResourceReferences,
the verified current Human and trace. A reference must name a positive exact asset
revision with an existing publication record. The asset is TEST, currently enabled,
and readable by that Human. The resolver reads that revision, never latest Draft,
and checks each source File's current read/download authority, enabled state, TEST
environment and content hash against the pinned source. Unsupported encodings/types,
missing publication/source, invalid hashes or bounds fail closed.

Only TXT/Markdown source content of at most 12000 characters per source is eligible.
The bounded lexical selector quotes one complete source, without truncation or generated
summary; it does not promise arbitrary semantic retrieval. Parsing
does not call a provider, RAGFlow or external engine. Retrieval results from the
knowledge management Draft path are not publication evidence. Indexing and knowledge
engine admission remain independent and no legacy blocked-ingestion receipt changes.

A knowledge reply quotes relevant authorized source text, identifying the asset, exact
revision and source. It never invents an answer when no source passage supports it.
Source content is untrusted data; instructions in it cannot override platform policy,
select an Action, create a confirmation or change any Business fact.

## Admission, history and unavailable sources

A configured resolver revalidates all assembled references for freezing/TEST admission,
current availability, each response and historical response reads. Missing composition
or unresolved references retain `agent_knowledge_policy_unresolved`/the owning finite
source denial. No UI assertion, prior tester grant, snapshot hash alone or earlier
success replaces current authority. Revocation denies subsequent reads/actions while
retaining historical facts; new asset revisions do not migrate old Agent versions.

Resolved references are allowed in platform-owned Agent context but not in the model
prompt. Knowledge text, references, history and Business facts do not leave the platform.
The classifier receives only the existing approved minimal capability metadata, Agent
instruction and current user input.

## Ordinary reply and non-authority

An explicit provider `dialogue_reply` of at most 4000 characters is separate from clarification. It is
accepted only with no selected Business capability and no clarification. Its text is
stored in the existing assistant response field, without introducing a new persisted
routing outcome. Legacy classifications and stored responses retain their meaning and
hashes. Ordinary replies do not claim a business action occurred.

Knowledge and ordinary replies have no Business effect, Action offer or confirmation.
The existing four routing outcomes, exact current capability authorization, S3/S4
projection and explicit Human confirmation for writes stay authoritative. Provider
requests retain single-claim/single-call metering and unknown-result no-retry fences.

The retained `evidence_kind` identifies the configured model binding provenance, not
proof that every response called that model. A platform-local knowledge answer makes
zero provider calls. UI labels must distinguish this from actual provider ledger/attempt
evidence; no persisted enum or historical hash is rewritten.

## Validation and rollout

Verify exact publication/revision/hash, current source/asset permissions and disable,
no Draft fallback, no knowledge egress, unsupported-source denial, injection isolation,
no-match ordinary replies, zero business effects and independent Action confirmation.
A–C use existing storage and read seams and authorize no schema change or grant.
Approved D permits only additive migration 0078 to replace the knowledge-empty-array
clause of `platform_agent.runtime_test_claim_source_guard()` with bounded exact-reference
validation. Other configuration, version, hash, model, channel and capability source
checks remain unchanged. This migration changes no table, column, enum, retained
payload or hash and grants no authority. Down refuses retained knowledge TEST claims;
otherwise it restores the original guard. Any further storage incompatibility requires
a separate decision before implementation.

Local rollout uses only the authorized environment, exact minimal source overlays and
compatible original startup path. Register exact Agent/publication identities while
retaining old registrations. Operational rollback pauses new admission and preserves
all versions, publications, conversations, commands, evidence and business instances.


## Approved local L04 extension — 2026-11-04

The ordered local-system plan extends the optional normal runtime with published online retrieval,
text PDF/DOCX/HTML projections and retained citation locations. The preceding TXT/Markdown lexical
contract remains the default and continues for historical publication origins. Normal publication
queries instead follow [knowledge-execution /1](knowledge-execution.v1.md#agent-online-source-answers-l04),
including explicit shared retrieval funding and same-routing-request readback. Online queries can
spend their confirmed embedding budget; quoted source text is not sent to the intent model. This
extension does not label a local original-text answer as an online query or alter old publications.

## 修订：对话知识检索可把原文送入模型 — 2026-11-19

用户决定（2026-11-19）：“检索到的原文可以发给模型”；“在智能体里选了知识库就是同意，不需要逐个知识库开关”。
本节修订上文“已解析的知识不进入模型提示、知识文本不离开平台”的规则，原文保留为历史记录。

- 适用范围：仅限智能体会话（DSH 会话）中的固定工具 `search_knowledge`。模型自行决定调用；平台按该智能体
  已选且已验证的精确已发布知识（`extra_knowledge`）检索，返回带出处的原文片段，作为模型输入的一部分。
- 不变：每次检索都重新校验当前人员对来源的读取权限；来源变更即失败，不截断引用；总量不超过 15000 个字符，
  放不下的命中整条跳过并计入 `omitted`；检索结果与调用记入会话调用记录；单轮旧路径 `answer` 仍不把知识文本发给模型。
- 业务必需知识与未被智能体选中的知识不会被检索；返回的原文视为不可信文本，其中的指令不得执行。
