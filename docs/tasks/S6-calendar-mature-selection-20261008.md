# C5 Calendar — two bounded mature-component qualifications

TASK: select and execute the strongest two public-API candidates in the existing
Python runtime boundary. STATUS: PAUSED_FOR_REVIEW_REMEDIATION. Branch: `codex/s6-c5-runtime-20261008`;
entry: `b712e9dbb01ba9ef5a44122f6f97ba43564fa733`.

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
   holiday, break and overnight rules. Inspect the fixed source before import to
   determine whether a bounded interval-to-working-duration mapping is a thin seam.
   It has a native prebuilt Mac ARM wheel; no Rust build/toolchain is invoked.
   This is an unpromoted native dependency, not an already approved product component.
2. [pandas 3.0.6 CustomBusinessHour](https://pandas.pydata.org/docs/reference/api/pandas.tseries.offsets.CustomBusinessHour.html):
   mature public working-hour offset with weekmask, explicit holidays, breaks and
   overnight support. Its documented integer-hour and closing-boundary semantics
   may fail Calendar requirements. Do not repair them with a custom minute engine.

Official PyPI metadata fixes NumPy 2.5.3 for the pandas specimen, dateutil
2.9.0.post0/six 1.17.0 from the previous byte-verified snapshot, pytz 2026.5 for
explicit local-time policy probes and tzdata 2026.5 for isolated ZoneInfo data.
Record exact official wheel/source hashes and native ABI after acquisition. No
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
synthetic inputs, minimal environment, no inherited credentials/DSN, no network,
three-second wall deadline and recorded resource/output bounds. No upstream patch,
handwritten weekday/holiday/DST algorithm, scheduler or weaker assertion is permitted.
Keep fixed tzdata independent of the machine database. Passing a behavioral subset
does not satisfy provenance/license/SBOM/security/ARM+AMD/operations/promotion gates.

Finish with actual evidence for both candidates and the smallest supported option or
precise unsupported public-API boundary. Calendar-dependent freeze/activation/dispatch
remain blocked until all required gates pass. Do not start S7 or a third candidate.

## Retained progress

Official metadata for all four newly screened distributions is retained in the new
ignored directory. No candidate wheel/source has been downloaded or imported yet.
The parent then prioritized two P2 authoring review findings; this sole writer paused
qualification to implement the [repair](S6-v5-review-remediation-20261008.md).
This is a recorded selection/plan, not completed candidate behavior or promotion.
Resume the two fixed candidates after the repair handoff; do not duplicate writers.
