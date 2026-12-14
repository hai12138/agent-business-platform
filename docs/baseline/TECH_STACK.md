# Technology Stack

Approved CR-S6-MODEL-PERSISTENT-KEY-003 selects pinned PyCA cryptography AES-256-GCM
for an explicitly configured persistent model credential store. The PostgreSQL ciphertext
and independently managed master-key file stay separate; this adds no credential service
or supplier protocol. See the persistent credential contract and dependency manifest.

This file records approved V1 technology boundaries. Exact consumable versions, commits, hashes and
digests are authoritative in `THIRD_PARTY_MANIFEST.yaml`, lockfiles and `infra/images.lock`.

## Application stack

| Area | Approved V1 choice | Boundary |
| --- | --- | --- |
| Web/H5 | React + TypeScript + Vite | Shared product contracts and Interaction Schema; no per-Business app generation |
| Platform API | FastAPI | Versioned platform-owned HTTP contracts |
| Platform data | PostgreSQL | Platform-owned schemas; isolated from Flowable/Keycloak private schemas |
| Workflow | Flowable + bpmn-js | `WorkflowEngineAdapter`; public interfaces only; visible bpmn.io attribution |
| Agent runtime | DSH behind DSH Gateway | Structured platform wire contract; no DSH Core modification/private type leakage |
| Model gateway | LiteLLM 1.112.2 (adopted) | In-process Python library (`provider_execution/gateway.py`), MIT, hash-locked in `apps/api/uv.lock`; offline (`LITELLM_LOCAL_MODEL_COST_MAP=True`, no telemetry or callbacks), single dispatch (no retries); GATE-DEP-01 passed for LiteLLM by CR-MODEL-GATEWAY-LITELLM |
| Knowledge/RAG | RAGFlow v1.0.0-rc2 candidate | Selected qualification target; non-consumable until GATE-DEP-01 |
| Authentication/federation | Keycloak | OIDC/Admin interfaces; Platform User remains platform-owned |
| Authorization | Casbin/PyCasbin | Behind platform `AuthorizationService`; policy is not domain ownership |

Cloud models are the preferred V1 model path. Local models require separate compatibility,
capacity, data-egress, security and operational validation; success with a cloud model is not proof
that a local model is supported.

## Frozen adapter conclusions

- Flowable owns workflow execution and its database. Platform code owns the adapter, domain
  contracts and business facts.
- DSH `dsh-v0.1.6-alpha.2` can satisfy the Business Capability seam through an out-of-process
  platform gateway. The Spike source-checkout gateway is not a production artifact.
- Keycloak owns authentication protocols/credentials/sessions. Platform owns durable users and
  Identity Bindings.
- Casbin evaluates a versioned policy supplied by the platform. Platform owns role assignments,
  current facts, policy lifecycle and audit.
- Permissions and Business Rules never move into prompts.

## Hard entry gates

### GATE-WF-01 — before S3 workflow integration

Run the pinned Flowable REST Compose smoke with the immutable image, PostgreSQL, REST contract,
restart/recovery and public adapter path. Spike 1 remains evidence but does not waive this gate.

### GATE-DSH-01 — before S5 runtime integration

Produce a reproducible DSH Gateway artifact from the frozen source commit, record its artifact
SHA-256 and rerun the adapter/official SDK upgrade contract. A mutable/source-checkout runtime does
not pass.

### GATE-DEP-01 — before LiteLLM or RAGFlow consumption

LiteLLM passed this gate for exact pin `litellm==1.112.2` (CR-MODEL-GATEWAY-LITELLM-20261214: exact
version, lock hashes, license and the transitive inventory with upload dates, offline proof, gateway
and transport tests). RAGFlow remains `candidate_pin` with no invented version: approve consumption
only after exact version/commit/artifact hash, license and dependency inventory, adapter contract,
security, operations and integration evidence are validated.

### Internal mirror gate — before first private delivery

Mirror every promoted package, container and source-built artifact into organization-controlled
storage by immutable identity. Retain provenance, license/NOTICE, SBOM, vulnerability record and
contract-test evidence. This is mandatory before the first private customer delivery.

## Not V1 startup dependencies

V1 startup must not depend on OPA, Apache Camel, SeaweedFS, OpenBao, Kafka, Neo4j or APISIX. These
are neither implicit roadmap commitments nor placeholders to install. Addition requires an approved
Change Request and a demonstrated architectural gap.

## Verification discipline

- Direct packages use exact versions and frozen lockfiles; source dependencies use full commits;
  container execution uses immutable digests.
- No `latest`, open version range, mutable branch or reconstructed pin is valid evidence.
- A pin change runs the owning Spike/contract, security, migration/recovery and operations gates.
- Release evidence includes exact manifest, licenses/notices, artifact hashes, transitive SBOM,
  vulnerability result and rollback target.
