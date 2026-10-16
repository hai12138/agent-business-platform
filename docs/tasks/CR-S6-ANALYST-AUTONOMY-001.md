# CR-S6-ANALYST-AUTONOMY-001 — Analyst autonomy for unfamiliar Businesses (TEST)

Status: **APPROVED 2026-10-16 by the Human owner: A1, A2, A3, A4, A4b, A5.** Implementation
on task branch `codex/analyst-autonomy-20261016` (from `codex/agent-intent-real-provider-20261015`
@ `1720029`); approval is limited to the changes described below. Requested 2026-10-15 after
[`LOCAL-CORE-CHAIN-RUN-20261015`](LOCAL-CORE-CHAIN-RUN-20261015.md) and the
[`ANALYST-AUTONOMY-BASELINE-20261015`](ANALYST-AUTONOMY-BASELINE-20261015.md) audit:
the local TEST chain can complete when a Human coaches Role IDs and compile rules, but
the product goal is that ~90% of **unfamiliar** Businesses succeed through Analyst
dialogue with the admitted DSH stack without that coaching. This CR does not authorize
any code, contract, migration or prompt change until Human approval of named options.

**Amendment A4-M (APPROVED 2026-10-16 by the Human owner).** The Wave-1 rerun showed that
the A4/A4b feedback message cannot be persisted: migration `0035`
`analyst_message_guard` admits assistant messages only for `questions` / `proposal`
Turns, so the failed-Turn transaction rolls back and the Turn stays `generating` /
`result_pending`. Approved: one additive migration `0074` that also admits an assistant
message for a provider Turn whose status is `failed` and whose payload carries a
`failure`; a disposable-PG integration test; candidate rebuild, API restart and a full
Wave-1 rerun from U1. The "no migration" statement under Impact is superseded only for
this guard. Also approved for the rerun: pre-create 财务（虚构） for U2 (the brief
names it; the Wave-1 setup table omitted it).

**Amendment A4-M scope extension (APPROVED 2026-10-16 by the Human owner).** The
disposable-PG test showed that the first rejection comes earlier: migration `0041`
`analyst_failure_guard` requires a failed Turn payload to equal the generating payload
except `status` / `revision` / `trace_id` / `updated_at`, so the A4 `failure` field is
refused before the message guard runs. Approved: `0074` also widens
`analyst_failure_guard` to admit exactly one object-valued `failure` on the single
`generating` -> `failed` transition of a provider Turn that has none; every other field
stays fixed. Down refuses a retained `failure` or failed-Turn feedback.

## Current sources

- Analyst host system message and schema attachment:
  `services/dsh-gateway/model-validation/src/bridge.ts` (~490–504) — short guidance +
  JSON Schema only; no compile rules, Role/Capability catalogs or few-shots.
- Schema sent to the model strips `title`/`description`/`default`/`examples` and only
  forces discriminator tags into `required`:
  `services/dsh-gateway/model-validation/validate_analyst.py` (`prompt_schema`).
- Model context = Draft + latest message + history (+ optional `pending_proposal`):
  `apps/api/agent_platform_api/analyst/domain.py` (`ProviderAnalystContext`). Resource
  search is a separate Human API, never injected into the prompt.
- Contracts: `contracts/business-analyst-core.v2.md` (no tools, no automatic retry;
  `invalid_proposal` may fail the Turn; other failures unspecified);
  `contracts/business-modeling.v2.md` (~62–64) documents that freeze/Test Ready is **not**
  the executable TEST contract.
- Propose / readiness / compile disagreement:
  - Propose accepts BPMN with sequenceFlow children and pool tasks without `claim`
    (`business/domain.py`, `business/service.py`).
  - Readiness `_connected_workflow` ignores flow children and claim/routing
    (`business/readiness.py`).
  - TEST compile rejects `source execution expressions prohibited` and
    `pool requires explicit claim` (`runtime/graph.py` ~52–54, `runtime/compiler.py`
    ~73–76). Compile runs only inside `RuntimeService.deploy`; **no dry-run API**;
    `test_ready` does not call `compile_workflow`.
- Turn closure: worktree `analyst/provider_service.py` fails the Turn only for exact
  `invalid_proposal`; `workflow_revision_reused` and other `ModelingError`s leave
  `generating` / `result_pending` (live Round 6 in LOCAL-CORE-CHAIN-RUN).
- No deterministic normalization: revision bump, claim injection, `role_need` fill,
  stripping of `conditionExpression` are all absent
  (`business/proposals.py` `DeterministicProposalProvider`).
- Catalog gap B04 (separate CR
  [`CR-BC-B04-modeling-resource-catalog-20261015`](CR-BC-B04-modeling-resource-catalog-20261015.md)):
  Model/Knowledge/Data Source/Credential/Policy/Egress never resolve — Wave-1 baseline
  stays Role-only to isolate Analyst logic from B04.
- Web gaps (out of Analyst prompt scope but on the same chain): no TEST deploy button
  (B20); no Business Role `business_capability` policy editor; model-policy binding is
  manual IDs.

## Wave-1 evidence (2026-10-16)

Uncoached real DeepSeek runs, 5 unfamiliar Businesses, 6 calls: **0/5 PASS**. Every
round returned a complete, schema-shaped `interview` whose only defects were in
`runtime_definition.human_tasks` (details in the baseline record):

- 5/5: the first non-applicant task's `assignment` is invalid. The model has no user
  or Role IDs, so no valid `designated` / `pool` / `rule_based` assignment exists for
  it. A naive re-ask reproduced the same error (deterministic, not sampling noise).
- 1/5: completion actions without `outcome` (validator-only rule).
- 5/5: DSH content rejection (`invalid_content` → `provider_response_unproven`) left
  the Turn `generating` + `unknown`, with no reason visible to the Human; each case
  needed a manual cancel.

Consequences for the options below: A2 (Role catalog + rule guidance) and/or A3
(assignment derivation from Roles) is the first-order fix; A1 matters only after
Drafts become schema-valid. A4 as written does not cover this case, because the
rejection happens at the DSH content boundary before `propose`. **A4b (new, needs
decision):** classify "transport complete, finish `stop`, content schema-invalid" as
a failed Turn carrying structure-only validation paths (no body), instead of
`unknown`. This touches the `business-analyst-core` unknown-outcome rule and needs
explicit approval.

## Options

**A1 — Align Draft gates with TEST compile (recommended).** Extract the executable
rules from `ControlledGraph` / `compiler.py` into a shared pure checker. Call it from
`ModelingService.propose` (reject as typed `ModelingError` / `invalid_proposal` with
stable codes) and from readiness so `test_ready` implies compile-success for the current
Draft. Add a **dry-run** compile endpoint (no deployment row) for Designer/Analyst
diagnostics. Retain deploy-time compile as the authority. Document the alignment in
`business-modeling` (new minor) and retire the “freeze ≠ executable” split for the
rules that A1 covers.

**A2 — Inject non-authoritative catalogs and compile guidance into Analyst context.**
Extend `ProviderAnalystContext` (additive optional fields; exclude `None` to preserve
old hashes) with: (1) the Human-authorized Role search snapshot for the current
owner (id, version, name/description only); (2) a bounded, versioned **compile
guidance** string derived from the shared checker (not free-form product logic in the
prompt); (3) optional published Capability catalog entries when Capability runtime is
enabled. Keep “context is data, not authority”; Human confirmation and existing bind
APIs remain mandatory. Update `business-analyst-core` / provider context contract.
Restore schema `description` for fields that encode compile-relevant constraints, or
attach an equivalent structured guidance object — do not rely on stripped JSON Schema
alone.

**A3 — Deterministic normalization before propose.** After schema-valid
`AnalystResponse` and before / inside proposal application, apply exact, tested
rewrites that do not invent business meaning: bump `workflow.revision` when workflow
or `runtime_definition` bytes change; remove sequenceFlow children (platform injects
routes at compile); ensure pool tasks have `claim` with `actor=candidate` when
assignment mode is `pool`; derive `role_need` requirements when node assignments
already reference Roles. Each rewrite must be idempotent and covered by unit tests.
Unknown shapes fail closed (no silent invention of Roles or Capabilities).

**A4 — Closed-loop Turn outcomes (no automatic provider retry).** Widen the
`invalid_proposal` path so every `ModelingError` from propose (including
`workflow_revision_reused`, `proposal_has_no_changes`) ends the Turn as **`failed`**
with a stable, Human-visible code/message (and optional structured detail the **next**
Human message may reference). Persist a bounded assistant/diagnostic fact the UI can
show; if A2 is approved, allow the next Turn’s context to include the prior failure
codes for the same Business (still one provider call per Human message; `retry_limit`
stays 0). Unknown provider completions remain cancel-only per existing core contract.

**A5 — UI chain gaps (optional, separable).** Add Designer TEST deploy action (B20)
calling existing `POST /v1/workflow-deployments`; add Business-domain policy editor for
`business_capability` grants on Business Roles (reuse platform editor patterns with
domain filter removed for BUSINESS). Does not change Analyst generation; unblocks
UI-only runs after a sound Draft.

Recommendation: approve **A1+A2+A3+A4** together for the 90% claim; A5 as a follow-up
or same approval if UI-only operation is required in the same milestone. A2 without A1
still ships unsound Drafts; A1 without A2/A3 still depends on model luck; A4 without
the others only improves operability of failures.

## Impact

- Domain: shared executable checker; optional context fields; deterministic rewrites;
  Turn failure taxonomy. No new permission verbs in A1–A4. A5 adds UI over existing
  deploy and policy APIs — confirm no new grants beyond what the API already requires.
- UI: A4 surfaces failure codes in Analyst interview; A5 adds deploy + Business Role
  policy controls. No Figma formal-board change unless A5 layout needs a CR against
  Frozen UI Rules (stop if so).
- API/contracts: additive Analyst context fields; modeling contract note that
  `test_ready` implies A1 compile rules; optional dry-run deploy/compile route;
  business-analyst-core Turn failure text. Existing Frozen snapshots unchanged.
- Data: no migration required for A1–A4 if context is request-scoped; A5 none.
  Historical Drafts are not rewritten; normalization applies to new proposals only.
- Dependencies: none new (existing DSH pin, Flowable, bpmn stack).
- Security/egress: Role catalog in prompt is id/version/name only for Roles the Human
  can already search; still fictional TEST data to DeepSeek under existing admission.
  No secrets, no reasoning retention, no provider body logging.
- Operations: more predictable real-call spend (fewer coached re-rounds); still
  meter-only, attempt 1, no automatic retry. PROD unchanged. B04 remains a separate
  gate for non-Role catalogs.

## Compatibility and existing versions

- Frozen / Published Versions: untouched.
- In-flight Drafts: may start failing propose with new codes once A1 lands — that is
  intended (earlier failure). Provide Human-visible messages (A4).
- Old Analyst context hashes: optional fields omitted when absent.
- `contracts/business-modeling.v2.md` freeze≠executable wording must be revised only
  for rules A1 covers; remaining engine-only checks stay documented.

## Validation

- Unit: shared checker parity with current `compile_workflow` rejections; each A3
  rewrite; Turn failure for every `ModelingError` from propose; context hash stability
  without optional fields.
- Integration (PG disposable): propose rejects former compile-only fixtures; readiness
  `test_ready` false until compile rules pass; dry-run then deploy idempotency.
- DSH offline: prompt/context shape with catalogs/guidance; schema description policy.
- Baseline: re-run
  [`ANALYST-AUTONOMY-BASELINE-20261015`](ANALYST-AUTONOMY-BASELINE-20261015.md)
  Wave 1 uncoached; report autonomy rate vs pre-change baseline. Do not delete or
  weaken existing tests.
- Web: interview failure display; A5 deploy/policy if approved.
- `python tools/validate_baseline.py` after baseline/ADR/contract edits.

## Rollback

- Feature-flag or composition switch to skip A2 context fields and A3 rewrites;
  revert A1 propose/readiness hooks while leaving deploy-time compile authoritative.
- Dry-run endpoint can be disabled independently.
- No data migration to reverse; failed Turns remain history.

## After approval

Update `ARCHITECTURE_BASELINE.md` (Analyst / modeling section),
`business-analyst-core` (and provider context if versioned), modeling contract minor,
this record, the baseline task doc, and `docs/PROJECT_STATUS.md` known-gaps pointer.
Implement on a task branch; do not silently merge the three existing code lines.

## Out of scope (explicit)

- B04 full catalog semantics (separate CR).
- Automatic provider retry, spend ceilings changes, or PROD activation.
- Knowledge engine, Calendar, WeCom/Feishu, S7 release.
- Merging `codex/deepseek-connection-20261012` /
  `codex/agent-intent-real-provider-20261015` / `codex/backend-closure-20261015`.
