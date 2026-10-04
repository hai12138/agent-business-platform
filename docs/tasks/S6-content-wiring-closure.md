# S6 content wiring closure — 2026-10-04

Status: PASS_WITH_LIMITATIONS for this bounded closure. Start HEAD `f31dc5f3a045ea38b271a109daa76bc3bfb4d0aa`,
branch `codex/s5-remediation-real-test-delivery`; direct human authorization.

## Scope and authority

Apply AGENTS and P0 > P1 > P2 > P3 > P4 > P5. Sources: baseline README,
CONTEXT/unchanged PROJECT_STATUS, Product/Domain/Architecture/Access/UI/Frozen UI/
Tech Stack/Dependency/DoD/Execution, ADR0005/0006, V1 reuse-first plan,
S6 index/wiring records, CR-S6-002 and content/KnowledgeEngine contracts, existing
K01/K04/K06/K07 mapping. Preserve prior evidence and nine original snapshots.

CR-S6-002 A3 explicitly requires a current Human with file/create OR
knowledge_asset/create authority to query content capabilities. No subsequent
explicit approval relaxing that gate was found; f31dc5f's Human-only rule is a
contract deviation to correct, not a new permission or grant. The current global
profile may be read if installation-wide create is allowed in TEST or PROD;
an explicit resource grant is not installation creation authority. Processing
remains blocked; obtaining profile metadata grants no operation.

Complete receipt recovery for accepted uploads and source association whose
responses are lost, including reload and route/session isolation. Persist bounded
recovery identities only, never file bytes, draft input, bearer or secret. Do not
automatically replay writes or silently associate a recovered upload. Keep current
File/source/asset permission, disable, revision, receipt and transaction rules.

Tests stay at agreed public Service/Repository, HTTP and browser seams. Only new
task-owned PostgreSQL/runner resources; strict DSN guard unchanged, platform DB
not published, source bind read-only, separate strict browser port. Existing
services/databases/volumes are not restarted or reset. Use only cached pinned
PG/Python and already locked dependencies. Raw command/test/browser logs under
ignored `.local/contentclose-20261004/`, including failing attempts; no old evidence
is fabricated or rewritten.

Start hashes: 41 protected paths match, nine archived originals match, zero
mismatches. Existing dirty provider_boundary/provider_http, deepseek_protocol/
test_deepseek_protocol, PROJECT_STATUS, prior reviews, Phase3 task docs and spikes
remain protected and unstaged. No other implementation writer is authorized.

## Evidence and stop

Final results, resource identities, log hashes and applicable regressions are indexed below. No new dependency/migration, parser/retrieval
engine, Embedding/model/provider call, DSH Core edit, permission default, push or PR.
RAGFlow v0.27.2 remains unadmitted. This is not S6/S7/V1 or Gate A/B acceptance.
Stop after scoped local commit and handoff.

## Final result and checkpoint authority

Final verification completed on 2026-10-04 against the existing implementation at
start HEAD above. On 2026-10-04 17:04:05 UTC the user explicitly approved final task
record updates, exact staging and a local checkpoint. This finalization changes only
this record; source, contract and test bytes remain those verified. It does not retry
historically rejected formatting/API patches or change any security configuration.

The capability query now enforces CR-S6-002 A3's current independent installation
create authority. Accepted upload/source-association recovery survives reload, keeps
the original target and revision across navigation, and requires explicit continuation
after upload receipt recovery. Accepted association recovery does not write again.
Read-only assets remain visible under their independent grants when capability metadata
is denied; upload controls remain unavailable. Late rejected requests cannot clear a
new session's pending receipt. No automatic resend, hidden grant or engine admission.

## Final validation and immutable evidence index

All paths below are repository-relative ignored evidence, never checkpoint contents.
Final run root: `.local/contentclose-20261004/final-recheck-20261004T164340Z/`.
`verification-summary.json` records the verification-only state before checkpoint
approval; its no-commit statement remains accurate historical evidence, not overwritten.

| Check | Actual result | Evidence under final run root |
| --- | --- | --- |
| Applicable non-model backend | 1429 PASS, 637.33 seconds, exit 0 | `backend-full.txt`, `backend-full.exit.txt` |
| Content PG/HTTP/domain/codec | 99 PASS, 23.70 seconds, exit 0; overlaps backend, not added | `pg-http-focused.txt`, `pg-http-focused.exit.txt` |
| Frontend | 478 PASS / 80 files; lint, typecheck, build PASS; existing bundle warning | `frontend-{test,lint,typecheck,build}.txt` and exit files |
| Python static | Scoped Ruff PASS; strict mypy PASS / 12 files | `ruff.txt`, `mypy.txt` and exit files |
| Repository | Baseline, Workflow boundary / 956 files, offline uv lock / 31 packages PASS | `baseline.txt`, `workflow-boundary.txt`, `lock.txt` and exit files |
| Guard self-test | F9 self-test PASS; not product/browser acceptance | `f9-selftest.txt` and exit file |
| Browser | 8 groups PASS; real platform HTTP/PG, synthetic external IdP and deliberate lost responses | `browser.txt`, `browser-artifacts/result.json` and PNGs |
| Preservation | 41 protected files + 9 archived originals + all 51 initial dirty files unchanged; no path changes; staging empty | `protection-final.json`, `worktree-start.json`, `git-status-final.txt` |
| Evidence integrity | SHA-256 index of final logs and browser artifacts | `evidence-sha256.json` |

Backend command in the isolated runner, with API and tests on PYTHONPATH:
`python -m pytest -o addopts= -q -p no:cacheprovider
--ignore=tests/test_provider_boundary.py --ignore=tests/test_provider_http.py
--ignore=tests/test_deepseek_protocol.py --ignore=tests/test_agent_model_policy.py`.
Those four paused model/provider groups remain excluded, not claimed validated.
Focused command uses the same pytest flags with `tests/test_content_http.py`,
`tests/test_content_persistence.py`, `tests/test_content_domain.py` and
`tests/test_knowledge_engine_contract.py`.
Frontend commands: `pnpm --dir apps/web lint`, `typecheck`, `test`, `build`.
Browser: existing `node tools/frontend-s6-content-browser.cjs`, installed Playwright
1.62.1, dedicated strict Vite port 18878 and API port 18876. No dependency installed.

Browser groups cover real upload/source capture and blocked reload; exact history;
lost upload response, receipt recovery and original-target association after route
switch without another upload; lost association response without another revision;
real concurrent 409 with input retained; lost create response without duplication;
creation grant revocation with independently readable asset retained; and full read
grant revocation with protected sources cleared. Test API exited 0; its own Vite exited.

Earlier red/green attempts remain in `.local/contentclose-20261004/`:
`capability-{red,green}.txt`, `client-recovery-{red,green}.txt`,
`session-isolation-{red,green}.txt`, `upload-recovery-{red,green}.log`,
`pg-http-focused*.txt`, `api-regression.txt` / `.xml`, `pg-diskfull.log` and
`pg-failure-state.txt`. The old full run reported 4 failures, 910 passes, 516 errors;
retain it as failed evidence. The successful final run does not establish that every
old failure had a single capacity cause. Earlier browser success precedes the final
UI changes; only the final run above validates the final bytes.

## Final isolation and capacity

Only the existing recheck pair was started after verifying owner/task labels,
images, mounts, network and strict DSN guard. Both labels are
`task=contentclose-20261004`, `owner=content-wiring-closure`.

| Resource | Exact identity / boundary |
| --- | --- |
| `contentclose-20261004-recheck-pg` | `14851b104978630b91218a886685b234f76e35ad2ef118007a3d42aa10fd4dc7`; 2 GiB tmpfs, 3 GiB memory, no old volume; namespace loopback 55432, no PG host publication |
| `contentclose-20261004-recheck-runner` | `5db1a768da78f046af4797dbc7abb6ac5b1c5d9fd51ee4b9858029374b822f9b`; exact PG network namespace, read-only source mount, 1.5 GiB memory |

Cached image pins are unchanged from the preceding wiring record. Only fixture HTTP
is published on host loopback 18876. Final PG storage was 761.2 MiB / 2 GiB (37%);
`capacity-monitor.txt` preserves samples, not a claimed measured peak.
`isolation-final.json` records exact pins and boundaries: no OOM, no restart.
The task API was stopped gracefully (`browser-api-stop.txt`, exit 0); the runner's
only remaining process was its original sleep (`runner-processes-final.txt`). The
two recheck containers remain running. No old container, volume or Vite was stopped,
reset or reused. Existing fixture schema lifecycle stayed inside this isolated DB.
Tmpfs is not durable-volume/restart or production capacity evidence.

## Exact checkpoint scope, limits and next ready

The checkpoint owns exactly these ten files:

- `apps/api/agent_platform_api/content/service.py`
- `apps/api/tests/content_browser_server.py`
- `apps/api/tests/test_content_http.py`
- `apps/web/src/data/content.ts`
- `apps/web/src/data/content.test.ts`
- `apps/web/src/features/KnowledgeWorkspace.tsx`
- `tools/frontend-s6-content-browser.cjs`
- `contracts/content-lifecycle.v1.md`
- `docs/tasks/S6-content-platform-wiring.md`
- `docs/tasks/S6-content-wiring-closure.md`

Before documentation finalization, all 51 current dirty-file hashes and the exact
path set matched the final verification snapshot; HEAD and empty staging matched.
Only this record changes during finalization. Reuse the completed implementation
checks above without claiming a rerun; run baseline validation after this doc edit,
review every staged diff and recheck protected hashes before/after local commit.
Checkpoint finalization evidence is separate under
`.local/contentclose-20261004/checkpoint-finalization-20261004/`; the checkpoint's
own Git object and final handoff supply the resulting commit ID without a self-reference.

Provider/model paused work, PROJECT_STATUS, reviews, Phase3 records and spikes stay
untouched and unstaged; no `.local` evidence or generated build output is committed.
No new unresolved source conflict was found. No parser/retrieval engine, real model,
Embedding/provider call, dependency/migration, DSH Core, Figma or permission default
change. Real SSO, human visual approval and persistent restart remain unverified.
RAGFlow v0.27.2 remains unadmitted; S6/S7/V1 and Gate A/B are not accepted here.
Next ready: coordinating thread reviews this scoped local checkpoint and outstanding
external gates. Stop after handoff; no next feature, push or PR.
