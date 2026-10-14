# Analyst read-status feedback repair

Task: S6-ANALYST-READ-FEEDBACK-01. Base: `e6258d4` on
`codex/deepseek-connection-20261012`. Codex is sole frontend/backend/release writer.

The Human reported that the page pauses automatic observation and the manual read
button appears to do nothing. Existing authorization covers the necessary repair,
offline validation, minimum local Web load and API restart after no in-flight work
is confirmed. The Human subsequently explicitly authorized real-interface debugging.
A separate controlled new invocation may follow only after diagnostics are available;
this frontend release itself sends none and does not renew the 16:38:59 window.

## Verified facts and scope

The page stops automatic observation after 60 seconds or 12 reads. The accepted
maximum-reasoning backend profile permits 600 seconds. A successful manual GET with
the same generating state updates internal state without a distinct loading or
completed-read indication. These are reproducible presentation/observation defects,
not proof that the supplier request remains active.

Read-only metadata independently shows the two subsequent Human requests completed
at 15:44:18 and 15:48:52 Asia/Shanghai, after approximately 109 and 155 seconds. Both
received HTTP 200 and response bytes; both retained unknown completions with generic
boundary-rejected observations. Only the first has an observed SSE terminal. There
are 12 admissions, 12 claims, 12 completions and no unfinished claim. No Proposal was
created. One older Turn was explicitly cancelled; the latest remains generating with
an immutable completed unknown receipt. The technical profile was 600 seconds on both,
so these observations do not establish a 600-second timeout or permission failure.

The repeated broad failure category is insufficient to prove the same exact root
cause. Stop speculative backend changes and further paid trials; inspect the retained
finite evidence and offline boundaries. Do not reclassify an unknown as success,
delete a receipt or retry either claim.

Independent source review located the evidence loss: `dsh_offline.py` maps content,
usage, incomplete stream and several other DSH errors into `provider_response_unproven`;
the service persists `unknown` and the private observer records `boundary_rejected`.
`last_observation` is transient and the DSH index directory is an upload index, not a
receipt journal. The validator distinguishes invalid JSON from schema errors, but the
bridge collapses both into invalid content. Existing historical evidence cannot recover
the lost subtype. A later bounded diagnostic task should retain closed metadata enums
only, never content, reasoning text, exception messages or credentials; this UI fix
does not claim to repair the supplier-response validation failure.

## Authorized implementation and acceptance

Own only `useAnalystInterview.ts`, `BusinessWorkspace.tsx`, their targeted tests,
an isolated browser check, this record and status. Preserve all 31 W04 paths and all
66 protected main paths. No API/DTO/schema/permission/dependency/Figma-layout change.
Apply P0 and `business-analyst-core.v2` read-recovery/no-replay requirements; preserve
formal existing controls and distinct loading/error/pending/terminal states.

- Manual read has visible loading and a fresh successful-read indication, including
  unchanged pending state. Unknown/errors must stay explicit and truthful.
- Reads never invoke a model, submit another message, unlock unresolved work, extend
  the automatic observation budget or leak late state across account/route changes.
- Maximum-reasoning observation is bounded by 600 seconds and a finite low-frequency
  read limit; ordinary profiles retain their previous observation bounds.
- Verify failed-before/passed-after regressions, mock HTTP/browser interactions, type
  checking, lint and build on an isolated candidate without W04 overlays.
- Deploy exactly the two changed Web sources, restart the same accepted API after
  checking no in-flight work, verify served hashes and unchanged finite database state.
  Preserve the original activation bytes and expiry. Roll back only these Web bytes
  if load checks fail; retain current read-compatible API and all historical records.

## Result

Implementation and offline verification are **PASS_WITH_LIMITATIONS**. The combined
minimum local deployment completed at 16:34 Asia/Shanghai as recorded below. Twelve
new regressions failed before the repair and pass afterward.
The focused six-file suite passes 246 cases, including hook/UI recovery, Proposal,
resume and contract decoding. ESLint for the four changed source/test files,
TypeScript and Vite build pass; the pre-existing large-chunk warning remains.

The isolated Chrome check `tools/frontend-analyst-read-feedback.cjs` verifies actual
rendered loading, two distinct acknowledgements for unchanged pending, read-only
HTTP 503 recovery, explicit unknown and blocked submission. Fake time verifies
maximum-profile observation beyond 60 seconds and stopping after 600 seconds;
manual reading never resumes it. No extra POST, external request or page error
occurred. Screenshots were visually inspected. Evidence is under the ignored clean
candidate's `analyst-read-feedback-20261014/browser-1791965071705` folder.

Manual reads now have a dedicated busy state and sequence/status acknowledgement;
a synchronous lock blocks repeated clicks and scoped completion cannot unlock a
different route's read. Current maximum-profile qualification selects 600 seconds /
80 reads with at most ten-second polling intervals; ordinary profiles retain 60
seconds / 12 reads. The initial qualification race cannot silently select the short
budget. This does not change provider deadlines or claim that unknown is resolved.

## Local load and authenticated page check

At 16:34:02 Asia/Shanghai, Web checkpoint `4dd8cf9` and the two API diagnostics
sources from `39836ab` were loaded together. API PID changed from 99723 to 8795;
Web PID 23072 was retained. Exactly two Web and two API sources changed over the
accepted release. Health, anonymous 401 boundary, eight served-module hashes and
all 97 protected paths passed. No rollback was used. Activation bytes and expiry,
quotas and all finite database hashes/counts were unchanged.

Two pre-switch checks failed safely before any service/file replacement: isolated
Python lacked the private controller import path; after that was corrected, the
new API candidate lacked the existing operator start record. The latter was verified
for action/project/expiry and copied byte-for-byte into the new private candidate.
Independent no-listener preflight then passed before the successful switch. No
permission gate was disabled and no original candidate/helper was modified.

The Human's Chrome native accessibility and screenshot access became available;
the unavailable Chrome extension was not needed. On the authenticated actual page,
two manual reads visibly showed “第 1 次读取” then “第 2 次读取” with the same truthful
unknown outcome. The send button stayed disabled; historical records were retained.
Read-only database reconciliation after both clicks remained 12/12/12, no unfinished
claim, four Drafts, seven Turns and zero Proposals/confirmations, with identical hashes.

No new real model call was issued. At completion, the remaining original activation
window could not cover the full 600-second maximum-reasoning deadline. A separate
60-minute/one-new-call debugging-window decision was requested; it is not granted by
this record and must not be opened without the Human's answer. Real core closure and
customer delivery remain unpassed.
