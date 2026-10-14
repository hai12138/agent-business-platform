# S6 Business composer and local modeling scope

Status: in progress. Base `95a49a4`; branch `codex/deepseek-connection-20261012`.
Codex owns frontend, backend, review and exact local release. Cursor has no task.

## User request and evidence

The Human reports that reading an unknown result leaves the input uneditable, and a
new Business using the same fictitious test description receives an account-permission
403. Finite read-only reconciliation confirms the new self-owned Conversation is
active and created within the existing core window; its initial goal hash matches the
approved fictitious case. Its only Turn is accepted, without a job, admission, claim or
Proposal. The older unknown and all seven claims/completions are unchanged.

Two separate restrictions caused the experience: the textarea reused the submission
lock, and the ignored local activation required one exclusive Business/Conversation.
It folded this scope rejection into credential_denied, then the client labeled every
403 as a role permission failure. A definite rejected invocation also remained marked
uncertain after a read of the unstarted accepted Turn.

## CR-S6-COMPOSER-SCOPE-001

The latest request clarifies the already authorized local fictitious Business core
test: current-Human newly created modeling Businesses must not be pinned to a single
Business ID or exact prompt template. This is bounded to the same Human, TEST model,
revision, credential generation, existing creation cutoff and unrenewed approval
expiry (13:49:46 Asia/Shanghai). It does not open old/unrelated Businesses, PROD,
other owners, real customer data or Business Runtime. Only a Human click dispatches.
Exact Business egress and explicit deny, current authority, idempotency, accounting,
unknown preservation, per-call ceilings and Human Proposal confirmation remain.
No account grants, credential changes, aggregate quota changes or migrations occur.

An explicit new local composition mode accepts the current Human's new active
test-modeling Businesses. The old single-selection mode remains the default and its
selection file stays unchanged; no caller-supplied request can select the new mode.
The deployment pins the new helper bytes while reusing the unchanged policy/scope.
Scope rejection has the closed code analyst_scope_denied and HTTP 403; real authority
rejection retains its original code. The browser only retains allowlisted finite
codes, never arbitrary response text.

Editing unsubmitted text is independent of permission to submit. Pending/unknown
results and status-read errors permit composing text, but do not enable sending.
Reading status preserves that text; account/Conversation changes clear it. The UI
must not claim unsent text is durable server data.

Only a confirmed 403 from the actual invocation POST can be marked definitely
rejected. After a deliberate status read proves the same Turn is legacy accepted
with no job, the existing explicit continuation may become available. A qualification
GET rejection, lost response, 5xx, malformed receipt, generating or unknown Turn
must not use that recovery branch. Existing pre-dispatch read recovery remains
separate. Reads never POST; continuation rechecks fresh
server state and the backend lock/claim boundary.

## Scope, verification and rollback

Sources: AGENTS, canonical README, CONTEXT, PROJECT_STATUS, Business core/dialogue/
status tasks, Product/Architecture/UI/Frozen UI/Execution/DoD baselines, temporary
development access, Analyst v1 and model configuration v2. No Figma layout or
navigation change; use the existing composer, notices and continuation action.

Frontend writer owns composer/hook, model client, HTTP finite error metadata and
their focused tests/fixture. Backend writer owns only the new ignored guard and
synthetic guard/egress tests. Root owns the bounded CredentialError code/API regression,
public contracts, unprotected Product baseline, docs, browser runner and exact release.
Independent review covers scope/current checks and no-retry behavior. All 31 W04 and
66 main protected paths stay byte-identical and unstaged.

Reproduce editable-input and second-Business failures before fixing. Verify typing,
read preservation, zero POST under unknown, session/route isolation, finite 403 codes,
definite-reject versus ambiguous-response recovery, multi-Business own scope, default
single compatibility, expiry/model/owner/egress rejection and no helper-driven request.
Run focused tests, static checks, clean-candidate build and isolated Chrome. The local
load uses only exact reviewed overlays on ba9a2f6; startup never invokes. Compare real
finite before/after facts and protect the old selection. Rollback restores the previous
Web/API bytes and closes new dispatch while retaining all records and new egress facts.
Stop after the local repair; real generation, Proposal approval and Draft persistence
remain separately unpassed. No real model request is part of this validation.
