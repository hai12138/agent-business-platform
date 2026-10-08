# Model credential integration handoff

This directory is review material for the shared integration owner. Nothing here is
registered, migrated, bootstrapped or started automatically. Authority is the approved
development CR-S6-LOCAL-MODEL-001; Channel CR003 supplies no model credential authority.
The isolated package/client is synthetic-only. Do not present this checkpoint as a
ready real login, provider connection or Analyst conversation.

## Shared changes to integrate serially

1. Register `model_credential/{read,provision,use,revoke}` and
   `model_registry/test_connection` as independent Human Platform actions, TEST-only.
   Preserve ADMIN_ACTIONS/bootstrap/current policy records. No migration grants access.
   Service subjects are hard denied; existing ALL scope never overrides credential
   owner checks. Add owning baseline/access-contract deltas according to the approved CR.
2. Reconcile `model_credentials_storage.sql` after the Channel migration checkpoint,
   allocate the next actual migration number and review every source/immutability guard.
   It is an unapplied, unnumbered candidate, not a proven PostgreSQL migration. Validate
   on a newly owned disposable DB before registration; follow the restrictive rollback
   note. Do not edit old migration checksums or reuse the operator's current databases.
3. Extend `authorization/http.py::_route` with exactly the five contract routes, following
   existing service-owned model route admission (`_Route(None)` authenticates and keeps
   the outer security transaction; the credential service enforces all actions). Do not
   add a broad prefix exemption or bypass AccessMiddleware. Test other methods/suffixes,
   mounted root paths, invalid UUIDs, query/body rejections and missing authentication.
4. Credential requests must be bounded to 16,384 bytes by outer middleware/ingress before
   buffering, with no-body/raw-query logging, compression or broad traceback output.
   The inner CredentialRoute alone cannot enforce limits on earlier buffers. Add
   no-store/no-cache and bounded error handling to outer auth, body-limit, rollback and
   rewritten-503 paths: current middleware rewrites some responses and drops headers.
   Treat HTTPS scheme as trusted only with reviewed ingress/server proxy settings.
5. `/v1/access/decisions` must resolve authoritative model/credential facts, not caller owner
   claims. The current generic PostgresPrincipalDirectory lacks model credential facts.
   Supply current registry TEST/environment/disabled state, parent ID, current principal
   and fresh policy. Keep Registry facts ownerless as existing model governance does;
   use the stable persisted Human owner only for the credential child and hard-deny
   Service/foreign owner there. A shared target ID never transfers child ownership to
   the parent. Do not
   fabricate a persisted owner when the credential child is absent. Initial TEST grants
   can explicitly target the selected registry; SELF-only first provisioning needs a
   separately reviewed trusted provisioning context consistent with the service's
   proposed Human owner. Match read/provision/use/revoke/test semantics. The current
   model_registry action catalog exists but its directory query is missing, so a
   target-ID decision can raise KeyError. Merely adding catalog actions is insufficient.
   Otherwise Web's `useAccessGrant` controls remain denied even if the
   API package is mounted. These advisory UI decisions never replace service checks.
6. Explicitly opt in during application assembly: construct once with
   `build_model_credentials(dsn, access, worker_processes=1, reload_enabled=False)`, assign
   `app.state.model_credentials`, then include `model_credentials.api.router`. Verify
   the actual launcher enforces one worker/no reload; passing constants alone is not
   enforcement. The factory performs no I/O and injects no transport. Verify missing
   configuration remains closed, and no runtime Service identity inherits these rights.
7. If exposing a development synthetic fixture, inject its transport deliberately into
   an isolated test harness and run `run_once` outside the request transaction, sharing
   the same in-process store. No public dispatch endpoint, polling GET dispatch, worker
   IPC or provider transport is supplied. Tests must show accepted jobs cannot send
   before commit, unknown fences are never retried and replays cannot spend again.

The repository reuses `platform_connection` and the existing registry writer. HTTP's
outer authenticated transaction owns the security latch; an inner transaction return
is not a commit. `committed_binding` deliberately uses an independent read-only MVCC
connection, bounded connect/statement/lock timeouts and no competing security latch.
Never replace this proof with the re-entrant connection or activate memory in POST.
Worker writes require the original Human event context and current authorization before
and after the synthetic call. Audit/metadata reasons are fixed server descriptions;
user free text and raw keys do not enter persisted receipts or outbox.

Credential revocation is available even when the TEST registry is disabled or its
reference has been edited/cleared: preserve its current configuration and disabled flag,
never restore the old reference. New provisioning requires an enabled registry, current
rights/CAS and a fresh generation. The memory TTL limits resolution, not retention time;
cleanup is lazy and no timed deletion/zeroization guarantee is supplied.

## Required integration evidence

- Actual PostgreSQL up/source-guard/atomic rollback tests for all seven candidate tables;
  registry CAS, immutable owner/history, ordinary metadata revisions between bindings,
  exact replay, expired/restarted material, outbox and current policy revocation.
- Request through real AccessMiddleware, catalog and Postgres facts, including new Human
  rights versus existing registry rights, ALL/SELF scopes, Service, foreign owner,
  uninitialized/disabled identities, response redaction and no-store on every boundary.
- A deliberately rolled-back or failed outer commit never makes staged material
  available. A separately committed state GET may activate but cannot dispatch. Two
  worker calls claim once; timeout/exception/lost completion cannot auto-retry.
- Web authoritative-grant checks, HTTPS secure context, auth-session remount/input
  clearing, stale revision/generation, unconfigured service and synthetic-only labels.
  Existing Vitest/TypeScript/build results are not browser or visual acceptance.

## Shortest later operator/manual-test path

Use verified existing dependencies and a fresh owned profile. Obtain a user-controlled
trusted HTTPS domain/certificate route without installing system trust, weakening TLS
or passing a browser warning. Prepare distinct platform/Keycloak DBs, realm, exact
PKCE redirect/origins and introspection audience. The Human explicitly chooses the
initial identity; link its exact issuer/subject then run the existing one-time bootstrap
and finite TEST grants. Those operator actions are still pending and were not performed.

The Human enters their password and API key only in Web. Current implementation can
store a TEST key in server memory once integrated, but actual entry must wait until the
deployment/TLS/privacy checks are complete. Do not substitute a key in `.env`, CLI,
chat, evidence or migrations for this flow.

Real transport still needs exact supplier/model/destination, DNS/TLS/redirect/proxy
defenses, durable admission/attempt/money reservation and unknown-consumption handling;
the operator must name tariff/currency/ceiling and permitted synthetic outbound content.
Then integrate preserved Provider snapshots and bounded `real_provider` Analyst evidence
additively beside `test_adapter`. The existing Business Analyst conversation is the first
minimal question/answer; it requires create/read/propose only, no confirm/freeze/action.
Calendar, Channel, full AgentRuntimeServices and all V1 gates are not prerequisites for
that narrow result. No real Provider code was copied or changed in this checkpoint.

Preserved Provider snapshots were independently SHA-256 checked against the integration
owner's manifest. Their four exact hashes are recorded in the task record. Snapshot
availability is no longer a blocker. Public catalog/migration/main remain serial owner
work; missing real admission/transport and local deployment remain implementation work,
not evidence of completed real integration.
