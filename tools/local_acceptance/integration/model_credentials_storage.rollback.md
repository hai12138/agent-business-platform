# Model credential storage integration and rollback review

This accompanies `model_credentials_storage.sql`, a **review draft, not an applied or
registered migration**. It introduces no migration number, startup action, privilege,
provider call or Outbox subscription. The integration owner allocates the number after
reconciling the Channel migration sequence. Existing migrations remain immutable.

The adapter is `agent_platform_api.model_credentials.repository.PostgresCredentialRepository`.
Its metadata writes borrow `platform_connection` and the installation security latch.
`PostgresModelGovernanceRepository.save` appends the ordinary registry revision and its
existing event in the same transaction as the new credential binding, command receipt
and identity-only credential Outbox. The application must wrap a mutation and its
`save_command` in one outer transaction; deferred database guards reject partial commits.
Authorization remains the application's current Human/TEST/owner/grant responsibility.
Test lifecycle writes require the worker's explicit event context for the stored Human
owner and current trace; the adapter does not invent an actor or random fallback trace.

Storage includes immutable registry ownership, immutable opaque session/generation
metadata, binding revision history, actor-bound receipts and connection-test lifecycle
history. Generation source fields match the exact registry revision; references cannot
adopt another registry's material. Secret values, secret suffixes, request bodies and
secret-derived hashes are absent. Persisted reasons are only the fixed server strings
`TEST credential provisioned` and `TEST credential revoked`, never user reason input.
Both the adapter and SQL reject any other audit reason. Test codes are limited to the
three server-owned denied/failed/unknown codes and their exact lifecycle status.

An ordinary metadata revision may replace or remove the credential reference. The same
immutable owner with current grants can explicitly reprovision a fresh generation at the
exact current revision, or revoke the old generation. Revocation preserves the complete
current registry configuration and disabled state; it never restores the old reference.
The SQL source guard compares a revocation's configuration with the immediately preceding
registry revision, including null references. Provisioning binds only the new generation's
reference and remains denied on a disabled registry. Old material remains non-resolvable
through the changed registry; recovery never relaxes use or connection-test admission.

The only permitted test progression is accepted → unknown (durable attempt fence) →
passed/failed/unknown/blocked, or accepted → blocked before dispatch. A completed result
cannot transition again. An in-flight or unknown request is never reset or reissued.
After the unknown fence, a blocked result retains `attempt_count=1`: the slot has been
consumed even if a subsequent authorization check prevents the transport from sending.
Old status snapshots and events remain immutable. Only synthetic transport is represented
by this draft; it contains no monetary admission, reservation ledger or paid-call approval.

HTTP already has an outer transaction. Exiting a borrowed repository transaction does
not prove commit. `committed_binding` uses an independent read-only, timeout-bounded
connection without the security latch. No matching committed row, a timeout or a read
failure cannot activate staged material. The service must additionally recheck current
binding and authority under its normal security transaction before use. A restart has no
memory material even when metadata and receipts remain; it must report unavailable.
An old receipt never reprovisions or dispatches. These tables do not claim secret storage
durability or safe managed-memory zeroization.

Operational rollback disables new credential/test admission and stops only owned test
workers. Retain the schema, metadata, references, receipts and events. Expire/revoke the
volatile session; never revert to a build that bypasses permissions. Do not drop a live
schema, edit historical rows, clear unknown attempts, reset volumes or widen grants.

A future numbered down migration is for a newly owned disposable fixture only. Before
writing it, verify exact database/volume ownership and absence of downstream dependencies,
then test backup and restore of populated metadata. It must drop owned deferred cyclic
FKs explicitly and then drop only these known tables/functions/schema with RESTRICT,
inside one transaction; no CASCADE and no cleanup of model-governance or identity rows.
Unknown dependent objects must abort the entire down. No executable down or automatic
cleanup is provided here because the fixture and formal migration are not yet allocated.

Required validation before integration/admission:

- Real isolated PostgreSQL up, populated backup/restore and restrictive disposable down.
- Credential CAS plus registry revision/event/receipt all commit or all roll back;
  stale revision, duplicate generation, actor/key conflict and forced late failure.
- Foreign registry/generation/owner, immutable source/history and closed Outbox payload.
- Middleware outer-transaction commit, rollback and uncertain-commit reads; a second
  connection must not observe uncommitted material or block on the security latch.
- Competing test claims, one attempt fence, retained unknown, no terminal transitions,
  lost response/restart recovery, revocation and original owner restrictions.
- Same-session staged activation and restart/expiry failure, independently from PG rows.

At authoring time PostgreSQL, migrations, services and network calls have not been run.
Static source/lint/type checks are supporting evidence only; memory fixtures do not
establish PostgreSQL atomicity, SQL trigger behavior, isolation or real integration.

Authoring checks: **101 pure lifecycle/reason/repository/SQL-source checks passed**, including the
full accepted/in-flight/terminal transition matrix. Database, DNS and socket connection
entry points are patched to fail in that suite. Repository construction, rejected audit
input and finite state checks perform no I/O. Ruff and strict mypy passed for the adapter
and its tests; structural assignment to `CredentialRepository` also passed. A separate
read-only review found no remaining defect in the transaction/source/replay design.
Reference-drift regression checks run the real credential and model-governance repository
methods against a bounded command-port fake, covering owner/CAS/source denials, preservation
of replaced or null references on revoke, disabled-state preservation and fresh reprovision.
The fake observes SQL arguments and row effects; it does not execute PostgreSQL. None of
these checks executes SQL or substitutes for the isolated PostgreSQL tests listed above.

The final review adds explicit `IS NOT DISTINCT FROM` comparisons for nullable code,
evidence and command-reason literals, while retaining the outer `IS TRUE` state guards.
Both current test state and immutable test revisions independently constrain legal
status/code/evidence combinations. Static assertions prohibit reverting these nullable
literal comparisons to `=`; the attempt matrix rejects any post-fence slot refund.

Reproduce from the repository root using the approved application environment:

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=apps/api python -m pytest -o addopts= -q -p no:cacheprovider apps/api/tests/test_model_credentials_repository.py
ruff check --no-cache apps/api/agent_platform_api/model_credentials/repository.py apps/api/tests/test_model_credentials_repository.py
MYPYPATH=apps/api mypy --no-incremental --cache-dir=/dev/null --strict apps/api/agent_platform_api/model_credentials/repository.py apps/api/tests/test_model_credentials_repository.py
```
