# Agent TEST entry configuration — v1

Authority: S5 / approved CR-S5-001 A1+A2. This contract adds mutable entry configuration, not
PROD release, Business grants, model/knowledge governance or automatic Agent activation.

## Configuration and entry

One stable runtime configuration references one exact immutable Agent Version and its integrity
hash. Its accepted revisions and selector references remain immutable history. Changing audience,
access or channels increments the configuration revision without rewriting the Agent Version.
Optimistic create uses expected_revision 0; update must match the current revision.

The closed TEST policy contains exactly one access selector: enabled Human IDs OR existing active
enterprise-global Business Role IDs. Platform Roles and Service identities are not substitutes.
The explicit nonempty TEST Human audience intersects that selector and the chosen Web/H5 channel.
Channels must be a subset of the frozen Agent channel intent. Empty/duplicate/unresolved selectors,
unknown keys and other environments reject. Creator, administrator and model text confer nothing.

Current entry reloads the enabled verified Human, complete current principal facts, current policy,
current active role assignments and exact Agent Version. Later role revocation, disabled identity,
policy narrowing or a missing channel denies the next request. Entry gives no Business grant and
does not replace capability/current S3/S4 authorization, model/resource resolution or dispatch gates.

Saving configuration is not deployment. Normal entry additionally requires trusted persisted
availability backed by matching Agent execution evidence; an absent availability implementation
denies. A trusted candidate-test application seam independently requires agent_test_runtime/test
on the exact Agent Version and still applies Human, selector, audience and channel restrictions.
It is not an end-user HTTP bypass and cannot publish, deploy, manufacture test evidence or effects.

## HTTP and independent authority

All routes use the existing verified Human HTTP boundary. Generated OpenAPI uses closed DTOs.

| Method/path | Input | Current TEST action |
| --- | --- | --- |
| PUT /v1/agents/{agent_id}/versions/{version_id}/runtime-configuration | expected_revision, policy | agent_test_runtime/deploy |
| GET /v1/agent-runtime-configurations/{id} | None | agent_test_runtime/read |
| GET /v1/agent-runtime-configurations/{id}/revisions | None | agent_test_runtime/read |

Targets are resolved to the stored exact Agent Version. The deploy action permits editing the
deployment configuration but does not itself make it available. Actor IDs, source hashes,
passed/enabled flags, evidence IDs and environment are not accepted configuration input.
401 unauthenticated; 403 denied; 404 absent; 409 stale/unavailable; 422 malformed; 503 unconfigured.

## Persistence and rollback

Migration 0032_agent_entry_configuration adds four owned platform_agent tables: configuration
heads, immutable revisions, normalized Human/Business Role selector references and atomic Outbox.
Bound SQL parameters and the shared platform security transaction are used. Source guards bind
the exact parent/version/hash, history and complete selectors; restrictive references retain
Human/role/version facts. Service identities or Platform Role IDs cannot satisfy selector FKs.
No provider-private database, new dependency or modification to old migration files is needed.

Operational rollback pauses admission and retains all policy/history. Down is disposable-fixture-only,
restrictive and atomic with no CASCADE; downstream references block rollback. Application startup
does not run migrations, create grants, nominate an audience or activate an Agent.

## Slice boundary

The initial configuration slice installs no runtime execution endpoint. The additive
`agent-runtime-test.v1.md` application contract now provides persisted Agent test evidence and
explicit availability; composition must inject that trusted port before normal entry can succeed.
Neither this configuration API nor a successful Business capability test proves Agent runtime.
