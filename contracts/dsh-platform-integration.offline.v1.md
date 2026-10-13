# DSH platform integration — offline v1

Authority: the Human's 2026-10-13 instruction to implement the minimum DSH integration
against existing platform services and verify offline. Scope/rollback:
`docs/tasks/S6-dsh-platform-offline-integration-20261013.md`.

## One platform execution, one DSH call

The existing ProviderExecutionService alone checks current authorization, exact model
revision/credential generation, egress, admission and workload. Its repository reserves
the original ProviderClaim before any credential resolution or transport dispatch.
The claim's stable source_id is both DSH execution_id and source_id. Claim.source
explicitly selects connection_probe or analyst_generation; prompt/context content is
not authority. Existing connection context and its hash remain CONNECTION_PROBE.

A private ClaimExecutionTransport receives that committed claim, admission, context
and the service's resolve()/cancelled() callbacks. DSH requests credential/current-state
checks over bounded stdio; the Python host executes those existing callbacks. No key
is passed by argv, environment or logs. No listener, new queue, admission table or
second durable ledger is created. The DSH one-shot guard is process-local only.

The offline adapter accepts only an explicit fabricated credential allowlist, trusted
tool paths and a hash-pinned built DSH bundle, plus closed synthetic fixture data.
The OS deny-network boundary is checked before importing DSH. No real/provider
composition selector is added. Evidence_kind is always synthetic_transport.

## Result mapping

The DSH receipt remains the versioned offline receipt. Complete text with stop and
probe_ok maps to ProviderUsageResult(content_kind=connection_probe); the Provider
service accepts nonempty bounded text only for a connection_test claim. Business
uses content_kind=analyst and the existing AnalystResponse validation. A probe cannot
be consumed as a business response. Legacy transports keep their previous Analyst
content kind by default.

This approval permits a synthetic passed completion **only** when transport, purpose,
content and usage are all proven by this offline composition. It supersedes the prior
isolated-only prohibition on mapping probe_ok for this explicit test scope. It does
not qualify any actual model, change a real qualification row or imply provider proof.

DSH input_uncached_tokens + cache_read_tokens is the ledger's total input_tokens.
Output includes reasoning; never add reasoning twice. Required counts must be finite,
nonnegative integers with total equality and existing context/output limits. Missing
counts are not zeros. Existing unexpired operator rates and integer ceiling cost
calculation apply to total input plus output, within the admitted ceiling. No new
rates, quota, discounts or supplier invoice claims are introduced.

Missing/invalid usage, incomplete/error or invalid content cannot be mapped to passed.
Existing unknown/blocked completions still have null usage/cost/output hash and retain
their reservation. Safe, separate in-memory DSH observations preserve dispatch and
finite diagnostics for offline evidence; no old SQL or completion schema is changed.
An error never retries. Duplicate platform claims never reach the transport. Results
are rechecked by the existing service and Analyst consumer before application.

## Deliberate compatibility limits

DSH's native stream:true is an internal synthetic-only exception; saved model
configuration and current production stream:false remain unchanged. The old gateway
ToolRuntime route/profile is untouched. Production's real_provider exact-type gate
is untouched. The DSH canonical hash is not substituted for the platform context or
output hash. No unknown financial reservation is released by a transport observation.

An Analyst output first becomes a pending Proposal. Existing user confirmation,
revision/concurrency checks, history and Draft persistence boundaries remain in force.
In-memory reconstruction tests do not prove PostgreSQL atomicity or real service
restart. Linux ARM/AMD and live supplier qualification require separate evidence.
