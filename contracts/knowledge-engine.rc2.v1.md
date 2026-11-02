# RAGFlow rc2 governed adapter v1

Status: implementation and isolated verification approved by CR-RAGFLOW-RC2 A–E.
Actual dependency admission and retained TEST deployment remain separate. This additive
contract does not alter `knowledge-engine.v1`, v0.27.2 codecs or historical snapshots.

Profile `ragflow100rc2.qualified.v1` identifies the selected rc2 source and an exact
platform artifact plus subordinate dependency snapshot digest. The name is not evidence
of qualification. A deployment-owned trusted evidence reader must resolve current,
immutable engine/model/credential/budget/egress receipts for the exact generation before
any transport dispatch. Default composition has no such reader and fails closed.

The public-wire adapter supports only dataset creation, one original-source upload,
bounded document parsing, exact document readback and bounded retrieval. Provider
configuration, upstream Agents/chat/workflows, private engine tables, fallback model
selection, downloads, deletion and unrestricted document filters are excluded. Embedding
and optional reranker names are resolved from exact independently qualified registry
references; they are not default provider/model names in adapter code.

Generation/source/File/SHA-256 identity is platform-owned. Every engine mapping is an
immutable receipt for that generation, exact source and dispatch attempt. One generation
uses one dataset and at most 20 documents. Filters must be explicit, exact, unique and
nonempty. Retrieval uses 1–500 query characters, 1–20 passages, 1 MiB response limit and
16000 characters per passage; content remains exact unverified extraction. No truncation,
normalization, fabricated location, score-based certainty or automatic publication.

The codec rejects invalid UTF-8/JSON, duplicate keys, nonfinite numbers, foreign or
duplicate IDs, invalid response shape/count and oversized text. Extra enrichment remains
disabled: knowledge compilation, KG, TOC, keywords, highlights and cross-language expansion.
The fixed rc2 public retrieval envelope includes `labels`; only absent/null/empty-object
labels are accepted by this bounded source-text profile. Its ordinary chunk response may
include `doc_type_kwd` (absent/null/empty/text), `mom_id` (absent/empty string) and `row_id`
(absent/null). Nonempty parent/row identities, image/table discriminators and label enrichment
remain rejected. These fields are discarded from the decoded passages; exact mapped
source/dataset/document identity, full text and unverified-extraction semantics are unchanged.
This matches the selected `SearchDatasetsResponse` JSON fields and the fixed Go retrieval
service's ordinary-text defaults, not a fallback to the legacy Python API shape.

No automatic retry is permitted. External writes require durable operation intent before
I/O. Unknown/lost/invalid responses never prove no effect. The processing journal governs
attempt/fence/lease/cancel/reconcile; a DONE status alone is not completion or fidelity.

No caller-supplied profile, receipt UUID, ready boolean, environment switch, fixture
qualification or content payload may issue live qualification. Private dataset/document
identifiers, credential values and raw provider errors never enter public DTOs. The
current grant/security latch encloses final authority, durable receipt and projection;
no database transaction spans engine/model I/O.

See `content-live-processing.v1` for the additive durable receipts and formal release.
The existing local `{revision,hits:[{label,text,score}]}` bridge remains historical TEST
behavior; it is not this formal retrieval/publication contract.

Fixed-source wire evidence: `internal/router/router.go` routes POST chunks to
`ChunkHandler.Parse`; `internal/service/chunk/chunk.go` returns null data on complete
acceptance of the explicit unique document set. Other parse acknowledgement aliases are
rejected. `internal/handler/document.go` maps uploaded `kb_id` to public `dataset_id`;
that exact dataset identity is required, never inferred from the request alone.
These source observations are not actual endpoint compatibility or dependency admission.

The initial independent readback uses only the exact mapped document's public chunks
route, first page with a hard 20-chunk ceiling. The observed total, array length and document
chunk count must agree; larger/partial documents remain blocked, not truncated or assumed
complete. Its current rc2 field mapping is `doc.dataset_id`, `doc.id`, `chunk_method`,
`ingestion_status` and each `chunk_id/content_with_weight/available`, checked against the
selected source's immutable engine mapping. Foreign documents, disabled chunks, optional
enrichment, unknown fields, duplicate IDs and malformed content reject the whole response.

The selected rc2 public readback also exposes optional `_index` routing metadata and the
`doc_type_kwd` discriminator. When present, `_index` must be a string of the fixed
`ragflow_` plus 32 lowercase hexadecimal tenant-ID form; all returned index names must agree.
It is discarded from the decoded source projection and never selects a tenant, dataset,
source or authorization scope. Existing exact dataset/document checks remain mandatory.
`doc_type_kwd` may additionally be the exact string `text`; image/table or other nonempty
values remain rejected, as does every other nonempty enrichment field. Neither metadata
field contributes answer text or relaxes the original-byte / approved H mapping comparison.
This compatibility is grounded in the same fixed rc2 Elasticsearch `convertESResponse`
(`_index = hit.Index`), retrieval `buildIndexNames` (`ragflow_` + tenant ID), parser text
item discriminator, and the actual current TEST single-text-chunk response. No legacy
profile, report, mapping or stored source is rewritten.

The bounded TXT/Markdown fidelity comparison requires valid original UTF-8 at its stored
SHA-256 and an exact ordered partition into returned source text. It performs no whitespace
normalization, Markdown stripping, invented separators or content repair. A parser that
changes those bytes cannot pass this exact profile without a separately reviewed format
policy. `ExactTextFidelity` is a local measured comparison, not a persisted qualification,
model usage record, accepted completion, Human acceptance or formal publication. These other
proofs remain independently required, including when the engine reports COMPLETED.

Readback field observations are grounded in the selected commit's
[chunk handler](https://github.com/infiniflow/ragflow/blob/ac29b4b29928ca65d3efca19b6cfae3f86069b81/internal/handler/chunk.go)
and [chunk service](https://github.com/infiniflow/ragflow/blob/ac29b4b29928ca65d3efca19b6cfae3f86069b81/internal/service/chunk/chunk.go),
not the old v0.27.2 response shape. Actual endpoint compatibility remains to be qualified.

An explicit local TEST transport is implemented independently of the legacy candidate
client: one configured `https://localhost:<port>` origin, bounded loopback DNS pinning,
normal certificate/hostname validation, TLS 1.2 or later, one 20-second wall-clock bound,
finite codec routes and one request with no redirect/proxy/retry. A reviewed private CA
may be supplied only through trusted composition; verification cannot be disabled. The
engine API token resolver is called after TLS and current exact target/request checks;
provider Keys never enter this transport. Current checks repeat after credential resolution
and response receipt, with final platform acceptance still under its original security latch.
All runtime composition remains disconnected; no endpoint, TLS trust or engine credential
has been qualified or configured by the existence of this class. Its current checker must
correlate the stored command/operation and exact wire digest, current qualification and
engine-hop egress; constructor values alone never grant dispatch.

F1–F3 adds a separate content-purpose provider ledger. A live qualification's embedding
`budget` reference denotes the exact current content BudgetPolicy eligibility only, never
an actual reservation, spend or model completion. Processing obtains attempt/fence from the
existing claim first; only then may F create a workload admission and reserve child model
requests. Retrieval allocates its immutable command identity before creating its exact
query-purpose admission in the same transaction. Source/embedding completion proofs must
read F's accepted immutable completion for that exact workload, not infer it from policy,
engine status or a connection probe. Existing provider source enums/profiles stay unchanged.


## Approved H bounded Markdown mapping

H adds `rc2-md-heading-paragraph-map/1`; the exact comparison above and `ExactTextFidelity`
remain unchanged. This policy accepts only the exact UTF-8/LF, one canonical ATX heading plus
one ordinary single-line paragraph grammar and 512-byte ceiling stated in the approved H CR.
The selected General configuration and fixed cl100k tokenizer behavior require measured
qualification, as do actual model counting/trimming and title/body envelopes. No generic
Markdown parser, normalization fallback, source edit or new dependency is introduced.

Before dispatch, derive ordered `copy` and `omit_separator` ranges covering every original
byte exactly once. Only the second inter-block LF and an optional terminal LF may be omitted.
Bind original/extracted hashes and sizes, policy, ranges and exact transform qualification to a
canonical mapping digest. Readback uses the existing strict document/mapping/status/availability
checks and must contain exactly the one declared chunk, equal to the predicted extraction.
The result is mapped fidelity, never exact-byte fidelity or live qualification by itself.

Quotes resolve to original bytes/hash/ranges and link textual spans to copied ranges. The
unpublished `content-live/2` report requires `fidelity` in one-to-one correspondence with
configured/measured sources. Each closed value is either `{source_id,kind:exact_bytes}` or
`{source_id,kind:mapped_markdown,policy:rc2-md-heading-paragraph-map/1,mapping_digest,
original_bytes,extracted_bytes}`. The entire value participates in the immutable report digest.
Unknown kinds/policies/fields and missing/duplicate/foreign source identities reject. Old v1
reports remain unchanged; no retained v2 facts may be rewritten. H authorizes isolated
implementation/verification only, not retained TEST SQL, real supplier spend or dependency admission.
