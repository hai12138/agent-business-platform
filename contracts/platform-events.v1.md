# Platform event delivery v1 — S4

Authority: approved CR-S4-001 A4. This contract separates immutable platform facts from delivery.
Implementation and acceptance status are recorded in the S4 task record; this document is not a
claim that all dispatcher or consumer gates have passed.

## Identity and Organization capture

Only writes after the additive capture migration produce events. No historical event is inferred.
Public Identity/Organization DTOs and stable IDs are unchanged. A fact and its event commit or roll
back together, including writes through older public repositories.

The version-1 envelope contains event identity, aggregate type/ID, operation, occurrence time,
transaction correlation, trace and optional verified actor attribution. Payload projection is
restricted to IDs, relationships and lifecycle/primary-membership facts. Issuer, external subject,
external organization identifier, names, credentials and complete source rows are not copied.

Authenticated application commands propagate the verified actor and request trace. Trusted maintenance
calls without an actor context are explicitly unattributed; an actor is never guessed from changed
row ownership. Generated event correlation does not assert a Human authorization decision.

## Delivery and consumer boundary

Consumers are installed, allowlisted local implementations with an explicit name and version.
Subscription configuration identifies the exact consumer/version, permitted platform stream and
historical start policy. It is operator-controlled, not an arbitrary endpoint, SQL or executable
payload supplied by a caller.

New subscriptions default to future committed facts only. Existing visible events receive separate
skipped-delivery records; the source event is never modified. Explicit historical replay uses a new
versioned subscription/start policy. Previously invisible transactions that commit later must not
be lost by advancing a sequence watermark.

Delivery status, attempts, next-attempt time and consumer inbox receipts are separate from source
facts. Local consumer effects and inbox/delivery acknowledgement commit atomically. Duplicate attempts
cannot duplicate the local effect. The dispatcher provides bounded retries and a retained dead state,
with explicit recovery; neither a failure nor retry rewrites the original event.

Ordering is defined by each subscribed stream and its durable delivery sequence. Unresolved work must
not silently be skipped to advance later dependent events. This is not a promise of global ordering
across independent streams or exactly-once delivery to an external network destination.

Local consumers do not make external writes inside a platform transaction. Any external effect
requires a separate governed durable invocation with current authorization and idempotency.

## Operational rollback

### Installed local-consumer worker

After controlled migrations and explicit subscription setup, set server-side
`PLATFORM_EVENT_DELIVERY=enabled` and `PLATFORM_DATABASE_URL`. Run
`python -m agent_platform_api.events.worker --subscription <UUID>` for one pass; repeat the
subscription flag for at most 32 distinct existing subscriptions. `--limit` bounds dispatch attempts
to 1-100 per pass (default 100); `--poll` observes continuously with rotated subscription order.
Only the installed version-1 local event journal is composed. There are no HTTP destinations,
automatic subscription creation, historical replay flags, grants, migrations or network effects.
Missing/disabled/uninstalled subscriptions and invalid limits fail closed. Logs contain receipt
IDs/states only. Retry/dead ordering remains in the durable dispatcher; this worker does not recover
dead deliveries automatically. Scan still examines the existing stream; no large-volume scan claim.
Subscription registration/replay and explicit dead recovery remain controlled public Service
operations, not unauthenticated CLI actor-ID assertions or new administration permissions.

Pause admission and dispatch before an incompatible application rollback. Retain source facts,
unacknowledged deliveries, inbox receipts, attempts and unknown external outcomes. Fixture-only
restrictive down migrations are not the production rollback procedure. No Kafka, new middleware,
automatic historical replay or event-driven implicit permission grant is introduced.
