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

`platform_knowledge_execution` contains budget, command, state, dispatch, claim and result tables.
The command's current state is only a projection of its immutable revision history. PostgreSQL
enforces one active command per engine, exact generation/budget context, immutable dispatch bodies,
parent-budget reservations and one claim/result per dispatch. Every mutation has an atomic content
Outbox reference. The SQL down refuses retained budgets/commands; rollback is not a history eraser.

Successful embedding outcomes retain actual measured usage, including an overrun. Missing/unknown
or failed outcomes keep the reserved amount; an unclaimed cancellation alone releases token/cost
reservation (request/input allowances remain consumed). A command with any unresolved claimed
dispatch cannot release engine ownership as completed/failed. These records do not themselves prove
engine completion or allow publication. The initial core has no operator reconciliation route for an
unknown external write; that readback path must be composed before actual processing acceptance.
