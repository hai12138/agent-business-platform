# LiteLLM current-local execution v1

Authority: ordered local-system plan L03 and the bounded three-call acceptance approval.
The older isolated qualification remains historical evidence. This composition is an additional
component of the current local environment, not another TEST installation. No published port,
new model account, provider credential copy, gateway database or separate call ledger is required.

Use the previously measured LiteLLM 1.106.6 source
`61c6ab78393ef45683dd7d963d2a315bd845e20b`; ARM64 image
`sha256:50aeda8cac702cf971c6631939578f023842854e08c8b46204593700996a583e`.
Record image identity and worker source hashes at startup. Dependency/security findings remain
open and do not block the approved local functional work. This does not promote GATE-DEP-01.

The platform's immutable admission identifies the actual provider, model, credential generation,
selected policy and tariff. Its durable claim owns at-most-one paid dispatch and quota reservation.
The explicit new Agent policy uses the LiteLLM transport; historical static bindings retain the
existing direct provider path. No fallback occurs after any attempted request.

LiteLLM runs as a bounded stateless SDK worker in the pinned local component. A stdio relay
transfers request/response translation; no provider URL is replaced by localhost in the admission.
The worker receives the already prepared minimal context and a placeholder key, never a real key.
Its HTTPX transport emits one proposed upstream request. The platform compares the exact method,
URL and JSON body with its approved codec, then performs existing DNS/TLS, current authorization,
credential resolution, deadline and HTTP handling. A second proposed request is never dispatched.
This preserves current platform-owned network/credential behavior without an extra public listener.

The platform retains the raw provider response and compares LiteLLM's model, choice, content,
finish reason and token counts against it. The original provider codec validates the raw response,
cache counters, schema and tariff. LiteLLM-normalized defaults cannot replace missing evidence or
invent cost. Errors, timeout or incomplete exchange remain unknown and retain the original claim;
read-only receipt recovery never repeats a provider call. Worker diagnostics contain only finite
status codes; input/keys/outputs are not written into gateway logs or checkpoint commits.

Initial supported path: TEST Agent fast/intent classification with the configured DeepSeek
chat protocol. Analyst, embeddings, reranking, streaming, model fallback and other suppliers are
not implied. Actual provider acceptance is recorded separately from zero-fee SDK relay tests.
