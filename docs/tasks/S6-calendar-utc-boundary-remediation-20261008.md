# C5 Calendar — UTC boundary and isolation repair

TASK: repair the three P2 findings against `65881f4` as the sole implementation writer.
STATUS: **PASS_WITH_LIMITATIONS** for this repair; **FAIL** for full candidate qualification.
Branch: `codex/s6-c5-runtime-20261008`. The three original findings are closed by the
bounded evidence below. A newly demonstrated dependency precision defect remains open.
This record supersedes the earlier remediation completion claim, not its raw evidence.

## Authority and preserved boundaries

The human explicitly requested these repairs, retention of the four owned uncommitted
files, reuse of exact cached artifacts and no deletion of the 103 historical containers.
AGENTS start gate was refreshed; sources were baseline README/Source-of-Truth order,
CONTEXT/protected PROJECT_STATUS, Product/Domain/Architecture/Tech/Dependency/DoD/Execution,
ADR 0001/0005/0006, V1 R07, S6 complete-delivery/S6-S7 plans, CR001/CR002 and C5 records.
P0 > formal Figma > contracts > code > fixtures > assumptions remains authoritative.

Only diagnostic qualification code, its tests/profile and owned task records changed.
CR001 A1+A2+A3 remains approved; CR002 is unapproved. No production dependency, contract,
schema, grant, engine configuration, positive issuer, Runtime eligibility or S7 changed.
No credential read/transmission, model call, channel delivery, browser/CUA, push or PR.
No old volume or container was changed or removed. RAGFlow remains the AMD candidate.

## Explicit diagnostic boundary model

1. Input and result are aware UTC instants within `[1970-01-01, 2038-01-01)`.
   Local dates outside those bounds are enumeration coordinates, not admission errors.
2. Consume disjoint forward/reverse UTC windows of at most 24 elapsed hours. Query
   the public naive opening-hours interval API with a full day of padding on each
   side. Python offsets are strictly within ±24h, so artificial query edges cannot
   fall inside the UTC consumption window. No local midnight is synthesized as a
   business opening/closing instant.
3. Merge adjacent OPEN intervals regardless of comments. Only real OPEN/non-OPEN
   boundaries require timezone resolution. Opening-hours still owns parsing, working
   rules, holidays and interval enumeration; the platform diagnostic owns due arithmetic.
4. Public `pytz.localize(is_dst=None)` strictly resolves real boundaries. If it rejects,
   the two explicit public resolutions establish a sorted uncertainty envelope only.
   Neither is selected as business policy. Known UTC start can be used inside certain
   OPEN time; entering or crossing uncertain work rejects. Advancing a window cannot
   discard that obstacle. Irrelevant past/future boundaries do not invalidate a result.
5. Consuming exactly to a certain interval edge is allowed, including the near edge of
   uncertainty; consuming beyond it rejects. Inverse behavior is symmetric. A known
   UTC fold instant inside an ambiguous opening envelope is conservatively refused.
   `due == DATE_FIRST` is valid, `due == DATE_LAST` is invalid.
6. Original bounds remain: 370 windows and 1000 source intervals. Padding, CLOSED and
   repeated enumeration all count, so difficult rules may exhaust the budget sooner.
   No private transition arrays, TZIF parser, minute sampling, scheduler or upstream
   patch were introduced. UTC elapsed and these policies remain diagnostic, not product approval.

The 33 added cases cover São Paulo midnight gap (both sides), Havana midnight fold,
Apia skipped date, Lord Howe half-hour transition, Monrovia transition with seconds,
their inverse forms, NY/Tokyo UTC date edges, real midnight/closing ambiguity, uncertainty
touching/crossing, whole intervals in a gap, cross-window obstacles and comment-only cuts.
The Monrovia 24/7 case proves artificial-boundary handling only; see the real-boundary
precision failure below.

## Audit and lifecycle containment

The audit hook now explicitly denies `os.utime`, `os.system` and `os.posix_spawn`
(also used by spawnp). Thirteen real Python API probes assert the hook's own rejection
reason, so read-only filesystem failure cannot masquerade as audit coverage. Unexpectedly
permitted spawn probes use a harmless command and reap the child.

The Linux profile is the hard containment layer: readonly root and synthetic-only bind,
nonroot, no capabilities/new privileges/routed network, 256 MiB with no swap, one CPU,
32 PIDs, two CPU seconds, three-second wall and 64 KiB bounded receive. Python audit
covers the listed audited APIs; it does not comprehensively block native syscalls,
inherited descriptors or all execution inside the container.

An independent review found that EOF on both pipes could leave a running container.
The attach loop now waits for process exit or the same wall deadline. Every attach
outcome, including exceptions, inspects/stops/verifies only the newly owned container.
Unconfirmed stop is FAIL and terminates further cases. A process may naturally exit
between inspect and kill; the nonzero kill is retained under `settlement`, and only a
fresh stopped-state inspection settles that race. No failed attach is converted to PASS.

## Verification bound to actual source

Both final behavior matrices and output probes use these exact SHA-256 values:

- `calendar_mature_qualification.py`: `3a2f7988491edcd3422616afdfff6af814c3ba75ab0f33174508f8aaa7dcbb78`
- `calendar_linux_qualification.py`: `ed73be6d695122e460b9f1c66e7f2ab07876fdff371a236c8539b4bd12a63978`
- `calendar_linux_candidate.json`: `698d2e250d8356e9acbb050c8cb49debdfb1c6d7e36f0eab0d735a1f6f4f1ad9`

Evidence below is under ignored `.local/s6-opening-linux-20261008/`; generated reports,
bundles and downloads are not committed. Every per-case report includes source hashes.

| Run | Result | Evidence directory / result SHA-256 |
| --- | --- | --- |
| Native Linux ARM behavior | 73/73 PASS; entire matrix 1.001s | `linux-arm64-cdbdafeb/result.json`; `053dbc59349443e02576a4bc89fe5c9d153c0d2492586b1c8a107aef33985e34` |
| AMD on ARM emulation behavior | 73/73 PASS; entire matrix 1.511s | `linux-amd64-36d39684/result.json`; `db9556d147057127956b9f127616c4eaad6d159c46753ad38e41265c4fd97443` |
| ARM bounded output | PASS | `linux-arm64-40094dce/result.json`; `2e76ba69b1d0ce8e396476657b449753119121658dfc7c53e77e5e5c35c065ce` |
| Emulated AMD bounded output | PASS | `linux-amd64-7576618d/result.json`; `2403bfa1f506843ad0ae1d7064bfc51ff8d6d3b02cb1f80c791c2900cbe7bdeb` |

The matrix shares one verified import; the **whole matrix** retains the original
3s wall / 2s CPU / 64 KiB bounds. There is no per-case limit reset or assertion reduction.
Previous per-case 30/Mac14/ARM46/AMD48 runs retain their own source versions and are not
merged into these results. AMD emulation is not native AMD eligibility or performance.

Earlier in this repair, the same mature/profile hashes with runner
`ba00e719d2a6814295f373b781af240cdc18c1e02f858db4d9453289cd7fb1dd`
passed actual kernel guards and closed-output timeout on both architectures:
`linux-arm64-44cfedf0`, `linux-arm64-8c2806aa`, `linux-amd64-dc9d3c71`,
`linux-amd64-2b2a80fc`. The AMD output run `linux-amd64-fcc1fec0` exposed the natural
exit/kill race and is retained as FAIL; subsequent output results above verify its repair.
Older OOM/CPU/PID runs remain historical evidence, not rerun claims for this source.

Source guards plus synthetic lifecycle regressions: **52 PASS**, including EOF while
still running, attach exception, stop failure and verified natural-exit race. Ruff and
strict mypy passed. Exact logs/XML are `.local/s6-c5-runtime-20261008/opening-astra-*`.
Two independent read-only agents reviewed the boundary model and audit/lifecycle paths;
no residual P0/P1/P2 was found in the three requested repairs. The dependency precision
finding below remains explicit. No UI/API/migration changed, so browser, frontend,
backend integration and database restore were not rerun for this diagnostic-only change.

## New demonstrated dependency defect — full qualification still FAIL

Fixed pytz 2026.5 `tzfile.py` rounds dynamic UTC offsets to minutes. Actual Monrovia
working rule `Mo-Su 09:00-10:00`, start `1972-01-06T09:00Z`, +30 working minutes:

- Exact TZIF / standard-library ZoneInfo oracle: opening `09:44:30Z`, due `10:14:30Z`.
- Actual candidate seam: **`10:14:00Z`**, 30 seconds early; original expected value retained.
- Fixed TZIF SHA: `f95b095b9714e0a76f7e061a415bf895cbb399a28854531de369cee915ce05d5`.
- Raw native ARM result `linux-arm64-b9a3608d/result.json`, SHA
  `76eb988482834434ecfc625b2e299c931324d60f3d27eec52cc3f7121038db6f`, status **FAIL**.
  It uses the same mature/profile hashes above and the earlier runner hash stated above.

This is not fixed by ignoring seconds, changing the expected result or narrowing the
range silently. The public exact-TZIF ZoneInfo observation supplies an independent
oracle only; it has not replaced the qualified timezone path. A supported mature
timezone mapping or explicitly approved support restriction is still required.
The raw diagnostic remains runnable as `--only subminute_precision`.

## Handoff and next ready

The four inherited owned files are preserved and developed; all other pre-existing
dirty work remains protected. Original 41 protected paths / 42 dirty records / 9 archives /
5 locks / 2 backups were verified unchanged before implementation and are checked again
before/after commit. All new containers/bundles are retained; no historical resource cleanup.

No P0 conflict or permission expansion was found. The requested three repairs are ready
for local checkpoint review. Full Calendar/C5 remains blocked by demonstrated precision,
native provenance/license/security, native AMD and product policy/admission gates. Continue
the evidence-backed CR002 decision packet within existing research authority; do not
promote the candidate, compose a positive issuer or start S7.
