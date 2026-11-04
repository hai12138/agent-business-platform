# Reusable current-local knowledge execution /1

Authority: approved ordered local-system plan L04, including normal repeated source processing,
current-service additive storage and online retrieval. This is a new normal execution protocol;
old finite rc2 qualifications, F/G/H receipts, published versions and pending-admission profile
remain unchanged. This document records implementation direction, not deployed capability or fees.

## Identity and immutable input

A processing command binds the authenticated Human, exact configured generation, all original
File IDs/hashes, extraction profile/digests, exact installed engine/model configuration and a
server-quoted finite budget. Updates create another source revision and another generation; old
publications continue to reference their original generation. No latest-version fallback occurs.
Only current knowledge ingest + source read permits processing. Current retrieve + source read and
an exact published reference permit ordinary retrieval. A prepared configuration is not execution.

Normal execution uses the installed rc2's public dataset/document/parse/retrieval/readback APIs.
Original files are retained independently; an engine acknowledgement is not completed processing.
Completion requires terminal document states plus read-back chunks attributable to retained source
text. PDF/DOCX quotations identify the derived extraction profile and original page/paragraph;
TXT/MD keep original source references. Whitespace normalization must be explicit and checked.
Unmatched text or absent completion cannot become a citation or published successful index.

## Budget and accounting

A server-generated offer identifies the engine, model revision, credential-generation reference,
rate/currency, source digest, purpose, maximum requests, input/tokens and cost. Human confirmation
can only accept/tighten this offer. Confirmation is retained and never inferred from a saved source,
old qualification or read-only preview. New actual spending for this task awaits a concrete approved
execution batch; the exhausted L03 batch cannot be reused.

Each operation has a durable identity before engine I/O. A normal engine workload is exclusively
bound to one retained command. Embedding requests are attributed to that command using the fixed
installed engine identity and active workload; the engine never receives a supplier credential.
The platform retains exact ordered request digest, bounded input, reserved cost, dispatch claim,
actual supplier outcome/usage and response bytes. It checks current model/credential/source
availability before dispatch. One request digest in a workload has one possible supplier dispatch;
completed duplicate requests read the retained response, unknown requests cannot dispatch again.
Parent budget reservations serialize across concurrent requests and survive restart. An unknown
claim continues to hold its reservation. Engine parse retries do not create another paid request.

Online retrieval can use an owner-confirmed knowledge budget shared with current authorized
knowledge readers; this is explicit cost delegation, not a knowledge/File/Agent permission grant.
The caller remains the requesting Human in audit. Billing/credential ownership stays with the
budget owner, whose current model and credential authority is checked separately. Budget sharing
cannot bypass current knowledge/Agent access. Default budget visibility is owner-only; shared
consumers receive only remaining availability and request result, never credential information.

## Command lifecycle and recovery

Queued commands atomically record immutable input, budget reference and Outbox. A unique durable
claim precedes a possible engine write. Request transport failures leave that operation unknown;
only exact readback/reconciliation can resolve it. Unknown create/upload/parse commands are not
silently repeated, and an unfinished engine workload is not reassigned to another command.
HTTP response loss after completed local work is recovered by the original actor/key GET receipt.
Browser locks retain command identities through reload/expiry and never manufacture success.

Processing verification and publication are separate. Publication records exact completed source,
configuration, readback/citation digest and explicit coverage decisions for any bound Business
requirements. No parser or model declares semantic coverage. Retrieval records exact published
version, caller, query, actual result/no-hit and citations. No-hit is a successful empty result,
not a provider failure or invented answer. Online Agent and node reads cite only current-authorized
retained evidence and cannot alter workflow roles, rules or completion state.

## Local rollout

Additive journal and budget storage is validated by transactional reversal and retained-row
fingerprints in the existing database, preceded by a readable backup. No environment reset or new
ports. Existing F/G schemas and receipt semantics are not weakened to fit normal execution. Load
only reviewed files through the current closed launcher. Dependency findings remain recorded;
the latest local plan does not require their remediation for this functional work. Actual
engine/Agent/visual acceptance is recorded separately after the normal implementation is loaded.

## Journal implementation boundary

`platform_knowledge_execution` contains budget, command, state, dispatch, claim, result,
embedding_origin, embedding_reuse, engine_recovery and publication tables.
The command's current state is only a projection of its immutable revision history. PostgreSQL
enforces one active command per engine, exact generation/budget context, immutable dispatch bodies,
parent-budget reservations and one claim/result per dispatch. Every mutation has an atomic content
Outbox reference. The SQL down refuses retained budgets/commands; rollback is not a history eraser.

Successful embedding outcomes retain actual measured usage, including an overrun. Missing/unknown
or failed outcomes keep the reserved amount; an unclaimed cancellation alone releases token/cost
reservation (request/input allowances remain consumed). A command with any unresolved claimed
dispatch cannot release engine ownership as completed/failed. These records do not themselves prove
engine completion or allow publication. Original unknown results stay immutable. Exact dataset-name,
document-name and parse-status readbacks append separate recovery observations and reconstructed
acknowledgements; absent or ambiguous originals cannot unlock a repeated write. SQL checks that
recovery is an engine fact and cannot clear an unknown supplier charge.

An exact installed model/credential/owner/configuration and ordered embedding input has one global
origin per engine. Later commands reuse successful bytes with an independent attribution event and
no new charge; unknown origins are never resent. Wire model names include the immutable configuration
digest, separating changed configurations and retained F/G calls. Source/reader authority is checked
before reuse; no cross-owner or changed-model cache reuse is inferred.

Normal publication references the exact completed report and source generation. A general index may
publish without a Business coverage claim. Any such claim additionally retains current Business
revision/digest, requirement identity/description and explicit Human-selected original quote IDs.
The common publication read union recognizes this distinct origin and still rejects ambiguous
multi-origin versions. Historical origins are neither rewritten nor given invented coverage.

Normal retrieval filters the exact published dataset/documents and accepts only measured chunk IDs
and unchanged engine text hashes. Answers use retained original quotations/locations, including
explicit PDF/DOCX projection provenance. Empty hits are a successful result. A lost platform HTTP
response can read the retained command; a lost engine retrieval response currently has no original
rc2 receipt endpoint and stays unknown without an automatic second query. This limitation must be
shown accurately until a separate concrete recovery behavior is implemented.

## Text projection and selected-engine readback

Normal processing uploads `platform-document-text/1;pypdf=6.21.4` text projections as UTF-8 TXT,
with stable file-ID filenames, retaining the original format/hash and projection digest separately.
For TXT/MD the text bytes are the original UTF-8 bytes; Markdown is indexed literally rather than
silently removing formatting syntax. For text PDF/DOCX the platform extracts page/main-body text;
this is not a claim that rc2 parsed the original binary or that OCR/headers/footers are supported.

The new `whitespace-only/1` mapping ignores whitespace only for comparison, retaining exact source
quotations and UTF-8 ranges in the original text/projection. Repeated passages map to distinct
positions before overlap is reused. Full processing coverage requires all non-whitespace characters
to be covered by attributed engine chunks; missing words, punctuation or repeated passages do not
become complete. This measured fidelity is still separate from Human semantic requirement coverage.

Normal dataset names bind the immutable command, upload names bind retained File IDs, and public
document/chunk reads bind exact engine identities. Chunk reads page at 20 records, bounded at 1,000
per source. Terminal status and exact count are checked independently of parse acknowledgements.
The original finite transport/edge defaults stay unchanged; an explicit normal-readback composition
adds bounded document and chunk-page GETs on the existing localhost edge, without another port.
