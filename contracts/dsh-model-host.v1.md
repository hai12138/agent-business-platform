# DSH model host v1 — explicit local candidate

CR-S6-ANALYST-CORE-002 adds profile-selected Analyst maximum reasoning, pull-stream IPC
and periodic revocation monitoring. See `business-analyst-core.v2.md`. These supersede
the disabled-thinking/full-body/per-read checks below only for that explicit profile;
legacy/probe and historical hashes stay compatible. This is offline work, not rollout.

The later Human-approved CR-S6-DSH-BUSINESS-CORE-001 separately opens the bounded
local core-loop continuation; it supersedes the closed-Business/window-only rollout
restriction below for that task. See `model-configuration.v2.md` and its task record.
The DSH transport, single-send/secret boundary and immutable accounting stay unchanged.

Authority: Human request to finish the DSH-backed page connection path; bounded task
`docs/tasks/S6-dsh-page-connection-20261013.md`. Activation and paid calls are separate.

The page keeps its current offer, explicit confirm, credential test and qualification
HTTP DTOs. The configured-model runtime selects `DshExecutionTransport` only from an
explicit owner-private artifact manifest and current model policy. Missing selection
keeps the old transport. No HTTP field/environment discovery changes transport. The
old snapshot worker is unchanged. No migration, quota or permission grant is added.

## Shared execution

ProviderExecutionService remains the only durable admission/claim/completion owner.
The claim supplies identity and purpose. Probe input is a short fixed text request;
Analyst input includes the existing AnalystResponse JSON schema and is validated by
that same Python type before Proposal generation. Draft changes still require the
original Human confirmation and revision checks. No tools, retries or model fallback.
Under CR-S6-ANALYST-AUTONOMY-001 the host-side validator also returns completed text
that fails that type as the structural `content_rejected` outcome defined in
`business-analyst-core.v2.md`; the platform fails the Turn instead of leaving an
unknown result. The host bundle, IPC, secret boundary and accounting are unchanged.

The frozen DSH public prepared.stream API constructs the request and consumes the
response. Its internal wire is necessarily stream:true with include_usage:true;
this candidate's approved DSH reuse supersedes the prior synthetic-only wire limit.
Saved model configuration and the page's non-streaming result API remain unchanged.
There is no new streaming browser protocol or upstream source modification.

## Host boundary

`platform-dsh-model/1` retains the claim/purpose/snapshot/output/usage association from
the offline contract. Only the trusted host entry accepts that identifier and marks
real_provider; offline/0 remains synthetic-only and cannot promote its fixture.

DSH runs in an OS network-denied child with an empty inherited environment. A credential
callback returns only a Boolean; the child uses its own non-secret placeholder. Its
single HTTP callback sends only URL, POST method and bounded request body. Python
rechecks exact model, max tokens, endpoint, no tools, disabled thinking, purpose-specific
JSON mode, current authority and price; then reuses the platform DNS address allowlist,
pinned numeric peer, origin SNI, normal certificate verification and NetworkDeadline.
Only after TLS and a further current-state check does Python resolve/inject the Key.
No Key enters Node, argv, environment, a manifest or diagnostics. No native fetch fallback.

Host response is exactly status/content_type/body_base64. Successful SSE is bounded to
262144 bytes and still parsed by DSH. HTTP 400–599 is retained immediately without
waiting for or exporting upstream error text; the host supplies a fixed non-sensitive
error body. This proves HTTP refusal, not whether it was charged. A 429 cannot be
guessed to mean account exhaustion rather than rate limiting. Redirects are rejected.
One callback may send at most once; neither IPC failure nor unknown can requeue it.

The host ends bounded SSE collection on the pinned parser's complete `[DONE]` data
event rather than requiring HTTP EOF afterward. It keeps received bytes unchanged for
DSH parsing; a marker does not prove finish reason, valid Analyst content or usage.
Current state is checked at read-loop entry and after each read, including terminal
or EOF reads; adjacent duplicate checks are merged without a timed authority cache.
Dispatch and result-application checks and the original absolute deadline are retained.
Finite private observations may distinguish first body bytes, a complete SSE terminal
event and HTTP EOF, without retaining body data. Cleanup failure still rejects a
result; when it coexists with an already established timeout, the timeout diagnosis
is preserved and the outcome remains unknown. Historical receipts are not rewritten.

Terminal stdout is flushed before child exit. Artifact hash and OS network denial are
checked before importing DSH. Python checks all receipt associations and output hash,
current state, usage equality, current price and admitted fee ceiling. Missing usage
never becomes zero. Diagnostic invalid_key/timeout/provider_rejected uses existing
public enum values; other unproven outcomes remain unknown with reservation retained.

Current-state/credential callbacks use a copied identity context, one bounded daemon
slot, and the same absolute caller deadline. Expiry discards late callback values;
no second slot or dispatch opens. Opt-in database transactions use finite connection,
statement and lock waits before the security latch; other platform transactions retain
their default behavior. The caller deadline is enforced independently of driver/DNS
minimum timeout granularity. Real PostgreSQL contention/recovery is not claimed by
the fake-driver tests.

## Artifact and rollout

The manifest is a closed owner-private JSON object with absolute node, runner, bundle,
python, index_root paths and bundle_sha256. Run only the verified local artifact;
hash the relative helper/profile/runner files in the release manifest as well. Runtime
does not build or import an upstream checkout. Node/DSH source pins remain unchanged.

This Mac candidate does not qualify Linux ARM/AMD or private customer delivery. The
old closed Business window wrapper stays in place. Existing unknown reservations are
not released; old expired permission windows are not renewed. Before a real click,
separately approve loading the exact candidate, verify the loaded hashes and healthy
read APIs, confirm a valid user-authorized window and read remaining balance/count.
Rollback selects the previous release and component, preserving all historical data.
