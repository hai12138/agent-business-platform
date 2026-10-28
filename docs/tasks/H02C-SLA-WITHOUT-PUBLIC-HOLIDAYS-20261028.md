# H02C — first SLA does not use public holidays

TASK: H02C. On 2026-10-28 Human answered the two plain questions: public
holidays are not required, and Human confirms the internal-use scope.

STATUS: **PASS_WITH_LIMITATIONS** for this decision record only. The calendar
candidate stays unpromoted. SLA is not installed or enabled. H02 remains
incomplete.

## Decisions

1. The first SLA does not move a due instant for a public holiday. It uses an
   explicit timezone and a stated working-time window, such as Monday to Friday
   09:00–18:00. The embedded Nager holiday list is outside this first SLA. Its
   license stays undecided and is not accepted. A later holiday-aware SLA is a
   separate decision; this record does not remove that later V1 need.
2. Human, as the responsible person, confirms the internal-use scope recorded
   at `eb0ed1a`: the platform runs inside the organization; a business and a
   published Agent may use a calculated time; the raw country-grid and
   timezone-boundary files stay on the organization's servers. Continuing with
   the current candidate assumes the using organization is not CSDN or one of
   its affiliates. This confirmation does not appoint a qualification issuer
   for the current wheel and accepts no license exception.

## What remains closed

No component is replaced or installed. The official Linux wheels remain
unpromoted and cannot be loaded into the macOS TEST API process. Security
advisory classification and the UNIC 0.9.0 maintenance disposition stay open.
No security exception is granted. SLA runtime is not implemented, and the live
TEST environment was not changed.
