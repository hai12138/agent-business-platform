# Existing knowledge processing requests — HTTP and page operations

Status: PASS_WITH_LIMITATIONS; branch `codex/s6-c5-runtime-20261008`, continuation from the parallel
integration task. Read AGENTS, canonical README, CONTEXT/protected historical status,
V1 reuse-first authority, S6/S7, architecture/access/DoD/dependency baselines and the
content-lifecycle, processing, configuration and admission contracts. Ordinary technical
interface design is delegated in V1 plan lines 30–36; no new product or permission scope.

Decision: expose existing legacy journal registration/read/cancel and actor-bound receipt
recovery with [a separate closed HTTP contract](../../contracts/content-processing-http.v1.md).
Reuse ContentProcessingService, PostgresProcessingRepository and 0053/0055. Do not create a
second processing catalog, parser or scheduler. Configured-generation lifecycle is a later
separate slice; empty engine configuration cannot block cancelling an existing request.

Alternatives: a generic command endpoint would expose internal admission transitions;
inline reconcile would violate require_standalone_dispatch inside authenticated HTTP's
transaction; rewriting old capture state violates its immutable contract. All are rejected.
The new endpoints project bounded current facts and cancellation receipts, not engine readiness.

Owned files: new processing HTTP contracts/DTO/API, narrow existing processing service and
repository additions, root-only main/middleware registration, dedicated frontend client and
state component, minimal existing Knowledge detail mount and matching tests. No old SQL,
permissions, protected drafts, real identity/credential changes or engine startup.

Acceptance: real isolated PG/HTTP registration, cancel, reload receipt and unchanged legacy
capture; closed payload/query; Human/source/cross-asset/current grant rejection; competing
cancel and cancel/revoke latch ordering; no claim/attempt/engine call on blocked cancellation;
pending outcome retained for dispatched attempts; session and target changes reject stale
frontend results; unknown response is read back without replay. Independent review and
scoped regression/static checks precede local checkpoint. This is operation governance,
not RAGFlow processing, parsing or published Knowledge acceptance.

Compatibility/rollback: additive endpoints and page component leave the legacy blocked
decoder unchanged. No migration or schema down. Disable composition to roll back; retain
all journal and Outbox history. Remaining engine/model qualification is explicitly separate.


Validation on isolated Mac resources (2026-10-10): 72 backend tests passed, including
real platform factory/PG and loopback HTTP, both cancel/revoke latch orderings, two
competing cancels, source-generation forgery, outbox rollback, actor-bound receipts,
accepted/current divergence, and existing content/credential regressions. Six source
files passed mypy; scoped Ruff passed. Browser client/component plus existing content
client: 43 tests passed, including synchronous double click, target switch, unknown
response recovery, receipt 404 without replay, foreign actor, late session, storage
failure and read denial. Nonincremental TypeScript and scoped ESLint passed before
checkpoint; final combined Web build follows integration of the other fixed UI slices.
Evidence is ignored under `.local/s6-c5-runtime-20261008/processing-*20261010.*`.

Independent design review found the missing no-store boundary before implementation;
fixed with an exact processing-path header classifier, leaving credential-only body
limit/redaction intact. UI review preparation found a synchronous double-click result
loss; a ref lock and target-reset regression now cover it. No tests or assertions were
removed. The source capture stays immutable; no pipeline or engine is enabled.

Limits: these component tests are deterministic hook-level tests, not a browser or
human visual approval. This slice does not prove RAGFlow, real model processing,
configured-generation execution, retrieval or publication. No credentials, grants,
real identity mutations, notifications or PROD operations were performed.

Independent UI review also found that recovery could supersede the initial GET without
clearing its loading flag. Recovery now settles loading for its own active generation;
deferred initial read plus successful/404 recovery are both regression-tested. Backend
independent review found no confirmed P0/P1/P2 in the final source read.

Post-fix independent UI review replaced its earlier FAIL with PASS_WITH_LIMITATIONS;
no remaining confirmed P0/P1/P2 in the reviewed slice. The full current Web suite and
Vite build also pass (existing chunk-size warning retained); this is before pending
Business/Agent and directory integrations, which retain their own review blockers.

Production-entry follow-up: all 26 processing HTTP cases now build
`create_production_app` directly with the synthetic verifier/current real PostgreSQL
AccessApplication, including the actual loopback server case. Added no-auth configuration
503 and malformed-ID 422 privacy checks. All passed; scoped Ruff passed. Separately,
34 existing access HTTP/mount/PostgreSQL tests passed after the integrated middleware
change. This strengthens factory evidence without introducing a live IdP or engine claim.
Logs: `processing-production-factory-20261010.*`, `integrated-access-http-20261010.*`.

Native-dialog P2 follow-up (2026-10-10): the parent review found that Escape/backdrop
could close the native dialog while a cancellation was pending, leaving React's
confirmation flag true after a definitive 409 and preventing reopening. The component
now passes `dismissible={!busy}` to the existing Modal. No shared Modal or cancellation
contract changed. A deferred-conflict component regression and actual Chrome harness
exercise pending Escape and backdrop attempts, absent close/disabled return controls,
visible 409, settled close, and successful reopening with exactly one POST per scenario.
The harness uses the real component, client, HTTP decoder and native dialog with synthetic
loopback responses; it creates a random-port server and closes its own browser/server.
Both browser cases and all 32 processing client/component tests passed; nonincremental
TypeScript and scoped ESLint passed. Source hashes and two screenshots are recorded under
`.local/content-processing-modal-browser/1791600278682-307e4126/`. This supplies browser
interaction evidence, not real engine or Human visual approval. No external requests or
page errors occurred. Parent's original P2 supersedes the earlier no-findings statement;
the new regression specifically covers that missing native-dialog boundary.
