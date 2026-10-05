# Configured content generation v1

Status: server composition for local reference capture; execution admission always closed.
Owner: [S6 configured generation](../docs/tasks/S6-configured-generation.md).

## Local references and immutable capture

A deployment-supplied closed configuration contains an ID, positive revision, environment
and four exact ID/revision/SHA-256 references: engine qualification, processing profile,
Embedding configuration and egress policy. Its canonical digest binds every field.
These opaque references are unresolved metadata, not Model Registry read access, a
credential, endpoint, promoted artifact, grant or verification evidence. No arbitrary
settings dictionary, path, URL, secret, ready flag or environment loader is accepted.
The local catalog defaults empty, rejects duplicate ID/revision entries and resolves
only exact digest matches. It is an immutable bounded server-owned snapshot, never a
request-supplied registry. A configuration change needs a new revision and new capture.

0054 adds platform_content.configuration_snapshot and configured_generation. The snapshot
primary key freezes each configuration ID/revision to one digest across processes; a
changed digest rejects and requires a new revision. Generation references that exact row.
It binds a fresh generation UUID
to an existing sealed asset revision/source count, source digest, complete configuration
snapshot/digest, actor, trace, key, request digest, event and DB timestamp. The row also
is the receipt of the finite configured-capture command; the namespace is distinct from
legacy HTTP ingestion receipts. Unique (actor, asset, key) provides durable idempotency.
No payload, source bytes, endpoint, credential or raw provider message enters events.
Rows are immutable and blocked, attempt zero, never published or runtime eligible.

Old 0052 captures and 0053 processing history remain byte/identity/meaning unchanged.
A configured generation is not an admitted processing intent. The later
[0055 processing bridge](content-admission.v1.md) adds an exact configured target and
blocked registration in the existing journal, preserving legacy identities and the
existing kernel. Qualification tests remain explicitly synthetic; no live issuer or
external execution transport is admitted. No alternate processing state machine is added.

## Current authority and receipts

Capture requires current Human + asset read/ingest + every File read, enabled asset and
sources, exact current revision, nonempty sources and matching configuration environment.
All facts, replay lookup, snapshot, receipt and existing content Outbox share the platform
transaction/security latch. A request digest conflict rejects. Replay returns the same
accepted identity after current and historical source/ingest checks even if the deployment
configuration was subsequently removed; replay is evidence recovery, never fresh admission.
Receipt lookup is actor/asset/key-specific and rechecks ingest plus historical source read.
Historical generation reads require current asset and historical File authority. They do
not resolve new configuration metadata or grant access to model/egress registries.

## Actual application composition and fail-closed retrieval

Both create_app and create_production_app accept an optional typed tuple of local
configurations, default empty. With the existing platform DB and AccessApplication they
compose the configured-generation service. Startup performs no DDL, registry read,
network, credential resolution, engine construction or processing. No HTTP route, UI,
permission catalog/middleware change, queue, worker or generic readiness switch is added.
The service methods are internal authenticated-application boundaries, not a newly
available product flow. Existing public ingestion and capabilities remain unchanged.

Admission reads exact persisted sources/configuration and current grants under the latch.
It always reports allowed=false with unverified configuration, engine, Embedding, egress
and absent processing transport. Drift/removal, stale source revision or disabled asset
adds a finite blocker. Supplying all references never removes external gates. Retrieval
uses the existing KnowledgeRetrievalBoundary/KnowledgeEngine port with the real stored
catalog and authority adapters; the catalog rejects before any engine call. No injected
successful engine or fake admission is part of production composition. Completion,
publication and runtime eligibility are never inferred from metadata or offline tests.

## Migration and rollback

Explicit 0054 up/down runner applies only in the verified existing owned disposable PG
fixture. Existing runners/migrations remain unchanged; no production startup migration.
Down fails on unknown dependents and is never an operational rollback. Rollback removes
new application composition while retaining all captures and events. No old resources,
protected drafts, dependency locks, production or external systems are modified.
