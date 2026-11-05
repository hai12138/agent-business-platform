# Current-local Calendar v1

Authority: the approved ordered local-system plan, L05 continuation on 2026-11-05. This is
current-local functional implementation, not retrospective promotion of the candidate or closure
of historical dependency findings. No new engine service, scheduler parser or business-specific
calendar is introduced. Existing plugin governance and exact Business bindings remain authoritative.

## Configuration and adapter

An optional `calendar` field extends a Calendar Manifest configuration. It is omitted entirely
when absent so all existing manifests retain their wire representation and digests. The field is
allowed only with mechanism `calendar` and timer `working_time`. The closed profile contains
`profile: opening-hours-working-time.v1`, `timezone`, `weekly` working intervals and `exceptions`.
Each weekly interval declares ISO weekday 1–7 and minute-of-day start/end; end<=start means the
following day (equal endpoints mean 24 hours). A dated exception (1970–2037) replaces the whole local day, including incoming overnight spill;
an empty interval set closes it. Overnight work continues into the next day unless that day has
its own explicit override. Typed spans are rendered as local-day ranges so the library's later-rule
precedence cannot discard an adjacent overnight shift. Dates and duplicate/overlapping weekly intervals reject. No
automatically inferred country, holiday, geography, host timezone, script or secret exists.

The adapter uses retained opening-hours-py 2.1.4 public OPEN interval enumeration and exact pytz
2026.5 TZIF bytes via stdlib ZoneInfo.from_file. Input rules are rendered from typed intervals;
the platform does not parse a calendar expression. Immutable artifact hashes are recorded in
`services/workflow-adapter/calendar_runtime.lock.json`. The configured local composition supplies
and verifies those artifacts; an absent adapter leaves new calendar execution unavailable.
Calculation retains calendar configuration digest, adapter profile, timezone-data digest, UTC
start/due and consumed working seconds. No invocation has a model or network cost.

Working duration is elapsed UTC inside library-provided OPEN intervals, including cross-midnight
shifts. Fold/gap boundaries reject when the requested consumption requires ambiguous/nonexistent
wall time; there is no guessed DST choice. Adjacent OPEN intervals merge before localization.
Supported UTC inputs/results are [1970-01-01, 2038-01-01); enumeration is bounded by 370 days and
10000 source intervals. An exhausted horizon is an explicit failure, never a fabricated deadline.
These are declared local adapter limits, not an unrestricted calendar capability claim.

## Resource and preview flow

Existing create/revise/publish/disable commands, exact version reads, actor/key receipts and
plugin_manifest permissions own calendar configuration. Create/revise validates against the
installed adapter. Published snapshots remain immutable; editing or disabling does not erase
historical due records. No schema change is needed for this typed optional manifest field.

GET `/v1/calendar-runtime` exposes installed profile and supported timezone names to an authorized
plugin reader. POST `/v1/plugin-manifests/{id}/revisions/{revision}/calendar-preview` performs a
read-only calculation for that exact readable stored revision using aware `start`, positive
`working_seconds` (at most 31536000) and optional `inverse:false`. It stores no runtime occurrence
and cannot start or complete a task. Read errors and unsupported rules remain distinct from no
working time. Preview success is not SLA activation.

The existing plugin page supplies a Calendar tab/editor, version selection and preview. Saves keep
the original request lock and recover the existing receipt after a lost response. Current identity,
resource and exact revision are checked on every response; no implicit publication or binding.
Subsequent SLA/trigger execution uses explicit published versions and existing service authority.

## Compatibility and verification

Normal notification manifests and the original notification activations are unchanged. The local
adapter does not change old qualification reports or mark GATE-DEP-01 passed. Validate weekdays,
breaks, cross-day/holiday exceptions, forward/inverse, DST gap/fold, historical second offsets,
fixed-snapshot replay, rejected inputs, old serialization, permission/conflict and original-receipt
recovery. Verify actual current browser configuration/preview before reporting product integration.
