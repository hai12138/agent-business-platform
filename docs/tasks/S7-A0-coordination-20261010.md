# S7 A0 — implementation coordination

Status: implementation authorized; real release and dependency qualification remain gated.
The Human's full-product continuation and V1 reuse-first design delegation authorize
normal product code, contracts and isolated fictional-data tests. The coordinator assigns
the Business/Agent window the work below immediately, in parallel with Runtime and profile
work. This supersedes the design packet's wait-for-technical-CR wording, without authorizing
PROD operation, real grants, credentials, model fees, external sends or candidate promotion.
Sources: AGENTS, P0 Product/Domain/Access/Architecture/DoD, existing P-series mapping,
`S7-release-channel-design-20261010.md`, immutable Agent/TEST/Conversation/dispatch contracts.

## Decisions and retained boundaries

1. Environment qualification is an explicit trusted port. Existing TEST Business,
   Workflow and enterprise facts/grants cannot be relabelled PROD. The production default
   is unavailable; missing or wrong-environment qualification blocks activation. Synthetic
   qualification implementations prove isolated code behavior only. Main owns the runtime
   environment bridge and actual Gateway topology.
2. Capture a precise Agent Version plus accepted TEST configuration and availability
   revisions/evidence. The server canonicalizes immutable content and all exact dependency
   references/hashes. Missing source facts are blockers. Target environment, Channel and
   tightening policy overlays have separate identities/digests. No latest lookup, artifact
   rebuild or reference substitution is allowed under an existing content hash.
3. A cross-tester attestation exposes only independently authorized source IDs, hashes,
   revisions, coverage, producer and blocking codes. It never returns private Conversation,
   turn or input. `selected_query` qualifies only that Query; missing Action, model, engine,
   Knowledge or Channel evidence stays blocked. Structural validity is not qualification.
4. A binding head has stable identity and uniqueness `(agent_id, environment, channel_kind)`;
   first kinds are Web/H5. Configuration revisions do not reset routing CAS. Rollback changes
   new-Conversation routing only. Existing Conversation/offer/confirmed/enqueued facts retain
   their identities and original current-authority checks, without rebind or compensation.
   Until the runtime consumes this head, the UI must distinguish governance from admission.
5. Deployment states are active, paused and terminal disabled. Resume requires current full
   qualification; pause/disable require current specific authority and CAS, not healthy
   dependencies. Actor/operation/key/full-request-digest receipts are immutable. Identical
   authorized replay returns the historical receipt even after source/head advancement;
   it never repeats a route change. Current head is read separately.
6. Deployment policy can only tighten Platform/Agent exact policies. Unproved tightening or
   environment compatibility blocks. Conversation Channel Binding is separate from the
   existing local-notification-intent Channel. No notification IDs, external-channel trust
   or Service-to-Human identity substitution is introduced by this assignment.

## Assigned implementation and seams

The independent Business/Agent window retains its clean `af21dda` branch and owns new
`release_governance/{domain,service,source,repository,api}.py`, dedicated PostgreSQL
repository/migration runner/tests, `data/agent-release.ts` and `RealAgentRelease*` pages,
tests and private styles. It may reuse the existing P01–P17 layout. Old preview release
helpers remain separate; App/shared service/main/authorization are main-owned patches.

Migration **0066_release_governance** is reserved to this window; **0065** remains reserved
for security profile/metadata. No other window takes either number. Reuse existing PG
transactions/security latch/atomic receipt+Outbox, immutable history and guarded disposable
down/restore tests. Do not use raw-source-offset directory pagination.

The finite new authority catalog is a coordinated proposal for shared review: Platform
`agent_release` read/capture/preflight/promote/rollback/pause/resume/disable and
`conversation_channel_binding` read/create/update. Human-only commands, existing Data Scope,
server-derived owner and target-environment facts remain mandatory. No ADMIN_ACTIONS,
bootstrap or automatic grant changes. The owner produces exact catalog/facts/route/contract
patches; main reviews and serially composes them. A test shim is not production assembly.

First checkpoint: source capture, immutable domain/persistence/receipt and explicit blocked
preflight, plus real existing TEST overview clearly distinct from S7 Deployment. Continue
with promotion/rollback/lifecycle and pages using trusted qualification ports; do not stop
at this design record. Exact DTO/schema choices, compatibility and negative tests belong
in the owning task before edits. Genuine unresolved business semantics go to the coordinator
as concrete options while independent implementation continues. Full real release acceptance
still requires the environment bridge, dependencies and existing V1 gates.

## 2026-10-10 lifecycle and stable-binding continuation

The Human continuation authorizes the next bounded governance slice on the independent
Business/Agent branch after its fixed S7A checkpoints. Reserve migration **0067** exclusively
for that window's Deployment and stable-binding persistence; do not rewrite fixed 0066.
Main retains shared composition, authorization/catalog/facts, contracts and migration
registration. The window owns new deployment domain/service/API, persistence repository,
runner, UI and tests, and supplies exact shared patches. No other owner takes 0067.

The A0 catalog matrix above is confirmed for code implementation only, with no change to
ADMIN_ACTIONS, bootstrap or real grants. Exact authority and ownership rules are:

- Promote requires current candidate-specific agent_release.promote and full current
  qualification. It creates an active but UNROUTED governance Deployment; it never binds
  implicitly. Its immutable creator owner is the server-observed promoter. The default
  unavailable qualification port cannot create an active Deployment.
- Pause/resume/disable use the Deployment's immutable owner and their independent actions.
  Resume requires current full qualification. Pause/disable do not require healthy
  dependencies. State changes use expected revision and the existing security latch.
- Binding create/update use their independent actions and a stable immutable creator
  owner. New binding/rebinding additionally requires current target agent_release.read
  with its own scope plus complete current target qualification.
- Rollback requires target agent_release.rollback plus head binding.update, and its target
  must occur in that head's retained history. It is a CAS change for new-Conversation
  routing only; it cannot rewrite existing Conversation/offer/confirmed/enqueued facts.
- Actor/operation/key/full-request-digest receipt recovery rechecks the original operation's
  current authorization combination. Promote replay checks the original candidate's
  promote authority, not the new Deployment owner. Identical authorized replay returns
  the immutable historical receipt without rerunning qualification, CAS or effects;
  current state is fetched separately. Changed-body or changed-actor reuse is rejected.

Persist atomic history/receipt/Outbox, test revocation and command races, source/owner
forgery, stale CAS, lost responses and rollback history restrictions. Runtime routing,
real PROD, real grants, external channels and sends remain excluded. A governance record
must stay visibly distinct from a runtime admission even when isolated qualification
doubles exercise successful state changes.

The preceding S7A delivery is not yet enabled in main: independent review identified
missing no-store response coverage and a 0066 down/capture lock-order conflict. Its owner
must fix and independently verify those before main serially composes the fixed slice.
This continuation does not waive either finding or claim that the three original S7A
commits and their shared patches have already passed production composition.
