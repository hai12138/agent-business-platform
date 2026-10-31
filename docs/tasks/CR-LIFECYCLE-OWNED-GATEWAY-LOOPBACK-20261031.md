# CR-LIFECYCLE-OWNED-GATEWAY-LOOPBACK-001 — bounded DSH qualification matrix

STATUS: REJECTED / AFFECTED SUITES PAUSED — the Human explicitly retained localhost on
2026-10-31 and rejected the internal IPv4 exception. No product or contract change.
BRANCH: `codex/workorder-publish-20261031`.

## CONFLICT REPORT

The renewed task authorizes all independent integration suites and their newly owned disposable
resources, while requiring actual environment addresses to use localhost. The lifecycle HTTP
fixture was therefore changed to expose its API/browser origin and its newly created Gateway
endpoint through localhost. PostgreSQL now uses the existing exact-ownership helper, whose DSN
has host=localhost with an explicitly pinned IPv4 transport address.

The current frozen [DSH contract](../../contracts/dsh-gateway.v1.md) says:
“Only `http://127.0.0.1:PORT` is supported.”
The actual guard in [DshRuntimeAdapter](../../apps/api/agent_platform_api/dsh/adapter.py)
requires `parsed.hostname == "127.0.0.1"`, a 256-bit context key, no user information, path,
query or fragment, and retains no-proxy/no-redirect transport. The approved
[A2 forwarding decision](CR-S5-RMD-001-public-surfaces-target-and-model.md) also keeps the internal
Platform callback at exact IPv4 loopback. Lower-level fixture changes cannot silently broaden
that contract or make a constructor failure look like a passed execution.

Observed on 2026-10-31: the newly owned lifecycle fixture served its API at
`http://localhost:52098`. HTTP smoke progressed through earlier Business/query/action checks to
Agent TEST dispatch. Its worker then recorded `ValueError: Gate supports explicitly configured
loopback with a 256-bit key only` for synthetic test claim
`fe2b6988-b7c6-47ff-8a7e-12196bb9dc27`. The constructor rejected the localhost Gateway endpoint;
the Agent TEST path has no successful evidence. The original claim is not retried, replayed or
reclassified. The failed run's private logs remain outside Git.

This conflict affects the independent fixture's internal DSH transport only. The manual TEST
Business/Agent and its prior successful journeys were not used or changed by this suite. The
separate owned PostgreSQL/public ASGI lost-response recovery suite passed 24 cases; that result
does not substitute for this blocked HTTP path.

## Rejected exact exception (historical proposal)

Approve IPv4 loopback only for the frozen internal Platform-to-DSH Gateway endpoint and its
existing internal Gateway-to-Platform bridge in **fresh owned runs of the exact matrix below**. This expanded request supersedes the
earlier lifecycle-only request; it is not approval of arbitrary local endpoints.
Keep the pinned DSH contract, adapter validation, HMAC/key checks, public protocol, immutable
artifact hashes, unknown-result handling and single-effect rules unchanged.

The exception is bounded as follows:

- It applies only to newly created, uniquely named and labelled disposable suite resources,
  with verified exact container IDs, pinned image/artifact and dynamically allocated loopback
  ports. No arbitrary localhost or IPv4 endpoint becomes admissible.
- The externally used API/browser origin remains localhost. The fixture HTTP smoke still
  requires the private owned-PostgreSQL metadata, a fresh fixture UUID, current ownership,
  exact marker match, no redirects/proxies, and dual-stack ambiguity rejection before writes.
- Manual Web/API/Keycloak/Flowable remain at their existing localhost addresses. No manual,
  old S, retained clone, shared database or PROD endpoint is used. No permission, grant,
  schema, migration, dependency admission or real provider change is included.
- End the failed owned run normally after evidence capture and verify only its exact resources
  are removed. Start a fresh owned run with new UUIDs and requests. Do not resend the failed
  Agent TEST claim or reuse its execution identity.

This is an exception to the task's address requirement for that already-frozen internal test
transport. It does not introduce a new localhost transport design or relax the product guard.

## Validation and stopping conditions

After approval, retain all ownership/default-refusal regression assertions; run the independent
real HTTP lifecycle path against a new fixture, including lost-response recovery, concurrent
idempotency and zero duplicate effects. The parent performs any browser checks through CUA;
no other browser automation is run. Verify owned-resource cleanup after the run.

Before approval, do not apply the internal endpoint exception or rerun any blocked matrix path.
Continue unrelated authorized tests. Any ownership ambiguity, unexpected endpoint, failed
hash, unknown execution or need for a broader product/permission change stops that path.

## Exact expanded matrix — paused by Human direction

The root requested this finite expansion on 2026-10-31. The current inventory has **nine**
forwarding `*_integration.py` files, not the earlier oral count of ten. The scope is the lifecycle
fixture plus the following fifteen DSH test files, on fresh owned resources only:

- `tools/test_lifecycle_fixture.py` with `tools/test_lifecycle_http_smoke.py` and the parent-run
  CUA lifecycle path; no automatic browser runner is authorized.
- `services/dsh-gateway/forwarding/test_platform_integration.py`
- `services/dsh-gateway/forwarding/test_action_platform_integration.py`
- `services/dsh-gateway/forwarding/test_task_action_platform_integration.py`
- `services/dsh-gateway/forwarding/test_agent_runtime_evidence_integration.py`
- `services/dsh-gateway/forwarding/test_agent_runtime_action_admission_integration.py`
- `services/dsh-gateway/forwarding/test_agent_runtime_action_test_integration.py`
- `services/dsh-gateway/forwarding/test_conversation_runtime_composition_integration.py`
- `services/dsh-gateway/forwarding/test_conversation_runtime_http_integration.py`
- `services/dsh-gateway/forwarding/test_conversation_runtime_worker_integration.py`
- `services/dsh-gateway/forwarding/test_agent_runtime_flowable_e2e.py`
- `services/dsh-gateway/forwarding/test_agent_runtime_ordinary_flowable_e2e.py`
- `services/dsh-gateway/forwarding/test_forwarding_adapter.py`
- `services/dsh-gateway/forwarding/test_ordinary_runtime_browser.py` (parent CUA for browser actions)
- `services/dsh-gateway/test_adapter.py`
- `services/dsh-gateway/test_s4_compatibility.py`

The shared forwarding helper is `forwarding/test_platform_integration.py`; standalone suites
use their existing owned Gateway fixture. The exception covers only the internally frozen
Gateway adapter endpoint and Gateway-to-Platform callback of those exact freshly created
resources. It preserves their independently proved parent/child/container/socket ownership,
exact immutable artifact and dynamic port; it does not admit a supplied endpoint or retained
execution. Existing failed executions remain failed/unknown with no replay.

Public API/browser/health observation uses localhost where its public contract permits it.
Owned PostgreSQL continues host=localhost with an explicit owned IPv4 transport; Flowable REST
continues localhost and needs no exception. No product adapter, contract, permissions, schema,
port scheme, authentic manual address or upstream artifact is changed. Any broader test file,
new transport behavior, real provider or network destination is outside this exact exception.

## Human decision and required follow-through

On 2026-10-31 the Human explicitly required localhost to remain in force and paused the affected
DSH suites. The proposed IPv4 exception is rejected, including the finite expansion above.
Do not request the same bypass again, revert to IPv4 transport, relax the adapter contract or
rerun the affected path. The parent will report these suites as paused/unrun, preserving earlier
failed/unknown evidence. Only normally terminate the failed lifecycle process/resources owned
by this task after evidence capture; no other environment, resource or execution is touched.
A future localhost design would require its own explicit product/contract authorization and is
not started by this record. Unaffected validation remains authorized.
