# C5 mature Calendar candidate — isolated qualification

TASK: evaluate a fixed calculation component behind the approved Calendar boundary.
STATUS: FAIL; required behavior failed. No component is qualified/promoted or consumed
by product code. This is a failed candidate, not a failure of the existing API suite.
BRANCH: `codex/s6-c5-runtime-20261008`; entry `fee9681`.

## Authority and boundary

Human continuation requests mature-component Calendar diagnosis and independent C5 work.
The formal [V1 plan](V1-reuse-first-execution-plan.md), current delegated R07 technical
selection authority and CR-S6-C5-001 allow investigation with exact artifacts.
The plan explicitly says: “Isolated qualification may evaluate an unpromoted exact
artifact only with recorded ownership, provenance and resource/safety boundaries;
it cannot count as production consumption.” This is qualification, not a new production
dependency approval or a Calendar positive issuer. No ordinary technical choice is
sent for repeated approval. Dependency promotion/product consumption remain governed.

Owner is the current sole implementation writer. Use only new ignored candidate
directories, native approved Python 3.12.7 and synthetic rules/dates. Download public
official PyPI wheels by exact hash; verify before extraction. Reject path traversal,
links, executable artifacts and startup `.pth` files; inspect source/license/metadata
before any candidate import. No package build hooks or dependency resolution. Run
offline with explicit candidate import directory, isolated Python and a minimal
environment, without escalation/network, real credentials, provider calls or files
from the repository/user. Existing API environment/locks and old resources stay intact.

## Exact evaluation snapshot

Official PyPI JSON and artifact identities were retained under ignored
`.local/s6-c5-runtime-20261008/calendar-packet/`; the first two come from the earlier
official C5 research. These are observed qualification targets, never invented pins.

| Wheel / version | SHA-256 |
| --- | --- |
| businesstimedelta 1.0.1 | `3c90ecfc1e11c3493fd3dfebb0b35e998f29d45ea3ad54cbec5dc2c78ebc70d5` |
| holidays 0.105 | `7fbd87770f1128eb24514fbb4c3ec6afa1c72d65c346713dbc13c2d0297df481` |
| pytz 2026.5 | `e658af3757f9e26a9d25dd2aff38335acd92bc9104f890a894b2c1ba28311b03` |
| python-dateutil 2.9.0.post0 | `a8b2bc7bffae282281c8140a97d3aa9c14da0b136dfe83f850eea9a5f7470427` |
| six 1.17.0 | `4721f391ed90541fddacab5acf947aa0d3dc7d27b2e1e8eda2be8970586c3274` |

Direct `businesstimedelta` dependencies are unbounded upstream; evaluation explicitly
fixes them above. Holidays requires python-dateutil >=2.9.0.post0,<3; dateutil requires
six >=1.5. No additional dependency or optional extra is installed. Empty PyPI reported
vulnerability lists are metadata observations, not vulnerability qualification.
BusinessTimeDelta's 2019 release and legacy pytz dependency remain maintenance risks.

## Existing acceptance, not a reduced matrix

Evaluate through the component's public API only: weekday working hours, holiday and
non-working dates, overnight/alternate schedules, historical timezone/rule identity,
forward calculation and inverse/deterministic replay, spring gap and autumn fold with
explicit policy, negative/malformed/huge bounded inputs and termination. Derive expected
UTC outcomes from fixed synthetic fixtures, never candidate output. Include a
transition-day working interval so weekdays alone cannot hide DST arithmetic failures.

No handwritten calculation/scheduler/cron parser or upstream patch may repair a failing
candidate. A failure retains exact input/output and blocks that supported path. A passing
behavior suite would still need source/license/SBOM/security/operations ownership and
explicit dependency promotion; it would not qualify the full platform C5 runtime.
Flowable public `timeDate` remains the proposed execution seam for a future qualified
Calendar-produced UTC instant. No engine image/configuration/DB change is required.

## Stop and handoff

Stop this candidate for a behavior/security/license/provenance failure; do not import it
into the application, change manifests/locks or start the dependent Runtime. Report raw
evidence and the minimum remaining decision. Preserve all protected 41/42/9/5/2 groups,
old/new volumes and failure records. No push/PR, model/channel sending or S7 activity.

## Actual outcome — 2026-10-08

The exact five-wheel set ran offline through public APIs on native Python 3.12.7.
Eleven behavior specimens produced **5 PASS / 6 FAIL**. The original result and all
inputs/expected/actual values remain in ignored `calendar-packet/behavior-result.json`.
A second fresh source-verified copy reproduced the same 5/6 result in
`calendar-packet-source-verified/behavior-result.json`; no prior source/evidence was
deleted or rewritten. Both snapshots report pytz timezone data `2026e`.

| Specimen | Expected / actual | Result |
| --- | --- | --- |
| Weekday; spring and autumn weekend transition | Exact independently fixed UTC instants | 3 PASS |
| Forward/inverse weekday; deterministic repeat | Expected UTC and identical repeat output | 2 PASS |
| Finite holiday set `[2026-10-09]` | Oct 8 16:00 UTC + 2 working hours → Oct 12 10:00 UTC; `TypeError: combine() argument 1 must be datetime.date, not None` | FAIL |
| Empty immutable holiday set | Oct 8 16:00 UTC + 2 working hours → Oct 9 10:00 UTC; same TypeError | FAIL |
| Spring transition working interval, reject policy | `2027-03-14` New York 02:30 is nonexistent; API silently returns `02:30-05:00` | FAIL |
| Autumn transition working interval, reject policy | `2027-11-07` New York 01:30 is ambiguous; API silently selects `01:30-05:00` | FAIL |
| Overnight 22:00–06:00, forward | Oct 9 01:00 UTC + 2 working hours → same day 03:00; actual Oct 10 00:00 | FAIL |
| Overnight inverse | Oct 9 03:00 UTC − 2 working hours → same day 01:00; `OverflowError: date value out of range` | FAIL |

Each specimen has a three-second child-process limit. An OverflowError is a failed
calculation, not acceptable termination. Reject is the explicit policy exercised by
these DST specimens; this does not claim that every conceivable alternative policy is
unsupported. No alternate policy was implemented or silently accepted. The declared
full matrix remains required; malformed/huge input, complete historical coverage,
operations and security/license promotion gates did not run after these hard failures.
No sentinel holiday, handwritten overnight/DST correction, upstream fork or assertion
relaxation was applied.

Before candidate import the harness verifies wheel hashes, every extracted source byte,
the exact file inventory and owned directory. Unknown source, symlink, traversal,
startup `.pth` and unverified bytecode reject. Children use `-I -B`, a minimal
environment, exact source origins and offline sandbox execution. Nine synthetic guard
tests pass without importing any candidate. The snapshot is never installed into the
application environment or a product lock. A read-only AST import scan found no
network/process imports in BusinessTimeDelta/holidays/pytz; unused dateutil modules
contain subprocess/ctypes imports. This observation is not a complete security audit.
Metadata license review does not replace complete license/SBOM/maintenance qualification.

The public-REST engine diagnosis and exact additional architecture decision are in
[Calendar compatibility packet](CR-S6-C5-002-calendar-adapter-qualification.md).
Required Calendar remains BLOCKED; the dependent C5 runtime is not accepted.

## Independent review clarification and public DST policy verification

The two original gap/fold failures exercise `WorkDayRule`'s default `localize`, not all
public timezone policy APIs. Four additional specimens now call fixed pytz 2026.5
`localize(is_dst=None/True/False)` explicitly: gap reject, fold reject, first fold and
second fold all PASS with data `2026e`; the latter instants are independently expected
`2027-11-07T05:30:00Z` and `06:30:00Z`. This provides a supported public thin policy seam,
without writing DST rules or altering default WorkDayRule. It cannot repair the confirmed
finite/empty-holiday TypeError or overnight arithmetic/inverse failures. Those failures
remain required and unchanged; no broad Python impossibility claim follows.

A new byte-verified offline directory preserves both previous snapshots and reruns
the entire unchanged 11-case matrix plus these four diagnosis cases: **15 total, 9 PASS /
6 FAIL, overall FAIL**. Evidence:
`.local/s6-c5-runtime-20261008/calendar-packet-public-dst-policy/behavior-result.json`,
SHA-256 `735857161d05231ee3f4b9aaa53f777dd17480530cf44430166421a324a1e333`.
No product consumption, positive issuer, dependency/lock change or candidate patch.
Ruby is research only and not currently recommended for approval; frozen-stack public
combinations remain eligible for ordinary isolated research and the original full matrix.
