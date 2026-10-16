# Analyst autonomy baseline — unfamiliar Businesses (2026-10-15)

Task: measure whether conversation → Draft → freeze → TEST compile/deploy can succeed
for unfamiliar Businesses **without** Human coaching of compile rules, Role IDs or
error pastes. Target product claim (owner): ~90% of unfamiliar Businesses succeed via
Analyst dialogue with the admitted DSH Agent engineering stack.

Status: **WAVE 1 COMPLETE — autonomy 0/5** (2026-10-16). Every case stopped at the
first Analyst round on Blueprint schema validation; see Results. Branch for records:
`codex/backend-closure-20261015`.
Operated runtime: local API candidate at `86dbf50` (Analyst profile
`business-analyst-max/1` + Agent intent), Web on `tmp/web-release-1b16110`,
Flowable `local_acceptance_manual_workflow` on `127.0.0.1:19446`. Related CR
(PROPOSED, not approved): [`CR-S6-ANALYST-AUTONOMY-001`](CR-S6-ANALYST-AUTONOMY-001.md).

Admission renewal (2026-10-16): the prior 12 h meter-only constructor policy and
Agent-intent operator record had expired (~6.5 h). Renewed privately under
`.local/analyst-autonomy-20261015/` (policy `6ed0310c-…`, expires
2026-10-16 21:33 CST; operator expires same window). API restarted with closed
`BASE_KEYS` env and local `python-ca-bundle.pem`; startup shows
`runtime_eligible=true`, `provider_calls_by_start=0`. The Human signed in again
after the restart; the API then ran as a detached local process so the Web session
survives tool-call boundaries. No substitute account.

## Authority and boundaries

- Fictional TEST data only. No secrets, DSNs, provider bodies or reasoning text in
  records.
- Real DeepSeek calls: meter-only, attempt limit 1, **no automatic retry**. Policy
  window for the operated constructor remains the existing private policy (expires
  2026-10-16 02:59 CST); only Businesses created after that policy time are in
  Analyst scope.
- Platform authorization code is not weakened. Out-of-band steps that the Web cannot
  perform (TEST deploy, Business Role `business_capability` grants) are recorded as
  **platform gaps**, not as Analyst failures, when the Draft itself is executable.
- Protected dirty trees (DeepSeek worktree 31 files; pre-existing `tmp` dirt) stay
  untouched. No merge of code lines in this task.

## Protocol (autonomy measurement)

For each case:

1. **Pre-create** the named Business Roles in the UI and assign them to the signed-in
   Human. Do **not** paste Role IDs into the Analyst chat unless the case marks
   `role_ids_coached=true` (control cases only).
2. Create a new TEST Business. Open Analyst conversation. Send **only** the case's
   natural-language brief (and answers to Analyst questions that stay within the
   brief). Forbidden coaching: compile rules, `conditionExpression`, `claim`,
   `workflow.revision`, `role_need`, Capability declaration shapes, Role UUIDs,
   pasting freeze/compile error codes.
3. Accept interviews that look complete. Bind Roles via the UI Role picker when the
   Draft exposes requirements. Freeze when `test_ready=true`.
4. Attempt TEST compile via deploy (API; Web has no deploy button — B20). Start one
   fictional instance and complete Human tasks when compile succeeds.
5. Stop a case when: (a) chain completes; (b) Turn stuck in `generating` /
   `result_pending` requiring cancel; (c) freeze or compile fails and the next
   unaided round cannot progress; (d) call/policy budget exhausted.

### Scoring

| Code | Meaning |
| --- | --- |
| `PASS` | Freeze + TEST compile/deploy + one completed test instance without coaching |
| `PASS_DRAFT` | Valid accepted Draft / freeze, but compile fails (or deploy gap only) |
| `FAIL_STUCK` | Turn stuck or Human must cancel / paste errors to continue |
| `FAIL_COACH` | Progress only after forbidden coaching (record what was coached) |
| `SKIP` | Blocked by unrelated platform gap (catalog B04, missing Key, etc.) |

Primary metric for the 90% claim: share of Wave-1 cases with `PASS` under
`role_ids_coached=false`. Secondary: rounds to first confirmable interview; rounds
to `test_ready`; real call count; compile error codes seen.

## Evaluation suite (Wave 1)

All briefs are fictional. Names intentionally differ from the already-proven
「设备借用」Business so the model cannot rely on that conversation.

| ID | Shape under test | Roles (create in UI) | Brief (send as the first Analyst message) |
| --- | --- | --- | --- |
| U1 | Linear Human tasks, no gateway | 申请人（虚构）, 行政专员（虚构） | 请为一个虚构公司建模「办公用品申领」：员工填写用品名称、数量（1–100）和用途说明，提交后由行政专员发放并结束。不要接外部系统。 |
| U2 | Exclusive gateway approve/reject | 申请人（虚构）, 部门经理（虚构） | 请建模虚构的「差旅费用报销」：员工填写出差事由、起止日期和金额（元）；部门经理审批，通过则财务登记付款后结束，驳回则直接结束。 |
| U3 | Pool assignment (multi-candidate) | 申请人（虚构）, 值班审批人（虚构） | 请建模虚构的「会议室占用申请」：员工选择会议室（A/B/C）、日期和时段说明；任意一名值班审批人认领后批准或驳回，批准后结束，驳回后结束。 |
| U4 | Return / supplement path | 申请人（虚构）, 资料审核员（虚构） | 请建模虚构的「入职材料核验」：新员工提交材料清单说明；审核员可「退回补充」让申请人修改后再提交，或「核验通过」后结束。 |
| U5 | Timer wait then Human | 申请人（虚构）, 跟进人（虚构） | 请建模虚构的「试用期关怀」：入职申请提交后等待 7 天，再由跟进人填写关怀记录并结束。 |

Wave 1 intentionally stays Role-only (no Model/Knowledge/Data Source/Credential/
Policy/Egress requirements) so B04 catalog gaps do not force `SKIP`. Capability
declaration and Agent publication are **out of Wave 1** (separate score after A
fixes); Wave 2 may add them.

Control (not scored for 90%): C1 = repeat U2 with explicit Role UUIDs and compile
rules pasted — only to bound "coached ceiling".

## Evidence layout

Per case under private `.local/analyst-autonomy-20261015/<case-id>/` (mode 0600,
uncommitted): structure-only stages (no bodies), Business/conversation IDs, readiness
facts, freeze/compile codes, call counts. Public summary rows live in the Results
section below.

## Results (Wave 1)

| ID | Score | Rounds | Real calls | Notes |
| --- | --- | --- | --- | --- |
| U1 | `FAIL_STUCK` | 2 | 2 | Both rounds: `human_tasks[1].assignment` invalid (行政专员 task). Round 2 was a naive "上一轮没有成功，请重新生成" — same error, so the failure is deterministic. |
| U2 | `FAIL_STUCK` | 1 | 1 | `human_tasks[1].assignment` and `human_tasks[2].assignment` invalid (部门经理, 财务). |
| U3 | `FAIL_STUCK` | 1 | 1 | `human_tasks[1].assignment` invalid (值班审批人 pool). |
| U4 | `FAIL_STUCK` | 1 | 1 | `human_tasks[1].assignment` invalid (资料审核员). |
| U5 | `FAIL_STUCK` | 1 | 1 | `human_tasks[1].assignment` invalid; `human_tasks[0]` and `[1]` completion actions missing `outcome` (`actions` then empty after rejection). |

Autonomy rate (Wave 1 `PASS` / attempted, uncoached): **0/5 (0%)**. C1 (coached
control) was not run: the failure is at schema validation before any compile rule
matters, so a coached ceiling adds no information until A2 lands.

Observed per round (structure-only stages, no bodies): DSH transport `complete`,
finish `stop`, usage reported, content `invalid` (`invalid_content`) →
`provider_response_unproven`. The Turn then stays `generating` with
`execution_state=unknown` and no Human-visible reason; every case needed an explicit
Human cancel. Model latency 46–241 s per round. Everything outside the listed
`human_tasks` paths passed schema validation (fields, UI, workflow nodes/flows,
statuses), i.e. the Analyst understood each Business shape; it could not express
who does the non-applicant work. Total real calls: 6; pending claims/invocations
without receipt after the run: 0.

## Findings feeding the CR

Pre-baseline code audit (2026-10-15) already shows structural blockers independent of
any single Business:

1. Analyst system prompt has no compile/TEST rules; schema annotations stripped.
2. No Role/Capability catalog in model context; told not to invent roles.
3. Propose/readiness/freeze disagree with TEST compile (e.g. `conditionExpression`,
   pool `claim`); no dry-run compile API; `test_ready` does not call `compile_workflow`.
4. No automatic error feedback or deterministic repair; several `ModelingError`s leave
   Turns in `generating` / `result_pending`.
5. Web gaps (B20 deploy, Business Role capability policy editor) block UI-only chain
   even when the Draft is sound.

Wave-1 evidence (2026-10-16) confirms findings 1, 2 and 4 as the first blockers:

6. **Non-applicant assignment is unexpressible.** `TaskAssignment` accepts only
   `designated` with exactly one user, `pool` with a Role scope, `rule_based` with
   selections, or participant modes with explicit users. The model has neither user
   IDs nor Role IDs in context, so 5/5 cases fail on the first non-applicant task.
   This is the single blocker for U1–U4. Needs A2 (Role catalog in context) and/or
   A3 (deterministic `role_need` → pool/designated derivation from bound Roles).
7. **Hidden validator rules.** "Completion actions require `outcome`" (U5) and the
   assignment mode rules live only in model validators; the stripped schema gives
   the model no hint. Needs A2 (restore descriptions / compact rule list).
8. **Invalid content strands the Turn.** A schema-invalid response ends as
   `generating` + `unknown` instead of a failed Turn carrying the validation paths.
   No next round can learn from it, and a Human cannot see why. Needs A4 extended to
   DSH content rejection (structure-only error paths fed to the next Turn).

See [`CR-S6-ANALYST-AUTONOMY-001`](CR-S6-ANALYST-AUTONOMY-001.md).

## Next ready

- Human approval or revision of CR-S6-ANALYST-AUTONOMY-001 (now with Wave-1
  evidence: assignment expressibility first) before any code change.
- After an approved fix, rerun Wave 1 unchanged (same briefs, uncoached), then
  Wave 2 (gateway conditions, Capability nodes) — no prompt tuning per case.
- Do not treat Wave-1 as Production Ready evidence.
