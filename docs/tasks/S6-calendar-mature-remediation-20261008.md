# C5 Calendar — three P2 qualification corrections

This historical repair was subsequently found incomplete. The
[UTC-boundary follow-up](S6-calendar-utc-boundary-remediation-20261008.md) closes the
three remaining findings with new source-bound evidence and retains the newly
demonstrated pytz precision defect. Do not treat this record's earlier PASS as full qualification.

TASK: correct the parent's independent review findings against `0f85497`, then continue
the exact opening/pytz candidate qualification. STATUS: **PASS_WITH_LIMITATIONS**;
full Calendar/dependency promotion remains BLOCKED. Branch: `codex/s6-c5-runtime-20261008`.

The parent explicitly authorized these three repairs in the ongoing sole-writer task.
Existing R07 isolated-research authority and CR-S6-C5-001 apply; no product Calendar
policy, dependency promotion, positive issuer, frozen image/config, API/schema, grants,
external channel/model call or S7 is authorized. Protect the original 41/42 paths,
nine archives, five locks and two backups; preserve all prior evidence including 30 PASS.
The new qualification entry is recorded separately; its unpromoted Linux profile does
not replace any production pin.

## Corrected boundaries

1. Reverse duration previously enumerated a whole historical 370-day window before
   satisfying the request. CLOSED intervals could exhaust the unchanged 1000 bound,
   and irrelevant historical DST boundaries could reject an otherwise valid result.
   Enumeration now requests one local day at a time, newest first for inverse,
   advancing only while duration remains. Intervals are bounded before storage; the
   total 1000 count includes CLOSED and is not raised. Library alone parses rules and
   supplies intervals. Actual inverse split-shift returns 11:00 from 14:30 minus 150
   working minutes; a same-day request is unaffected by an unrelated historical gap.
2. `opening_due` uniformly validates positive finite integer minutes and an aware UTC
   start. Both start and calculated due must be within the diagnostic window
   `[1970-01-01, 2038-01-01)`. Forward/inverse traversal crossing it rejects; an in-range
   closing result remains accepted. This is explicit qualification admission, not a
   newly approved product date restriction or proof of post-2037 pytz correctness.
   Negative/huge inputs now call the same actual due function; no test-only rejection.
3. Python audit now denies remove/rename/mkdir/chmod/chown/link/symlink/rmdir/truncate
   events as well as write opens, process, network and ctypes calls. Actual negative
   probes were extended. It still is not native syscall containment. `ru_maxrss` is
   converted from KiB on Linux and retains byte units on Darwin. The independent
   Linux entry uses read-only synthetic-only mounts, nonroot/cap-drop/no-new-privileges,
   no routed network and kernel memory/CPU/PID limits. Output is bounded while receiving,
   rather than truncated after an unbounded capture. Named containers are retained.

The platform seam owns **localization, clipping, UTC accumulation, forward/inverse
deduction and boundary selection to produce a due instant**. Opening-hours does not
directly provide that complete operation. No weekday/holiday/DST parser or scheduler is
implemented here, but this arithmetic mapping is a real platform maintenance/test
responsibility. UTC elapsed versus wall-clock duration, Calendar-date holiday clipping
and gap/fold policy remain explicit CR002 product decisions; candidate tests cannot
approve them. The earlier phrase "only clips/sums" must not imply complete library ownership.

## Actual verification

- **14 targeted Mac cases PASS**, including the six new inverse/date cases, actual
  negative/huge uniform-entry cases, mutation audit and affected old inverse/overnight/
  finite-holiday/gap/fold boundaries. No full backend/frontend or pandas rerun.
  `.local/s6-opening-linux-20261008/mac-remediation.json` retains exact commands/results.
- **33 offline guards PASS**: prior 24 plus nine actual uniform-entry duration/date
  refusal cases, with no candidate import. Ruff/strict mypy PASS. Exact commands/XML:
  `.local/s6-c5-runtime-20261008/opening-remediation-*`.
- Initial native Linux ARM matrix **46 PASS**: 36 behavior/policy/audit cases, six
  kernel/resource probes, package inventory and three fixed-data replay cases.
  `.local/s6-opening-linux-20261008/linux-arm64-21232952/result.json`.
  cgroup memory 256 MiB/no swap, one CPU, 32 PID, 2 CPU seconds; allocation OOM killed,
  CPU killed independently of OOM, fork exhausted, read-only mutations/egress denied,
  three-second wall killed the owned container, and 64 KiB output reception stopped.
  These close the tested isolation profile, not the entire native security gate.
- New helper's initial archive preparation failed due to relative/absolute comparison;
  corrected before candidate import. Strict mypy caught selector/action/bool/import
  annotations; corrected without adding type packages. Original failures remain.
- Public OSV source-envelope queries and exact source/license inspection found unclosed
  native license/security/build-provenance obligations. They are not waived by behavior
  or sandbox PASS. AMD remains explicitly emulated, not native performance evidence.

## Handoff

Stage only owned P2 source/tests and these linked task/CR corrections; inspect the full
staged diff and make a local checkpoint. Original protection hashes must remain equal.
There is no P0 conflict or protected overlap. The current source/pins/results are in
[qualification record](S6-calendar-mature-selection-20261008.md); the broader Linux,
SBOM/license/security and formal CR packet continues in the same authorized task.
No full Calendar/C5, product date-policy approval, positive issuer or S7 claim.
