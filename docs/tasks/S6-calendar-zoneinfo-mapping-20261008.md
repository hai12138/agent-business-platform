# C5 Calendar — exact TZIF boundary mapping

TASK: repair the demonstrated historical precision defect with the existing Python
standard library, retaining mature interval enumeration and every qualification gate.
STATUS: **PASS_WITH_LIMITATIONS** for this bounded repair; full Calendar qualification
remains **FAIL / unadmitted** pending the independent artifact/operations gates.
BRANCH: `codex/s6-c5-runtime-20261008`; entry checkpoint `35c7a3e` after `091fd71`.

## Authority and preserved work

The coordinating task explicitly requested the narrow `ZoneInfo.from_file` continuation
after independently confirming the prior three P2 repairs. AGENTS, baseline README/SoT,
CONTEXT, historical protected PROJECT_STATUS, active C5/Calendar records, Product/Domain/
Architecture/Tech/Dependency/Execution/DoD, ADR 0006, approved CR001 and the V1/S6/S7 plans
govern this work. V1 execution-plan lines 29–34 already delegate ordinary technical
selection and in-scope implementation. A failed qualification still prohibits consumption;
an upstream modification, support reduction, risk exception or authority/PROD expansion
would need its exact separate decision. No such exception is made here.

The sole writer changes qualification tools, their negative tests and task records only.
No public contract, product composition, permission, migration, dependency lock, engine
configuration or upstream source changes. No browser, credentials, model call, sending,
push/PR, old-volume operation or RAGFlow replacement. S6 remains incomplete; S7 is not
started. Original protected work is checked against the retained snapshot: 41 paths,
42 original dirty records, nine archived originals, five locks and two backups.

## Implemented mapping and retained policy

`calendar_mature_qualification.py` now reads the exact TZIF bytes from the selected,
already hash-verified pytz wheel with CPython 3.12.7 `ZoneInfo.from_file`. The wheel is
still the retained data artifact; pytz no longer performs the opening-calendar timezone
arithmetic. Each exercised zone records its TZIF SHA-256. Missing/invalid sources fail;
there is no fallback to host TZPATH, `ZoneInfo(key)` cache or another snapshot.

For each naive real rule boundary, the adapter creates public fold=0/1 candidates,
converts them to UTC and checks the local wall-time round trip. One distinct valid UTC
instant is unique; two reject as ambiguous; none reject as nonexistent. The two raw UTC
candidates bound uncertainty only, never select a business instant. UTC deduplication
avoids same-zone datetime equality ignoring fold. Seconds and microseconds are retained.
This uses documented [ZoneInfo APIs](https://docs.python.org/3.12/library/zoneinfo.html)
and [PEP 495](https://peps.python.org/pep-0495/), exercised on the exact 3.12.7 image.

The existing mature parser/naive OPEN enumeration, adjacent-OPEN merging, disjoint UTC
windows, entry/departure uncertainty barriers, elapsed-UTC accumulation, forward/inverse
behavior and interval/time/resource limits are unchanged. Diagnostic dates remain
`[1970-01-01T00:00:00Z, 2038-01-01T00:00:00Z)`; this is neither a narrowed product
requirement nor a new product acceptance claim. Known UTC starts cannot bypass an
uncertain real boundary. Existing gap/fold and date assertions were not relaxed.

Six added behavior cases cover Monrovia opening, inverse closing, exact closing, its
44m30s historical gap and Dublin negative-DST fold/gap. Thirteen direct boundary cases
cover gap/fold first and last microseconds, the following unique instant, the historical
second offset, Lord Howe half-hour fold and Apia skipped date. Existing midnight,
half-hour-gap, artificial-boundary and inverse cases remain.

The Linux entry adds a narrow shared-process `timezone_mapping` case and
`snapshot_roundtrip`: both verified sites are evaluated old → new → old in one process
with the same zone key. The fixture bundle is synthetic, read-only and contains no
repository, user data or credentials. The broad audit read root in that replay is limited
to the two independently verified sites within this newly owned bundle.

## Actual bounded evidence

All paths below are in ignored `.local/s6-opening-linux-20261008/`.
No wheel/image download or full qualification/stress sweep was performed. Exactly four
new named containers reused the existing exact images, each with no network, read-only
filesystem/mount, non-root user, no capabilities, 256 MiB/no-swap, one CPU, 32 PID,
two-second CPU, three-second wall and 64 KiB received-output limits. Every run confirmed
its owned container stopped. Existing resources and raw failures are retained.
Final read-only inspection confirms all prior 118 plus these four containers remain
present and stopped: `zoneinfo-resources-final.json`. No volumes were created or deleted.

| Run | Result | Evidence |
| --- | --- | --- |
| Native ARM narrow mapping | 6/6 behavior + 13/13 boundaries; 0.892s | `linux-arm64-80096722/result.json` |
| Native ARM related matrix | 79/79 cases + 13/13 boundaries; 1.036s | `linux-arm64-72a816db/result.json` |
| AMD emulated on this ARM Mac | 79/79 cases + 13/13 boundaries; 1.458s | `linux-amd64-5a1e2804/result.json` |
| Native ARM same-process snapshot replay | old/new/old expected due 14:00Z / 13:00Z / 14:00Z; 1.731s | `linux-arm64-c0e40682/result.json` |

The 79 cases include the four retained `pytz_*` public-API comparison diagnostics and
the original guards; they are not 79 new ZoneInfo arithmetic cases. The 13 boundary
checks are additional. The Monrovia expected due remains `1972-01-06T10:14:30Z`; exact
closing is `10:44:30Z`. The earlier pytz FAIL at `linux-arm64-b9a3608d/result.json`
remains unchanged. Its direct ZoneInfo check now shares the mapping implementation;
independent precision evidence is the fixed TZIF offset −2670 seconds and the unchanged
explicit expected instants, not two allegedly independent timezone engines.

All four reports bind these exact sources:

| Source | SHA-256 |
| --- | --- |
| mature qualification | `54c94701bcf5b2356555cee1e3132e996174a4d351495febe80e579292838eab` |
| Linux entry | `9850881e49d46859157670505a10eae61a41f22867b2ee75cf519f6490bf1e7c` |
| qualification-only profile | `10f298ca9b6b744110b86e5a475c400111253cb668d66f945fa779c2d7bba1ea` |

Related source/lifecycle/negative tests: **62 PASS**, including ten new source-key,
symlink and no-host-fallback negatives. XML:
`.local/s6-c5-runtime-20261008/opening-zoneinfo-guards.xml`.
Focused Ruff/strict mypy and baseline validation pass; retained logs use the
`opening-zoneinfo-` prefix in the same C5 evidence directory. Independent read-only review of the two exact Python
source hashes found no confirmed P0/P1/P2; it did not run candidates or claim full
qualification. Previous kernel containment/CPU/memory/EOF/output evidence is retained,
not relabelled as rerun. The initial local Docker socket attempt was sandbox-denied;
the authorized execution used the same entry and isolation after tool approval.

## Remaining gates and next ready

This closes the demonstrated pytz precision defect within the retained diagnostic
matrix. It does not establish complete artifact provenance, transitive license delivery,
security applicability, native AMD performance, operations ownership/mirroring or the
governed positive Calendar issuer. Those are tracked in the
[Linux decision packet](S6-calendar-linux-decision-packet-20261008.md).
No v5 freeze/activation, occurrence, SLA dispatch or notification execution was admitted.
Ordinary gate-closing work continues under existing authority; no blanket reapproval of
technical selection is required. New exceptions still require their concrete decision.

No unrelated backend/PG/migration/UI/browser regression is claimed for these tool-only
changes. Stop this bounded repair after review, local checkpoint and preservation checks;
do not silently promote the dependency or start S7.
