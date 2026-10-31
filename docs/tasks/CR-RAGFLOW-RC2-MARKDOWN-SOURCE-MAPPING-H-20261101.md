# CR-RAGFLOW-RC2 H — bounded Markdown source mapping

STATUS: APPROVED H on 2026-11-01: “批准 H，先实现隔离验证”.
The bounded policy, unpublished v2 DTO/proposal SQL and owned isolated validation below are authorized.
Retained TEST SQL, actual provider spend, selected-engine qualification and dependency admission remain separate.
BRANCH: `codex/workorder-publish-20261031`.
OWNER: [extended qualification](WORKORDER-EXTENDED-QUALIFICATION-20261031.md).
RELATED: [approved G1–G3](CR-RAGFLOW-RC2-WORKLOAD-MATCHING-G-20261031.md).

## Conflict report and current evidence

The frozen [rc2 contract](../../contracts/knowledge-engine.rc2.v1.md) requires an exact ordered
partition of original UTF-8 into returned chunks, with no whitespace normalization or repair.
G3 explicitly retains `validate_exact_text`. The selected source instead parses Markdown into
structured blocks and joins a heading and paragraph with one LF. For the unchanged source in
this same task, the stored original is 116 bytes including a final LF; the source-derived
prediction is 114 bytes. A synthetic readback made from that prediction is correctly rejected
by the existing comparator. No actual selected-engine execution established these bytes yet.
The original asset, source bytes, hash, completed instances and legacy publication are unchanged.

Exact source is `ac29b4b29928ca65d3efca19b6cfae3f86069b81`. The following official code explains
why a public formatting switch is not an evidenced solution within the existing General path:

| Source | Observed behavior |
| --- | --- |
| [Parser component](https://github.com/infiniflow/ragflow/blob/ac29b4b29928ca65d3efca19b6cfae3f86069b81/internal/ingestion/component/parser.go#L129) | All configured `output_format` values are unconditionally normalized to JSON at lines 206–212. |
| [File component](https://github.com/infiniflow/ragflow/blob/ac29b4b29928ca65d3efca19b6cfae3f86069b81/internal/ingestion/component/file.go) | The persisted document supplies its filename; the component does not emit an alternate parser family. |
| [Parser dispatcher](https://github.com/infiniflow/ragflow/blob/ac29b4b29928ca65d3efca19b6cfae3f86069b81/internal/ingestion/component/parser_dispatch.go#L75) | Family selection uses the upstream filename/type, not the per-family suffix list. `parse_method` is metadata; it does not select a raw Markdown parser. Errors for known types fail rather than falling back to raw text. |
| [Parser registry](https://github.com/infiniflow/ragflow/blob/ac29b4b29928ca65d3efca19b6cfae3f86069b81/internal/parser/parser/parser_type.go#L51) | Markdown resolves to `NewMarkdownParser(GoMarkdown)`. |
| [Markdown parser](https://github.com/infiniflow/ragflow/blob/ac29b4b29928ca65d3efca19b6cfae3f86069b81/internal/parser/parser/markdown_parser.go#L99) | `ParseWithResult` always walks the AST into JSON. Heading and paragraph text are trimmed; blank block separators and the final LF are not retained. |
| [General chunker](https://github.com/infiniflow/ragflow/blob/ac29b4b29928ca65d3efca19b6cfae3f86069b81/internal/ingestion/component/chunker/general.go#L738) | Markdown block merging adds the known LF separator; downstream chunk settings cannot recover already discarded bytes. |

The source investigation found no preserve-original-byte option on this approved path. This is
not a universal claim about every possible custom engine pipeline. Renaming the uploaded Markdown
to TXT, overriding runtime inputs or introducing a custom pipeline would be a different, unqualified
wire/parser path; none is applied as a workaround. Exact public blobs and SHA-256 records are retained
as private evidence. Source inspection and local predictions do not prove image provenance or runtime behavior.

## Approved decision

Approve only an additive format policy, `rc2-md-heading-paragraph-map/1`, for a bounded Markdown
heading followed by one ordinary paragraph. Keep the original exact format and comparator unchanged.
The new policy proves an explicitly named deterministic mapping; it must never produce an
`ExactTextFidelity` result or claim that extraction bytes equal original bytes.

1. The original File bytes, media type, SHA-256 and display name remain authoritative and immutable.
   Accept valid UTF-8, LF line endings, one canonical ATX heading, one blank separator line, one
   ordinary single-line paragraph and an optional final LF. ATX means 1–6 literal `#` bytes,
   exactly one ASCII space, then nonempty heading text. Both heading text and paragraph start
   with `[A-Za-z0-9\u3400-\u4dbf\u4e00-\u9fff]`; their remaining characters may only be that
   set plus ASCII space and `，。、；：！？,;!?`. Reject adjacent ASCII spaces, spaces at either
   edge, BOM, CR/CRLF, tabs and every other character. Thus inline Markdown delimiters, HTML,
   entities, links, images, tables, code and extra paragraphs are outside the accepted grammar.
   The complete original is **1–512 UTF-8 bytes**, additionally satisfying the existing File
   upload limit. This is a conservative sufficient bound derived from the selected General
   template's **512 cl100k-token** chunk target, not a replacement upload limit: byte-BPE tokens
   each consume at least one input byte and this grammar excludes special-token strings. Let
   H/P be the heading/paragraph UTF-8 lengths and N the original length. Here N=H+P+2 or
   H+P+3 and N<=512. With the default delimiter set (`LF ! ? ; 。 ； ！ ？`) retained, fragments
   partition those H+P bytes, so their total cl100k count is <=H+P<=510. The selected merger's
   `projected=currentTokens+unitTokens` adds no separator token count; even counting the one
   emitted LF conservatively adds at most one byte/token, so the extraction remains <=511.
   These are source-algorithm conditions, not a measured engine result. Qualification must
   verify the fixed cl100k asset and its byte-BPE behavior (no added special tokens); otherwise
   this sufficient-bound argument is unavailable and the format stays unqualified. The exact General parameters must remain chunk size 512,
   zero overlap, no child delimiters and zero image/table context. A changed setting or missing
   tokenizer asset rejects this profile. [The selected counter](https://github.com/infiniflow/ragflow/blob/ac29b4b29928ca65d3efca19b6cfae3f86069b81/internal/tokenizer/tokenizer.go#L783)
   uses cl100k; actual embedding-model counters/trimming and both title/content token budgets
   remain separately qualified and cannot be inferred from this chunk-bound proof.
2. Before engine dispatch, derive a complete ordered partition of original bytes into `copy` and
   `omit_separator` segments. Copy every heading and paragraph byte exactly. The only omissions
   are the second LF between the heading and paragraph and an optional final LF. Each omitted
   range must contain exactly the grammatically required LF; no arbitrary whitespace deletion,
   Unicode normalization, insertion, reordering or value substitution is permitted.
3. Derive the one expected engine chunk by concatenating copy ranges. Record original hash/size,
   expected extracted hash/size, ordered segment offsets, policy/version and exact transform
   qualification reference in a canonical digest. Segments cover the entire original exactly once;
   input and output offsets are UTF-8 byte boundaries. For the current source this predicts two
   omitted LF bytes. The model input plan separately retains the filename/title request and the
   selected engine's bounded content transform, with actual model usage still required.
4. Public readback must retain all current mapping, document status, count, availability and no-
   enrichment checks. Require exactly the predeclared chunk and byte-for-byte equality to the
   predicted extraction; reject unexpected split, reordered text, missing characters or extra text.
   Actual selected-engine qualification must establish this transform on the exact image, pipeline,
   incarnation, model mapping and tokenizer state before a live receipt may reference it. Observing
   an unexpected body can never authorize it retrospectively.
5. Coverage quotes come from **original File bytes**, with original SHA-256 and original half-open
   byte ranges. Resolve and verify quote bytes against the immutable original, then link each
   textual span to copied extraction segments. Structural omitted separators are accounted for
   by the mapping and never fabricated as engine text. The Human confirms requirement coverage
   against these original quotes; neither mapping nor a model certifies semantic sufficiency.
6. Store the mapping measurement with an explicit fidelity discriminator and policy digest in the
   new G report/proof chain. Completion, source/File authorization, original producer accounting,
   current independent publisher authorization and Human coverage acceptance remain separate.
   Never reinterpret a legacy exact report or accept a client-provided mapping as trusted evidence.

## Scope, compatibility and alternatives

The change would affect the additive format/measurement value, G source-validation/report proof,
its proposed persistence guards, and a clear report label distinguishing exact extraction from
mapped extraction. The current G `content-live/2` is an undeployed implementation with
owned synthetic test facts only (the reviewed Web client has a local checkpoint); no retained TEST `/2` reports or public consumer are evidenced.
This CR explicitly requests revising that unpublished `/2` report DTO and its proposed SQL/tests:
add a mandatory `fidelity` collection keyed by unique `source_id`, in exact one-to-one
correspondence with every configured source and source measurement. Each entry is a strict
discriminated union: `kind: exact_bytes` for the unchanged exact comparator, or
`kind: mapped_markdown`, `policy: rc2-md-heading-paragraph-map/1`, `mapping_digest` and
original/extracted byte counts for the new policy. Apply the same policy independently per File;
a mapped label cannot cover an unmeasured second source. Each variant has a strict closed shape;
unknown kinds/policies/fields, missing/duplicate/foreign source IDs and missing fidelity reject. The report digest must include the
entire typed fidelity value. Keep one `/2` process/verify/retrieve/prepare/publish/receipt surface;
no `/3` route family is proposed. Preserve all published `/1` DTOs/history and the existing exact
validator. If any actual retained `/2` dependency is found before implementation, stop and record
its exact compatibility impact rather than rewriting its bytes or digest. Recreate only owned
synthetic fixtures for the requested `/2` proposal revision; never rewrite real historical facts.
The public quote text and offsets still refer to original bytes. Update the rc2
and G publication contracts plus corresponding Domain/Architecture notes only after approval.
Any required DTO/schema additions must be explicit and additive, with strict field/version handling;
no registered migration, retained TEST SQL or historical report rewrite is included in this request.
No new permission, dependency pin, library, provider call, engine patch, source edit or alternate
business/asset is requested. The current Agent answer continues reading original local source.

Alternatives are to retain exact-only rejection for this source, or separately qualify an upstream
parser mode/artifact that verifiably preserves all original bytes. Changing the original source to
make it match extraction is not proposed. The bounded mapping option is recommended because it
makes the two structural omissions explicit while preserving independently checkable original quotes.
Approval would not resolve F item 4, security findings, real model spend or GATE-DEP-01.

## Validation, rollout, rollback and stop

- Keep every old exact positive/negative case. Add pure mapping cases for zero/one final LF,
  multibyte quote boundaries, omitted-range grammar, complete coverage and canonical digests.
  Tampered source/hash/offset/range, deletion of content, added text, unknown policy, arbitrary
  whitespace, duplicate/reordered chunks and forged mappings must fail.
- Add owned PostgreSQL proof-chain tests for exact versus mapped kinds, stale/foreign policy,
  transform/incarnation changes, producer/publisher separation and atomic report/acceptance.
  Empty-only rollback must refuse retained mapping/report facts.
- Once the existing engine safety gate is actually resolved, run the exact selected engine on
  synthetic predeclared inputs; compare public chunks and every embedding envelope, and record
  observed mismatches as failures. Source-derived fixtures are never actual engine qualification.
- Separately approve retained TEST activation, then use the same unchanged knowledge source,
  Business and Agent for affected validation, explicit Human confirmation and browser retest.
- Rollback disables only this new format; retain mappings, commands, unknowns, completions and
  reports. Exact-only profiles continue unchanged. No normalization fallback or automatic resend.

The Human has approved this precise format policy for implementation and owned isolated verification.
Update the listed contract/baseline facts within that scope. Approval is not implementation evidence,
selected-engine qualification, dependency admission or same-path acceptance PASS.
