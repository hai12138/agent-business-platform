# RAGFlow exact document status — offline qualification

Status: **PASS_WITH_LIMITATIONS — offline codec only; RAGFlow NOT ADMITTED**.
The Human continuation authorizes the next bounded RAGFlow adapter slice after Workflow. RAGFlow remains the existing AMD candidate, not replaced or
promoted. AGENTS/SoT, Dependency/Architecture/Technology baselines, V1 reuse-first,
S6 knowledge-engine record and knowledge-engine.v1 govern this work. No paused path,
manifest/lock, permission, migration, production composition or Agent UI gate changes.

On this Mac, fetched only the public fixed document handler, response mapping,
query projection, serialization helper, constants and model sources at
`a024bea0cd93f39e6652a42bf84dd20c55bc560b`. Verified Git blob IDs against the
previously retained fixed tree; none of the sources was imported or executed. Evidence is
ignored under `.local/ragflow-document-qualification-20261010/`.

| Fixed source | Git blob | SHA-256 |
| --- | --- | --- |
| api/apps/restful_apis/document_api.py | 7428312e2e244ce823167c14d4519d4a0503be2a | 06364bf4f07dd070ebf0ddac610dc44b52013269a14c314549f0cef2fbc3d4b7 |
| api/apps/services/document_api_service.py | 707894abada8f82b12a835402015c8efdf5c88e7 | ac43792254aac46d372acaa4bf1a7fb93a4b26df47414ea109983ec7283c6512 |
| api/db/services/document_service.py | 8dfc70608548ec6f9ddeaede111483ebd84438d5 | 323fc77b4d9405ad0e9812592eab0d3c8f04cee72abd1c163fe0bc0dd4f79275 |
| api/utils/api_utils.py | a112f09e6166a9fa2577965f8b93c62415a2c961 | 9ce257675afb49a2c687abbec42781d471bab02cbb31f85c3c4462effd91dae4 |
| common/constants.py | febfd34071c19ea7e5144312c5d1c0e3460f28a7 | f40927adca3fe78ba8c85b4c564f268e17e1143a9130d62b0dddd803670a7f3a |
| api/db/db_models.py | 1b59e97e8422a128c944b87abdcdce4bcba2793c | 65afe20e083f39c7b258fe49a41b74590d1eddd1401fe30229b9b859dd9f6046 |

Evidence resolves a qualification mismatch: the public reference list example says
knowledgebase_id, but the actual public handler calls map_doc_keys, which maps kb_id
to dataset_id and numeric run values to names. The pure codec targets this exact source
response; it rejects the stale example field and does not guess aliases. This is an
upstream documentation discrepancy, not a change to any platform public HTTP contract.
The fixed handler validates a supplied exact document id against the dataset and uses
it as the filter. Download is a different endpoint and is not used for status.

Implement only encoding of GET for an existing private generation/source/document
mapping (id, page 1, page_size 1), and bounded decoding of exactly one live local document.
The output includes platform generation/source IDs and the observed run name only;
private IDs, progress messages and metadata are not projected. DONE remains unverified:
no attempt/fence association, original-file proof, write retry or journal completion is
created. Non-200/error/empty/partial/foreign responses fail closed. There is no transport,
upload, parse, retry, engine import or production activation.

The fixed parse handler only prevents an already RUNNING document; parsing DONE can
delete/rebuild chunks/tasks, and a batch can partially apply. Consequently HTTP errors,
FAIL/CANCEL/404 or a missing receipt cannot establish no effect. Lost upload responses
also cannot be recovered by guessing a document from name/size/time. This slice supplies
read-only observations for a future qualified reconciliation design, not ingestion.

Acceptance: socket-denied tests across exact identity, malformed/duplicate/oversized
JSON, all six states, whole-response rejection, private projection and unchanged default
admission; static checks, independent review and local checkpoint. Rollback leaves the
codec uncomposed. Actual candidate provenance/SBOM/CVE/resource/model/egress and real
parse/index/retrieve/source-fidelity gates remain open.

## Fixed projection review and regression

Independent review confirmed a P2 before this checkpoint: the initial positive fixture
followed the older public example and omitted five fields returned by the fixed list.
DocumentService.get_cls_model_fields selects 25 columns; get_by_kb_id adds pipeline_name
and nickname through left joins, then attaches meta_fields to every row. map_doc_keys
renames four keys and preserves the other top-level fields. The exact 28-field closure
therefore adds pipeline_id, suffix, pipeline_name, nickname and meta_fields.
The model contains content_hash, but this endpoint does not select it: it remains a
rejected field, not source proof. The adapter does not read engine tables or import this
code; source inspection only establishes the supported public response shape.

The source-shaped fixture exposed seven failures before the codec fix; all six run
states and nullable left-join fields now pass while unknown fields still reject the whole
response. Private pipeline/creator/metadata fields never appear in platform output.
Total is counted after the exact document-ID filter; duplicate joins still fail closed
instead of selecting an arbitrary result. The public helper's full envelope is verified.

TaskStatus has exactly six named states. The upstream helper maps empty/unknown stored
run values to UNSTART, and the handler truncates source_type to its first slash-separated
segment. These observations cannot establish original-file provenance, no prior attempt
or no effect. DONE remains unverified and cannot complete a journal attempt.

Mac connection recovery and public TLS interruptions were retained as failed attempts;
no test was substituted from another environment. Final source downloads were matched
against the retained commit tree using Git blob hashes before review; sources were not
imported, installed or executed.

## Validation and handoff

Branch: codex/s6-c5-runtime-20261008; starting HEAD
52f1ba2068c08ddbe9f513ce59f7d4511d4b61f1. Four owned files: the new document-status
codec and its tests, the additive offline knowledge-engine contract section and this
record. No schema, permission, dependency, HTTP route or runtime activation is added.

- 58 dedicated socket-denied tests plus 89 existing knowledge contract/content admission/
  Agent model-policy regressions: **147 passed**. The earlier 7-failure projection run
  remains retained as proof of the fixed compatibility defect.
- Strict mypy on both Python files, Ruff check/format and baseline validation passed.
- Independent final review matched the actual 28-field projection by static AST, verified
  the additional four source blobs/hashes, reran the 58 dedicated tests and found no
  remaining confirmed P0/P1/P2. This closes the specific five-field P2.
- Protection check preserved all 41 protected paths, 42 dirty snapshots, nine originals,
  five locks and two historical backups. No push, PR, real credentials, model call, engine
  installation or external effect occurred.

Raw source evidence stays in the ignored qualification directory above. Test/static
evidence is under `.local/s6-c5-runtime-20261008/`, prefixes
ragflow-document-projection-before-20261010, ragflow-document-projection-final-20261010
and ragflow-document-types-verified-20261010. This pure uncomposed slice needs no new
PG/browser gate; neither real HTTP/engine execution nor production qualification was run.
Next ready: use this exact read observation in a separately reviewed reconciliation
design after the candidate and execution gates pass. It cannot close ingestion on its own.
