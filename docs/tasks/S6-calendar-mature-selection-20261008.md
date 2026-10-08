# C5 Calendar — two bounded mature-component qualifications

TASK: select and execute two bounded public-API Calendar specimens in the existing
Python runtime boundary. STATUS: **PASS_WITH_LIMITATIONS for this bounded evaluation;
full Calendar qualification BLOCKED**. Branch: `codex/s6-c5-runtime-20261008`;
implementation base: `69b0b34ac5504e41af06a0da7fe083ff05c8f08e`.

The `0f85497` behavior report below is retained historical evidence. The parent then
identified three P2 boundaries; [targeted repairs](S6-calendar-mature-remediation-20261008.md)
correct inverse traversal, date admission and mutation/resource claims. Broader isolated
Linux/native closure qualification continues by explicit instruction; no third candidate.

## Authority and scope

The human continuation and parent delegation authorize actual bounded Calendar
qualification after independent v5 draft authoring. The formal
[V1 R07 plan](V1-reuse-first-execution-plan.md),
[S6 implementation](S6-complete-delivery-plan.md),
[C5 approved CR](CR-S6-C5-001-generic-runtime-closure.md), frozen Tech Stack and
Dependency Baseline govern this work. Exact unpromoted artifacts may be evaluated
in isolation; this does not authorize production consumption or dependency promotion.
Read-only screening is limited to selecting the following two candidates; run both,
retain raw failures and stop this selection after their bounded matrices.

The sole implementation writer owns this qualification. The delivered v5 checkpoint is
the base, with only the later explicitly requested P2 remediation allowed to amend its
implementation in a new commit. The 42 existing dirty files, 41 historical protected paths, nine archives, five locks
and two backups stay protected. Entry hashes are in the new ignored
`.local/s6-calendar-mature-20261008/start.json`. No existing candidate evidence, resource
or volume is overwritten. No product install, lock/manifest change, positive issuer,
engine change, API/schema/UI change, grants, external notification or model call.

## Selected exact public components

1. [opening-hours-py 2.1.4](https://pypi.org/project/opening-hours-py/2.1.4/): Python
   binding to opening-hours-rs. Public interval enumeration owns weekday, explicit
   holiday, break and overnight rules. Fixed source was inspected before import;
   interval-to-working-duration mapping below is a diagnostic thin seam.
   It has a native prebuilt Mac ARM wheel; no Rust build/toolchain is invoked.
   This is an unpromoted native dependency, not an already approved product component.
2. [pandas 3.0.6 CustomBusinessHour](https://pandas.pydata.org/docs/reference/api/pandas.tseries.offsets.CustomBusinessHour.html):
   mature public working-hour offset with weekmask, explicit holidays, breaks and
   overnight support. Its documented integer-hour and closing-boundary semantics
   may fail Calendar requirements. Do not repair them with a custom minute engine.

Official PyPI metadata fixes NumPy 2.5.3 for the pandas specimen, dateutil
2.9.0.post0/six 1.17.0 from the previous byte-verified snapshot, pytz 2026.5 for
explicit local-time policy probes and tzdata 2026.5 for isolated ZoneInfo data.
Exact official wheel/source hashes and native ABI are recorded below. No
optional extras, automatic dependency solver or build hook is used. Artifact hashes,
source/license inspection and exact extracted inventory precede every candidate import.

## Matrix and stop condition

Keep the original eleven independently expected cases: weekday, spring/autumn
weekend, finite/empty holidays, gap/fold reject, overnight, forward/inverse and repeat.
Add arbitrary working minutes, lunch break, exact closing boundary, transition-day
intervals, immutable historical replay, invalid/huge inputs and bounded termination.
Separate raw library behavior from policy seams. Four existing public pytz policies
remain diagnostic evidence; they cannot make a failing calculation component qualified.

Each specimen runs in isolated Python with only explicit verified candidate files,
synthetic inputs, minimal environment, no inherited credentials/DSN, Python audit
denial of network/process/write calls, a three-second wall deadline and recorded
resource/output bounds. This is not a kernel/native security qualification. No upstream patch,
handwritten weekday/holiday/DST algorithm, scheduler or weaker assertion is permitted.
Keep fixed tzdata independent of the machine database. Passing a behavioral subset
does not satisfy provenance/license/SBOM/security/ARM+AMD/operations/promotion gates.

Finish with actual evidence for both candidates and the smallest supported option or
precise unsupported public-API boundary. Calendar-dependent freeze/activation/dispatch
remain blocked until all required gates pass. Do not start S7 or a third candidate.

## Exact acquired artifacts and source

Official anonymous PyPI metadata and files.pythonhosted.org artifacts were acquired
under this task's new ignored directory. Host allowlist, no proxy/credential forwarding,
exact SHA-256, safe archive extraction and full extracted inventory checks precede import.
The previous three pure Python wheels were copied only after byte verification. No pip
resolver, package build hook, source build or product installation was executed.

| Official artifact | SHA-256 |
| --- | --- |
| opening_hours_py-2.1.4-cp310-abi3-macosx_11_0_arm64.whl | `619ef56dfeb7dc6c535f77ba80e3e1e8556b5f47cbc7bd49c3c97c92df2146e9` |
| opening_hours_py-2.1.4.tar.gz | `d81e43909b89aaaa8a946024540bbae523d028be5e81f789b88216e1ce44117a` |
| pandas-3.0.6-cp312-cp312-macosx_11_0_arm64.whl | `9dab635a549e58a053c7b0fa054dc0bd7be22f0ed9a720f4a85d5fb993276172` |
| pandas-3.0.6.tar.gz | `66b07ef7315a31bfe1089cd3d71a7de781c9dca986762d0b4fe7c0ef17465d10` |
| numpy-2.5.3-cp312-cp312-macosx_11_0_arm64.whl | `f59a878c33d6b88122d80d239bb3b845d58708750b0cb06a09aebb9b18ec696c` |
| numpy-2.5.3.tar.gz | `df2d5874ff183595a4ba404edd04f6bd9b5505c1d7708573f6a6c17489a67563` |
| tzdata-2026.5-py2.py3-none-any.whl | `b683bd1b6659ddcd810ff02ad09ba821d4bf1065072805063eb35c49617905ac` |
| tzdata-2026.5.tar.gz | `8cc73c0a0bfca7dbfa59235d60b2eff82231dee33f53d206db1acd9173cfc0a7` |
| pytz-2026.5-py2.py3-none-any.whl | `e658af3757f9e26a9d25dd2aff38335acd92bc9104f890a894b2c1ba28311b03` |
| python_dateutil-2.9.0.post0-py2.py3-none-any.whl | `a8b2bc7bffae282281c8140a97d3aa9c14da0b136dfe83f850eea9a5f7470427` |
| six-1.17.0-py2.py3-none-any.whl | `4721f391ed90541fddacab5acf947aa0d3dc7d27b2e1e8eda2be8970586c3274` |

Mac ARM Mach-O was checked, using the approved native Python 3.12.7. The opening wheel
contains one native binary; pandas/NumPy contain 68. Fixed-source public APIs are in
opening-hours-py `src/lib.rs` / `opening_hours.pyi`, opening-hours
`src/localization/localize.rs`, and pandas `pandas/_libs/tslibs/offsets.pyx`.
No private pandas import, native patch or upstream fork bypassed initialization.

Source review retains 11 artifact records, 33 source LICENSE/NOTICE file hashes, every
native-file hash and 223 Cargo.lock package records. Cargo.lock includes development,
build and optional packages; it is **not a runtime SBOM**. Observed direct license
material includes opening MIT OR Apache-2.0, pandas BSD-3-Clause, pytz MIT, dateutil's
dual license, six MIT and tzdata Apache/IANA data notices. NumPy includes multiple
vendored licenses. This inventory is not complete native/transitive license clearance,
vulnerability analysis, reproducible-build proof or approved mirror/operations ownership.
Evidence: `.local/s6-calendar-mature-20261008/source-review.json`, SHA-256
`ce212e1c953b17197260cff91e668e692f7edf6b1e8bcf8259fff35199cf3c7f`.

## Actual behavior and bounded termination

| Specimen | Actual result | Meaning |
| --- | --- | --- |
| opening public naive intervals + explicit pytz policy | **30 PASS / 0 FAIL / 0 BLOCKED** | Original eleven plus nineteen bounded behavior/policy/guard cases; behavioral matrix complete, full qualification false |
| opening native timezone gap/fold diagnostics | **0 PASS / 2 FAIL**, retained separately | Native path does not implement the required explicit rejection; not selected for composition |
| pandas public CustomBusinessHour | **0 PASS / 1 startup FAIL / 29 BLOCKED** | Import exceeded the unchanged three-second wall deadline; arithmetic matrix was not executed |

Opening's original eleven cover working days, spring/autumn weekends, finite and empty
holiday snapshots, gap/fold rejection, overnight work, forward/inverse and repeat.
Additional cases cover exact closing, arbitrary 30 working minutes, lunch and split shifts,
transition-day intervals, historical 2024 under the same fixed timezone data, three known
UTC fold starts/inverse, invalid rule/duration, huge duration, closed bounded horizon,
four public pytz policies and Python isolation guards. Expected UTC values are independent
fixture assertions. Original assertions were not lowered. Negative/huge duration cases
prove the diagnostic wrapper's input bound, not arbitrary native-input robustness.

The library alone parses the exact fixture rules and enumerates OPEN intervals, with no
coordinates/country/automatic timezone or implicit current time. The seam requests whole
local days, calls `pytz.localize(is_dst=None)` on library interval boundaries, clips known
UTC starts and sums elapsed UTC durations within those intervals. It does not implement
weekday/holiday/DST rules, cron, recurrence or scheduling. Known UTC fold instants remain
distinct and are not mistaken for ambiguous wall-time input. Enumeration is bounded to
370 days and 1000 public intervals; exhaustion fails closed. The elapsed-UTC basis is
diagnostic evidence, **not an approved final Calendar duration policy or product adapter**.
Fresh child processes replayed all unchanged case inputs/outputs identically.

Responsibility clarification after review: this platform seam performs localization,
clipping, cumulative working-duration deduction and forward/inverse boundary selection.
The library supplies rules/intervals, not the complete duration-to-due operation. The
qualified diagnostic admission now rejects outside `[1970-01-01, 2038-01-01)`; the 30-case
report did not test or approve that range or the three later repairs. The actual new
evidence is linked above; post-2037 correctness is not claimed.

The rejected raw timezone path advances the spring 02:30 gap to `07:00:00Z` and chooses
`06:30:00Z` for the autumn 01:30 fold. Fixed source uses chrono-tz 0.10.4 from Cargo.lock;
passing a ZoneInfo object does not force use of that object's TZIF rules. Its embedded
IANA version was not verified and is not labeled 2026e. The selected naive path instead
uses the exact pytz 2026.5 artifact, which reports 2026e; the fixed tzdata fixture is used
for separate ZoneInfo/raw diagnostics without machine TZPATH fallback.

Generated opening documentation names SyntaxError, whereas fixed source exports and
raises **ParserError**. The new invalid-rule fixture was corrected to that actual public
exception and checks public `validate(...)` returns false. Its initial failed run remains;
none of the original eleven assertions changed. This docs/source discrepancy is recorded,
not hidden behind a broader exception match.

Pandas failed during normal public initialization through `_typing` and NumPy.random.
Two-second traceback and the three-second timeout are retained. Fixed source requires
integer CustomBusinessHour counts and advances at a closing boundary; there is no public
CustomBusinessMinute in this source. These are source constraints, **not observed arithmetic
test failures**. No private import, handwritten minute engine or third candidate followed.

Final opening evidence:
`.local/s6-calendar-mature-20261008/opening-bounded/run-53588906/behavior-result.json`;
SHA-256 `3e9fa5f1a54c50bdb7c4f6ed30da296b2527eaa699c7011408f7ae3236592b61`.
Slowest case 0.367 s; largest self-reported post-run RSS 76,070,912 bytes.
Final pandas evidence:
`.local/s6-calendar-mature-20261008/pandas-bounded/run-44a0841e/behavior-result.json`;
SHA-256 `e51d3464a58f9819c5caa7ffefc58c661c28e8b48c8587739ce3f625c7f1f45d`.
Timeout wall measurement 3.011 s. Per-case stdout/stderr, earlier failed resource-policy
runs, the expanded replay and `.local/s6-calendar-mature-20261008/handoff-evidence.json`
remain retained. No timeout or blocked case is counted as a behavior pass.

## Resource and safety limits honestly observed

Child command uses `-I -S -B`, only the verified site and approved Python base, synthetic
closed inputs, stdin DEVNULL, four non-secret environment values and no application DSN.
Two-second CPU and 64 KiB file-output limits plus the three-second parent wall timeout
are applied. Python audit hooks reject external-file, network, child-process and write
attempts; all four explicit negative probes passed before external contents were read.
Source and native bytes are reverified before import; changed/extra files, links, startup
hooks, traversal and bytecode reject. No browser/CUA or real channel/model call was used
in this Calendar slice.

**Hard memory/native syscall containment did not pass.** Nested sandbox-exec was denied
by the existing platform sandbox; Darwin address/data/RSS rlimit setters were unavailable,
and own-PID ps inspection was denied. The final harness uses the existing execution
sandbox and Python audit, with post-run ru_maxrss observation against 256 MiB. This is
neither a hard memory cap nor continuous monitoring. Native syscalls can bypass Python
audit. Original failures remain; no broader sandbox privilege was requested to import
candidates. Small fixed fixtures alone do not close native security/resource qualification.

## Validation, handoff and next ready

Delivered source: `services/workflow-adapter/calendar_mature_qualification.py` and
`test_calendar_mature_qualification.py`. **24 source-guard tests PASS**: fifteen new and
nine original, without importing candidates. Focused Ruff, strict mypy, baseline validator
and workflow boundary/negative checks PASS; exact commands/results are under ignored
`.local/s6-c5-runtime-20261008/calendar-mature-*`. No production source/schema changed,
so prior PG/0058 migration/backup/restore and v5 frontend/regression evidence is retained
without redundant long reruns. Browser/human visual acceptance remains unrun.

The prior two P2 authoring findings are closed by the parent's independent Astra
re-review of `69b0b34`; see [review record](S6-v5-review-remediation-20261008.md).
This checkpoint does not repeat or alter that repair. Explicit owned paths are staged and
the full staged diff inspected before a local checkpoint; generated artifacts stay ignored.
All 41 protected / 42 original dirty / nine archives / five locks / two historical backups
must match at handoff. No protected overlap, source conflict, dependency promotion, grants,
old-volume deletion/conversion, push/PR or full C5/S6 acceptance. RAGFlow remains AMD candidate.

**Next ready:** finish qualification of opening-hours-py 2.1.4 + pytz 2026.5 through the
existing R07 gates. This is the smallest behavior-supported pair in the selected Python
boundary: no Ruby process or pandas/NumPy is needed for naive enumeration and explicit
localization. The compiled Rust artifact is still a new unpromoted dependency. Required
remaining work includes exact target Linux ARM+AMD artifact/profile provenance, full native
SBOM/license/security review, hard resource containment, operations/mirror ownership,
immutable historical/future timezone-version replay and the complete approved policy/input
matrix. These are remaining qualification gates, not reasons to reapprove ordinary research.

Only after full qualification, exact dependency promotion and a governed issuer can the
approved platform adapter consume results. Then the pending v5 freeze/activation, trusted
plan/event, occurrence, SLA due/cancellation and local intent closure can be implemented
and tested against the unchanged public Flowable timeDate boundary. No positive issuer,
activation or partial promotion was fabricated. [CR-S6-C5-002](CR-S6-C5-002-calendar-adapter-qualification.md)
remains DECISION_NOT_READY. This two-candidate evaluation is complete; stop the bounded
selection, retain the gate and do not start a third candidate or S7.
