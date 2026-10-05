# Content reference resolution and governed processing admission v1

Status: platform preflight and processing-journal connection; no real execution admission.
Owner: [S6 admission and processing bridge](../docs/tasks/S6-admission-processing.md).
This continues the approved V1 technical scope after 7b9363c. No public HTTP/UI, permission,
provider, dependency or model registry schema change is introduced.

## Three separate facts

1. Configuration is immutable requested reference metadata (0054). It grants nothing.
2. Qualification evidence binds exact configuration/source/generation, engine/profile/model/
   egress references, provider/model/endpoint digest, embedding dimension, issue/expiry and
   immutable qualification/credential/budget/egress receipt references. No ready boolean.
3. Runtime observations bind generation/attempt/fence and remain governed by the existing
   processing kernel. Qualification is not a processing completion or publication receipt.

Engine and processing descriptors are closed, bounded, deployment-owned local records with
exact ID/revision/canonical digest, immutable artifact identities and expected dimension.
They are metadata, not promotion. Embedding references resolve through the existing Model
Registry service with independent current model_registry/read plus existing Human/asset/File
checks. Match the authoritative model revision digest, Embedding type, environment, enabled
state and unchanged current revision. Never follow latest or modify a model/policy draft.
Egress references resolve the existing current platform policy, with independent current
read authority, exact revision/digest and TEST/platform/enabled boundary. Policy existence
is not a data movement decision; no source classification or destination grant is invented.
No endpoint is contacted or returned, and no credential value is read or resolved.
Only the authorized endpoint metadata digest is used for exact correlation. All reads use the platform transaction/security latch.

## Evidence authority and explicit test boundary

The production factory always supplies UnavailableQualificationSource. It has no public,
file, environment or caller-controlled replacement, no evidence upload/issuance endpoint,
no network/credential port and no generic enable flag. Exact references can resolve while
preflight still rejects qualification. There is no current trusted live issuer.

An explicit dependency-injection seam permits a synthetic qualification source in contract
and isolated PG tests. Evidence is marked contract_fixture, is accepted only for local
processing-governance tests, and every saved admission receipt states execution_allowed=false.
Neither configuration presence, a client UUID/digest, a claimed issuer nor a fixture result
can unlock engine transport. A future real issuer requires reviewed provenance/authenticity,
current revocation and exact engine/model/credential/budget/egress evidence, together with the
external gates. It must not reuse contract_fixture evidence as live qualification.

Validate exact reference and generation/source/configuration matches, current provider/model,
endpoint digest and required dimension. Use DB time; reject future-issued, expired or longer
than 24-hour evidence and duplicate/foreign identity conflicts. Queue/claim and accepted
observations recheck current references, permissions and evidence. No cached authority.
Cancel/expire remain possible under current source/ingest authority without granting retry.
No worker, engine call, retrieval success, publication or runtime eligibility is introduced.

## 0055 bridge, journal and receipt compatibility

0055 adds processing_target (one legacy intent OR one configured generation) and an immutable
processing_admission receipt referencing an exact existing journal revision. It backfills
legacy target IDs unchanged and adds a trigger for later legacy captures. The existing
processing_journal intent FK is redirected to the target table; a guard binds every inserted
state to exact target generation/asset/source revision. Old journal JSON, keys, events and
state transitions are unchanged. Existing 0050-0054 migration files are not edited.

Configured registration creates a fresh target and blocked journal state under current
Human/asset ingest/File authority. Repeated registration resolves the same target. Queue,
claim, expire, cancel, observe and reconcile reuse PostgresProcessingRepository and the
existing transition kernel; no duplicate state machine or second processing journal.
Qualification receipt and transition commit atomically. Identical command repeats return
one accepted revision; changed evidence/input conflicts. Correlated late observations are
retained as stale without changing a newer attempt; foreign generation/unknown fence rejects.
Read-only reconcile releases the transaction for the existing observer port and rechecks
current permissions, reference/evidence and CAS after return. Default observer is unavailable.

Only the verified existing disposable test DB applies 0055. No startup DDL, old/business DB
deployment, credentials, network/resource changes or new container/volume. Down restores the
legacy FK only if there is no configured journal history; otherwise it fails atomically.
It never deletes that history to make rollback pass. Fixture teardown may explicitly drop
the owned admission receipts and 0053 journal before removing the bridge, then remove
0054/0052 in dependency order.
Unknown dependencies must fail. Operational rollback disables new composition and retains all
rows and constraints; no populated production downgrade is authorized or claimed.
