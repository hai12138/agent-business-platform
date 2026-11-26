# Exact model policy execution — current-local L03

Authority: the approved ordered local-system completion plan. This additive execution projection
does not change legacy metadata `effective:false` / `runtime_eligible:false`, credential
custodianship (A9: 登记保管人记录、按操作人角色授权；保管人不构成授权；后台执行以发起人授权；不提供明文查看),
or immutable Agent references. It is not completion of the whole L03/LiteLLM work.

## Selection and compatibility

An explicitly composed `GovernedAgentPolicyResolver` supports exact revisions of its operator-selected
Agent policy identities and model. An explicit empty identity set binds nothing. The owned policy
must belong to the Agent carried by the actual routing context. Historical explicit static bindings
remain available for compatibility; the old shared policy is not silently reclassified as an owned
policy. No implicit first model, latest revision, model discovery or fallback.
The Agent draft must explicitly bind a saved policy revision; a new Agent version retains it. Policy
edits do not replace old references. Current policy/parent disable remains effective, while their
configuration and limits come from the selected immutable revisions. Current model revision changes
require explicit rebinding and current credential qualification; old models never inherit new keys.

The first execution path is TEST Agent `fast` → `intent_classification`, using the existing exact
DeepSeek protocol and provider ledger. The current-local LiteLLM composition is separately specified
in [litellm-local-execution.v1.md](litellm-local-execution.v1.md), with its own adapter identity retained
on the routing/test evidence. Other task bindings can be inspected as configured but are
not claimed runtime-enabled. Analyst retains its separately approved execution profile. No automatic
retry or model fallback is introduced, including when retry_limit is positive.

## Limits and usage

The child inherits null limits from its exact parent; both child and parent ceilings are enforced.
Parent consumption aggregates all children; each policy identity aggregates all revisions, so a new
revision cannot reset usage. Before inserting a new provider claim, the same platform database
transaction/latch checks concurrency, rolling 60-second requests/tokens, UTC daily tokens/money,
UTC monthly money, timeout/output/context ceilings and currency. Timeout/output are reduced in the
actual admission. Unsupported currency conversion is rejected; no exchange rate is inferred.

Token reservation uses the codec's conservative documented 1,048,576 input-token bound plus output
ceiling, not an invented tokenization estimate. A smaller configured token/context budget rejects
before dispatch. Successful receipts replace reservations with actual validated usage. Unknown or
blocked completion retains monetary/token reservation; a pending claim retains its concurrency slot
after restart. A terminal unknown call releases the local concurrency slot but cannot be retried.
Money comparison uses decimal policy amounts and the provider's existing hundredths-unit tariff.
No alternate ledger, refund, expired-claim scanner or automatic re-dispatch is added.

The additive `model_policy_exact_execution` SQL changes only Agent policy revision resolution in
the existing source guard. It preserves current model/credential checks and installed protocol
extensions. Up/down are exact-pattern checked and idempotent. Down preserves history but may block
old policy revisions under the old implementation. Deployment must record backup and retained data.

## Read projection and UI

GET `/v1/model-policies/{id}/revisions/{revision}/execution` requires current policy read and, for
Agent policies, the existing Agent read check. No-store applies to errors and successes. It returns
exact route/model revisions, inherited limits, configuration/runtime-binding status, current usage
and the newest 25 metadata-only calls for this policy across revisions. Calls contain state, source
evidence kind, model/policy references, token/money values, timestamps and Trace; no prompt/key/output.
`runtime_bound` confirms composition only; per-call credential/authority/capacity checks still occur.
Reading, refreshing and saving policy configuration never invokes a supplier.

Existing policy pages display this separate projection and bounded call history. Execution-chain
observations add `model` source so a receipt can link to its actual provider claim. Historical and
synthetic evidence are labeled. Current selection remains explicit; errors never become empty success.

Local activation, actual quota/identity races, LiteLLM integration and paid acceptance must be
reported from their own evidence. Security waivers do not imply unlimited fees or external delivery.

## 不再限额（R4，迁移 0105）

模型调用不再有平台限额：策略 `Limits`（并发、频率、词元、上下文、金额、超时上限）不再被执行；
对话工作负载不再发送平台自定义的 `max_tokens`，仅当注册模型的 `call_settings.max_output_tokens` 显式定义时原样传给供应商并记录，
供应商返回更多也不使完成记录失败。准入不再推导或预留费用（`max_cost_minor_units` 仅为名义标记 1）。
完成记录仍保存实际词元与费用（非负校验）。`0105` 以外科手术方式重写 `platform_provider_execution.source_guard()`：
价格记录的 `max_tokens` 可缺省，完成不再因超过词元上限或预留费用被拒，单次准入的金额预算不再阻止领用（单次尝试限制保留）。
`PolicyUsageRepository.usage` 仍只读用量。
