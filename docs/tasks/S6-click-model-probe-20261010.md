# User-triggered model connection probe

Status: PASS_WITH_LIMITATIONS (bounded code and synthetic verification). Entry HEAD `3a851cea8b4d3feeba84997a3f853d350bd91b00` on
`codex/s6-c5-runtime-20261008`. The Human authorized only the model configuration,
temporary Web credential and explicitly confirmed connection-test flow. Other work
remains paused. No real credentials, paid calls, existing account grants, persistent
credentials, network security changes or unverified migrations are authorized.

## Scope and retained boundaries

Reuse the existing Registry/credential UI, independently granted test/use permissions,
single-process memory store, durable Provider claim/completion accounting, public-IP
pinning, normal TLS, current egress policy and unknown-without-retry semantics.
No Analyst worker, historical queue scan, background discovery or automatic retry.
Only the newly confirmed request may be dispatched. Unsupported protocols must be
explicit and disabled; saved metadata is not protocol qualification.

The existing real wire adapter is `deepseek-chat/1` at its exact fixed endpoint and
currently accepts only `deepseek-flash`. The four archived Provider originals remain
preserved; no unsupported model or endpoint may be treated as compatible. This record
does not qualify that literal against a real supplier.

An operator-approved connection-only policy must remain distinct from a Human's
per-request confirmation. It must bind provider/destination, supported protocol/model,
valid tariff, expiry and aggregate money/attempt ceilings without requiring a future
credential generation. On confirmation, the server binds the current saved revision,
credential generation and exact policy; it never fabricates grants or egress permits.
The product must show the fixed outbound probe, currency, maximum charge, one attempt
and expiry before confirmation. Repeated confirmations must not reset aggregate caps.
Enabling the mechanism is not approval to create an actual operator policy or spend.

## Start gate and protection

Read AGENTS, canonical README, CONTEXT, PROJECT_STATUS, Product/Architecture/Access/
UI/Frozen UI/Tech/Execution/DoD baselines, ADR index and authorization/PostgreSQL ADRs,
model-credentials contract, approved local-model CR, real HTTP runtime record and
existing local launchers. P0 > P1 > P2 > P3 > P4 > P5 applies.
No repository `.agents` skill directory exists.

The old protection helper expects an obsolete input shape and raised KeyError before
writing output. Direct comparison against the newer `reconnect-20261010-start.json`
verified protected41, dirty42, originals9, locks5 and backups2 without mismatches.
The early October 8 snapshot predates approved Provider integration and is not a
replacement baseline. Existing modified/untracked work remains protected, including
the unrelated 0060/0068 drafts. No other development window is resumed.

## Validation and stop

Use only synthetic keys and controlled transports. Verify request structure, unsupported
models, denied authority/egress, private-IP/TLS rejection, budget exhaustion, concurrent
duplicate clicks, timeout/unknown, refresh/restart without dispatch and secret redaction.
Run scoped static checks, relevant tests, Web build and browser flow checks. Keep real
supplier integration and Human visual approval separate. Do not run the full project
suite. If API restart is needed, disclose that its memory-only keys are lost.
Stop after the bounded handoff or an unresolved authority/architecture conflict.

## Approved continuation and provenance

The Human explicitly authorized continuation of these uncommitted model changes,
ordinary code repair, synthetic transport tests, targeted build/browser evidence and
local checkpoints. The earlier three-command connection diagnostic is finished and
is not the scope of this implementation. The changes were produced by this task's
prior execution and continued here; they were not adopted from the protected Provider
originals or S7/0068 work. Existing PROJECT_STATUS remains protected and historical.
The additive offer/confirm contract and UI confirmation implement that bounded approval.

## Delivered behavior

- A connection-only operator policy is independent of a not-yet-created credential
  generation. Each explicit confirmation pins the current revision/generation, exact
  policy hash and one durable allocation, then invokes only its new test after commit.
- The budget ID aggregates full allocations across generations and idempotency keys;
  failed, unknown and unexecuted attempts retain their reservation. Existing ledger,
  permission, egress, IP pinning and normal TLS enforcement remain in force.
- No background queue scan, Analyst dispatch or automatic retry. Default startup is
  still unconfigured. The explicit new launcher mode excludes the legacy runtime.
- Unsupported protocol/model/endpoint configurations remain metadata-only. No Provider
  adapter, permission catalog, schema, migration, lockfile or Figma board was changed.
- The existing model dialog shows fixed outbound content, endpoint/model, currency,
  maximum charge, expiry and a separate checkbox before the one-time submit.
  Fixture styling matches the app imports; screenshot capture waits for the enabled
  button's final color rather than recording a transition frame.

## Operator inputs still required (no real values created)

The private JSON follows ConnectionProbePolicy in provider_execution/probe_confirmation.py:

| Fields | Required decision/input |
| --- | --- |
| schema_version, project, environment, action | connection-probe-policy/1, local_acceptance_manual, TEST, allow_confirmed_connection_probe |
| id, approved_by, approval_reference, expires_at | Actual operator approval identity, traceable reference and bounded expiry |
| provider_name, protocol, endpoint, deepseek.model | Qualified supplier/model selection; current UI accepts DeepSeek, deepseek-chat/1, https://api.deepseek.com/chat/completions, deepseek-flash only |
| provider, destination | Actual resource_id UUID plus exact version for each; no latest/current/wildcard |
| budget | Stable dedicated resource_id and approved exact parent version; do not recycle IDs to reset ceilings |
| currency, max_cost_minor_units, total_minor_units, attempt_limit | Approved ISO-style currency code, per-call and aggregate minor-unit ceilings, total attempt cap |
| deepseek.max_tokens | Approved output token ceiling |
| deepseek.input_minor_units_per_million, deepseek.output_minor_units_per_million | Current tariff in the same currency's minor units per million tokens |
| deepseek.price_reference, deepseek.price_valid_until | Exact tariff resource/version and validity cutoff |
| allowed_addresses | Explicit current global IP pins for the approved endpoint; no private/loopback/multicast addresses |

Also required: an existing current egress policy allowing Public fixed-probe data to
that destination; normal trusted TLS; existing independently granted registry read/
update/test_connection, credential read/provision/use and model_policy read rights.
Registry creation and policy updates require their existing separate grants. No actual
roles, credentials, network/trust settings or egress policy were changed here.
The exact supplier model literal has not been commercially qualified. Public supplier
documentation lists it, but this does not prove account access or real connectivity.
An actual mismatch must be reported and repaired within the authorized model slice;
never silently rewrite a saved model, alias another protocol or fake success.

The policy file must be owner-private (0700 containing directory, 0600 single-link file,
no symlink components). Enable only after actual approval with the existing isolated
`local-acceptance-api` launcher, existing profile/certificate/private-key/start record,
`--local-state --connection-probe-policy <absolute-private-file>`. Do not combine
`--provider-transport` or `--provider-snapshot`. No actual policy was generated or enabled.

## Human Web sequence once operator setup is approved

1. Log in at the existing local Web login; open Settings / Models. Save a TEST/cloud/
   Chat configuration matching the implemented supplier, model and endpoint.
2. Open its existing credential dialog and enter the Key there only. Read state after
   save until the current generation is available. The Key is process-memory-only.
3. An authorized Human uses the existing model-policy page to bind exactly this new
   registry revision to TEST platform_ai / business_modeling, platform scope and cloud
   data location. Exactly one matching current policy is required. Unsupported quota
   dimensions must not be silently cleared; a conflicting existing policy needs its
   own approved change. Provision/replacement advances the revision, so rebind then.
4. Reopen the current model dialog, read the test conditions, check the displayed target,
   content and cost, tick confirmation and submit once. Read result with the GET-only
   refresh. Unknown/lost response is not permission to resend; retain the test ID.
5. Process restart/expiry needs fresh Web Key entry and a new exact policy binding.
   The same approved operator profile can cover the new generation until its limits or
   expiry are reached; aggregate reservations do not reset. No snapshot editing is needed.

## Verification and evidence

Ignored local evidence: `.local/model-click-probe-20261010/`.

- Focused Python suite: 175 passed, 12 skipped (shared integration DSN deliberately
  absent); separate exact-target PostgreSQL suite: 3 passed in 11.01 seconds.
- Dedicated synthetic PG database only: allocation exhaustion, replay/no resend,
  historical accepted test untouched, rollback/no send, timeout unknown, new Key plus
  explicit exact-policy rebinding, current grant denial and restored synthetic grant.
- Web unit tests: 3 files / 26 tests passed. Typecheck with incremental output disabled;
  scoped ESLint, Ruff and mypy passed. Build passed; existing large-chunk advisory remains.
- Browser: 7 groups passed, no page errors; explicit confirmation, one POST, GET-only
  refresh/reload, unsupported/denied states and unknown/no retry. Screenshot inspected
  by the agent at 1100x850; this is not Human visual approval or a real logged-in session.
- Baseline validator passed. Protected41, dirty42, original9, locks5 and backups2 hashes
  matched the latest reconnect manifest (99 entries); older snapshots were not rewritten.
- An added HTTP test initially sent a body with GET and correctly received 422; corrected
  the test request to match the no-body contract. No production assertion was weakened.

## Prior execution limitations and stop (2026-10-10)

No real supplier calls, real Key entry, real grants, network changes, persistent secret
storage, manual data migration, S7/0068 integration, push or full-suite regression.
Existing local API was not restarted for this checkpoint; loading new API routes requires
an intentional restart and loses that process's temporary Keys. Synthetic component and
PG coverage do not establish actual login-to-provider connectivity. A crash after accept
can leave reserved accepted work; there is intentionally no startup recovery dispatch.
No source conflict was found. Source order and execution protocol remain unchanged.
Next ready is review of this checkpoint and the explicit operator inputs above. Other
work stays paused; stop after handoff. The final report supplies the checkpoint commit.

## Sole-window resumption and final review (2026-10-11)

The Human explicitly resumed only this stopped task, including ordinary bounded fixes,
synthetic validation, a local checkpoint and necessary API/Web loading. No subagents or
other development windows were started. Commands, branch and entry HEAD were verified.
All 21 staged files exactly matched the preceding saved diff. A new entry snapshot
protects 46 pre-existing unstaged/untracked files; the 99 historical checks across
protected41, dirty42, originals9, locks5 and backups2 matched. PROJECT_STATUS and
the 0060/0068/S7 drafts remain protected and excluded from the checkpoint.

Read-only local Registry inspection found two DeepSeek TEST/cloud/Chat records using
`deepseek-flash` and the fixed official endpoint, one disabled and one enabled. There
is no current saved-model mismatch to repair or reason to replace the Provider adapter.
The [official first-call documentation](https://api-docs.deepseek.com/) and
[Chat Completions reference](https://api-docs.deepseek.com/api/create-chat-completion/)
list this model and endpoint (checked 2026-10-11). This is public documentation
verification only, not commercial qualification, account authorization or a live call.

Final review repaired two narrow UI defects: retained results remain readable after
credential expiry/revocation/unavailability under current read/use/test authority;
failed re-quoting clears old conditions and confirmation. Neither repair enables a new
test. A staged middleware line-length issue was also fixed without changing its routing.
Unsupported protocol/model/endpoint configurations still expose no execution action.

Fresh evidence is isolated under `.local/model-click-probe-resume-20261011/`:

- Python: 171 scoped confirmation/API/protocol/destination/launcher tests passed; 41
  ingress/HTTP tests passed and 12 shared-DSN cases skipped. Six serializer warnings
  came from intentionally malformed legacy protocol test inputs.
- Web: 3 focused files / 102 tests passed. TypeScript and scoped ESLint passed.
  Production build passed with the existing large-chunk advisory.
- Browser: 8 synthetic flow groups passed, including expired-Key GET-only result
  retrieval; no page errors. The confirmation screenshot was inspected at 1100x850.
  This is component/transport-double evidence, not a logged-in end-to-end or Human
  visual approval.
- Ruff lint passed across all 12 changed Python files; strict mypy passed for the seven
  API implementation files and launcher. Format check passes for 11 files; existing
  unrelated formatting in authorization/http.py is retained instead of broad reformatting.
- The prior 175/12 Python, 26 Web, 7 browser and 3 exact-target PostgreSQL results were
  verified from disk. The unchanged PG implementation was not retested against another
  database; no test database, AMD service, migration or other container was started.

Full staged review and preservation checks precede the local checkpoint. Runtime
loading is recorded separately in the fresh ignored evidence, including exact commit,
source hashes, process identity and TLS-verified health. Only the owned API requires a
restart; the existing Vite Web process reads current source. Restart clears memory-only
Keys and never restores them. The default process remains without a Provider runtime or
connection policy, so the new routes load but real execution stays unconfigured.

No actual operator connection policy, price, budget, IP pin, grant, persistent credential,
real API Key or supplier result was created. Before a real click, the operator inputs
above still need explicit actual values and approval; the Human must enter the Key in
Web and bind the resulting exact Registry revision through existing authorized policy
controls. Unknown responses are not permission to retry. Stop after this checkpoint and
runtime handoff; all other work remains paused.
