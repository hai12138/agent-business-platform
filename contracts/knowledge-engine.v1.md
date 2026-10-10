# Knowledge engine adapter v1 — offline contract boundary

Status: implemented for **offline contract verification only** under the user's
2026-10-04 delegated technical authority. Owning execution record:
`docs/tasks/S6-knowledge-engine-adapter.md`. No public HTTP route, database migration,
RAGFlow SDK, network transport, environment activation or engine consumption is added.
This does not supersede frozen Business/Agent bindings or prove real RAG acceptance.

## Ownership

The platform owns immutable generation/source identities, original File digests,
current authorization, publication/binding and audit. A generation is an exact
platform-owned input manifest, not a mutable engine dataset's latest state. A future
persistent catalog must resolve it from authoritative state; HTTP callers cannot
supply an authorized document set or engine ID mapping.

`KnowledgeEngine` is a platform-owned port for retrieval observations. The default
implementation is unavailable and cannot make a model/network call. No parse/upload/
delete/modify operation is implemented in this checkpoint. Future ingestion needs
durable intent, idempotent external identity mapping and unknown-result reconciliation
before retry, and explicit engine/model/egress admission. Retrieval can also invoke
embedding and remains unavailable in production until the same gates are satisfied.

`Ragflow0272Codec` translates only the selected public retrieval request/response at
source commit `a024bea0cd93f39e6652a42bf84dd20c55bc560b`. It performs no HTTP operation,
reads no endpoint/credential/environment, and imports no RAGFlow implementation.
Its dataset/document identifiers stay private to the adapter. No engine accounts,
Agents, chat, templates, workflows, code executor or private schemas are adopted.

## Current-authority boundary

1. Resolve one exact generation; reject absent/drifting/disabled evidence at the
   authoritative catalog port. Verify the port returns the requested identity.
2. Resolve current authorized source IDs for the current Human and generation through
   the authorization port. That future implementation must intersect asset read/
   retrieve, independent File read and any contextual published binding/egress grants.
   It must not implement policy in an engine `user_id`, browser flag or prompt.
3. Reject duplicate, foreign, invalid or oversized source facts. An empty authorized
   set returns an empty observation locally, without invoking the engine. An exception
   is never converted into a broader scope or a fallback retrieval.
4. Send only the bounded authorized sources. The private mapping must cover exactly
   the generation, with unique dataset/document identities. Missing/bad filters fail
   closed; no dataset-wide or unfiltered fallback exists.
5. Decode the response as untrusted input. Check size/UTF-8/JSON duplicates/non-finite
   values/status/shape/count, every returned dataset and document, unique chunk identity,
   nonempty bounded content and expected generation. Reject the entire response on a
   foreign hit rather than silently accepting potentially widened upstream retrieval.
6. Re-read exact generation and current grants after return, including an empty result.
   Drift or any scope change rejects the observation. Future production composition
   must hold the existing security latch for final authority + receipt + response
   projection, without holding a database transaction across a model/network call.

The offline orchestration tests exercise call ordering and rejection. They do not
claim a real PG latch, durable receipt, current policy repository or atomic revocation
boundary; those are explicit prerequisites to production wiring.

## Finite retrieval profile

Private wire path: `POST /api/v1/retrieval`. Query 1–500 Unicode characters, output
limit 1–20, one dataset per generation, at most 20 source documents in this temporary
contract-test profile. Limits are bounded tests, not a permanent document capacity
decision. The codec sends explicit document IDs, page 1, bounded vector candidate
counts, no reranker, no keyword enrichment/highlighting, empty cross-language list,
and false knowledge compilation/KG/TOC enhancement. No user-controlled wire options.

The response byte limit is 1 MiB; each passage is at most 16000 characters and is
retained exactly, including leading/trailing whitespace. No normalization, splitting,
truncation, ranking, summary, generated answer, inferred source offset or HTML render
is performed by the platform. Engine total counts/aggregates/highlighting and opaque
metadata do not appear in platform results. Unknown optional fields are rejected until
reviewed against the fixed contract; error messages never reflect query/content.

Output is an **unverified extraction observation** with source/File/digest/generation
identity and an opaque generation-bound passage reference. It is not a published
citation or proof of original-source fidelity. Page/paragraph positions are not guessed.
Persisted extraction provenance, current citation authorization, format-specific source
location verification and human acceptance remain necessary before publication/binding.
No confidence score or requirement-satisfaction flag is synthesized. Platform output
does not expose engine document/dataset IDs.

## Compatibility, validation and rollback

Existing HTTP DTOs, schemas, bootstrap grants, paused C0 drafts and provider files
are untouched. Dependencies/manifests remain unchanged; candidate promotion is pending.
Offline tests use a clearly named contract double with fabricated extraction results.
They cover empty/foreign/duplicate authorization, scope and generation change during
execution, malformed/oversized/foreign results, exact whitespace, finite request flags,
no retries, no network activation, and default unavailable behavior. They do not prove
real engine parsing, embedding, retrieval quality or restart persistence.

Production composition stays absent until exact artifacts/licenses/security/resources,
current-authority persistence and model/egress admission pass. Rollback of this
checkpoint is to leave the adapter uncomposed; no data or dependency migration exists.

## Exact document status qualification — 2026-10-10

The additional offline `RagflowDocumentStatusCodec` accepts only an already established
private generation/source/document mapping and encodes GET of that exact document ID
with page 1 and page_size 1. It does not search by name, download, upload or parse. A
1 MiB bounded response must contain exactly one matching live local document and total 1;
malformed, partial, duplicate, foreign or unknown fields reject the whole observation.
The fixed public source maps its dataset field to `dataset_id`; the reference's older
`knowledgebase_id` example is rejected, not silently accepted as an alias. Source hashes
and the discrepancy are recorded in `docs/tasks/S6-ragflow-document-status-20261010.md`.
The finite document field set follows the fixed public list projection, including its
pipeline ID/name, creator nickname, suffix and attached metadata. These remain private;
the model-only `content_hash` is not selected by this endpoint and remains rejected.

Only platform generation/source IDs and the observed six-state run name are projected;
engine IDs, contact metadata, progress and upstream messages remain private. Every state,
including DONE, has `completion_proven:false` and `runtime_eligible:false`. No attempt,
source hash, fence, completion receipt or retry eligibility is inferred. HTTP failure,
missing documents and FAIL/CANCEL do not prove no effect: the fixed parse endpoint can
rebuild an already DONE document and partially apply a batch. This is a read-only codec
without a network port or production admission, independently useful for qualification.
The upstream handler truncates source_type to its first slash-separated segment and
normalizes an unknown or empty stored run to UNSTART. Observed local/UNSTART therefore
proves neither original-file provenance nor that an earlier attempt had no effect.
