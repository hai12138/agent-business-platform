# C5 Calendar — Linux candidate evidence and decision packet

TASK: finish the bounded evidence packet after the UTC/audit repairs.
STATUS: **PASS_WITH_LIMITATIONS** for evidence preparation; full Calendar qualification
remains **FAIL**. Branch `codex/s6-c5-runtime-20261008`; repair checkpoint
`091fd71f188c93bad0e57e585363bd0640dfd508`.
CR-S6-C5-002 remains **PROPOSED / DECISION_NOT_READY** for production consumption.
Do not approve the existing binary snapshot on the strength of behavioral passes.

This packet applies AGENTS, the P0 Dependency/Tech/Execution/DoD baselines, ADR 0006,
V1 R07 and approved CR001. It records evidence and exact future change boundaries;
it does not grant a license exception, fork, new runtime policy or dependency promotion.
The original protected work, archives, locks, backups and stopped resources remain intact.
Final read-only inspection confirmed the original 103 plus this turn's 15 named containers
are retained and stopped; no volumes were created or deleted. Evidence:
`.local/s6-opening-linux-20261008/astra-resources-final.json`.

## Established behavior and newly demonstrated blocker

[Repair evidence](S6-calendar-utc-boundary-remediation-20261008.md) closes the three
original P2 issues with 73/73 native ARM and 73/73 emulated AMD behavior, 52 offline
guards, source hashes, actual containment and independent review. Full qualification is
still FAIL: fixed pytz produces `1972-01-06T10:14:00Z` instead of `10:14:30Z` for the
Monrovia working-rule counterexample. The correct expected value and raw FAIL remain.

The minimal existing Flowable compatibility seam is unchanged: a qualified computation
adapter supplies immutable UTC `timeDate` through the public adapter. Flowable retains
timer execution/cancellation/recovery. Neither passing absolute timers nor this
diagnostic supplies a platform occurrence, trusted trigger, notification intent or
positive Calendar issuer. No custom scheduler or timezone engine is authorized here.

## Exact Linux artifacts and source boundaries

The checked-in **qualification-only** [profile](../../services/workflow-adapter/calendar_linux_candidate.json)
records both already-acquired Python 3.12.7 research image digests, the exact Linux
opening-hours-py 2.1.4 wheels, pytz 2026.5 and the 2024.2 replay snapshot. It does not
replace `infra/images.lock`, application locks or the direct dependency manifest.

| Artifact | Observed SHA-256 |
| --- | --- |
| opening-hours Linux ARM wheel | `59dcc24d58d4e22557a10ae3318f313ab9d9f8b5b0cff51dfe7cd4f09b386924` |
| opening-hours Linux AMD wheel | `8a2d3463cae34b6b2384192b81394b14dc979f9be0a6fac5f8b9cc9ec4e1720c` |
| ARM native module | `489de23b90f9103083c9440e682530f1d287ea5a3ccc7be50addfba79d6fc46c` |
| AMD native module | `4655c7a6d0e1d2819314423986548ad044c3707296da6d746bf04bb186aa2952` |
| pytz 2026.5 wheel | `e658af3757f9e26a9d25dd2aff38335acd92bc9104f890a894b2c1ba28311b03` |

All evidence names below refer to ignored `.local/s6-opening-linux-20261008/`.
The frozen official sdist is retained separately under
`.local/s6-calendar-mature-20261008/source/opening_hours_py-2.1.4/`.
No candidate image or wheel was downloaded again during this repair.

`source-lock-envelope.json` contains **219 conservative source components**: 215 registry
archives and four workspace packages reachable from the binding, including optional,
target, build and dev edges. All 215 registry archives match the existing Cargo.lock
checksums. `source-license-inventory.json` preserves manifests and license material.
This is not a reconstructed binary SBOM or proof of enabled release features.

`source-envelope.cdx.json` SHA `38a2e4f2a93b5eeddc62e2261348109041c37becb319c139a59a57edea24975b`
now passes the official versioned CycloneDX 1.6 schema with existing locked Ajv 6.15.0.
The original schema-fetch and first validator errors remain. Unsupported IRI/IDN fields
are fail-closed (every value rejected), not ignored; this exact artifact uses neither.
Wrong-type and unsupported-format negative specimens reject. This is format validation
of this source envelope only, not proof of its binary completeness or license accuracy.
Evidence: `schema-1.6-verified/acquisition.json`,
`source-sbom-schema-validation-strict.json`.

Both exact wheel PEP 740 provenance endpoint requests returned 404 in the retained run.
No upstream build attestation, complete binary-to-source correspondence or reproducible
wheel rebuild has been established. A source archive's availability is not that proof.
The old 2024-built Python research images are not proposed production images.

## License obligations that runtime flags cannot remove

The binding's `opening-hours-py/Cargo.toml` explicitly enables `log`, `auto-country`,
`auto-timezone`. Its SHA is
`d9ca92d2cb1b8dbff293795e769aaf55f0fd345a5b8700e4af4be09b260996fa`.
Root optional features and runtime `auto_country=False/auto_timezone=False` do not
remove linked code/data from these official wheels. Applying `--no-default-features`
to the binding alone does not undo explicitly requested dependency features.

| Evidence | Verified fact | Still required |
| --- | --- | --- |
| `native-data-license.json`, tzf-rs 1.3.3 | Cargo says MIT; README lines 315–318 also reference Anti-CSDN and ODbL. `LICENSE_ANTI_CSDN.md` is ACSL 1.2 with named-entity restrictions and redistribution text, SHA `aabbd7841243b3f8fcbc4e59d5b75a3367348e6536762cc2b63c67d670f491ce` | License owner determines applicability and acceptable distribution; no MIT-only conclusion |
| tzf-dist 0.0.2026-b-fix1 | Actual `LICENSE_DATA` exists (README link spells `DATA_LICENSE`), SHA `1d553feead201a7619788171b43cca12675e82d70b197aa45795986bb8603e72` | ODbL attribution, database/distribution obligations reviewed for intended delivery |
| `embedded-data-comparison.json` | Two raw ODbL data blobs match byte-for-byte inside **both** exact Linux modules: topology 6,859,548 bytes and preindex 2,052,025 bytes | Complete data/component closure, not just these two confirmed matches |
| country-boundaries 1.2.0 | A second ODbL source: fixed `opening-hours/build.rs:84` compresses `BOUNDARIES_ODBL_60X30` into build output | Compressed binary correspondence and its own delivery obligations; tzf-dist evidence does not cover it |

These are source and binary facts, not a legal determination. The user approving a
technical direction would not itself resolve third-party license applicability.

## Security triage by dependency edge

The retained public OSV query covered 218 registry versions from the whole lock plus
opening-hours-py/pytz (220 queries). It is an advisory match set, not exploitability proof.
`decision-dependency-triage.json` now records exact manifest/archive hashes and edge types.

| Finding | Source classification | Remaining disposition |
| --- | --- | --- |
| anyhow 1.0.102, RUSTSEC-2026-0190; advisory fixed version 1.0.103 | Normal paths exist: binding → pyo3-stub-gen → anyhow; hard-enabled opening-hours → tzf-rs → anyhow. Also has build/proc-macro paths. Cannot classify the whole package build-only | Exact binary membership and affected `downcast_mut` reachability unresolved; no waiver or upgrade applied |
| crossbeam-epoch 0.9.18, RUSTSEC-2026-0204; advisory fixed version 0.9.20 | Retained lock's only reverse chain originates in root **dev-dependencies** criterion → rayon → rayon-core → crossbeam-deque → crossbeam-epoch | Source dev/bench-only classification is not proof that the official wheel omits it. Advisory title/body mention different formatting traits; preserve that uncertainty |
| Six UNIC 0.9.0 unmaintained advisories | Maintenance risk retained in the conservative source graph | Component use, replacement/support ownership and binary membership unresolved |
| Debian image scan | Each architecture queried 73 source package/version pairs; 31 returned advisories | Not triaged. No clean image claim; custom CPython 3.12.7 is not fully scanned |

Targeted reads of the named consumers found no `downcast_mut` calls, but are not a
whole-program reachability proof. Fixed versions above come from retained advisories;
their new artifacts were not acquired, pinned or applied. No severity/exception was
invented and no scan gate was waived.

## Concrete compatibility choices and approval deltas

**Recommendation now: retain the current candidate as unpromoted; do not approve this
binary snapshot for C5 execution.** The remaining choices must preserve the failed tests.

| Choice | Exact prospective change | Authority / unmet prerequisite |
| --- | --- | --- |
| Continue unmodified mature-component research | Qualify a public timezone mapping that preserves exact historical TZIF seconds and the full gap/fold matrix; stdlib ZoneInfo already supplies the exact oracle, but a complete strict boundary path is not yet qualified | Ordinary isolated R07 research is already authorized. No repeat approval is needed to investigate; no self-written timezone engine or silent support narrowing |
| Consume an eventually qualified official snapshot | Promote exact direct/native/data/OS closure, verified build provenance, license obligations, security disposition and target profile; freeze complete Calendar policy and then compose the governed issuer | Requires scoped CR002 approval **after** complete evidence, not approval of today's failing snapshot |
| Remove automatic geography from a source build | At minimum change the binding's explicit `auto-country`/`auto-timezone` feature requests and any affected Python wrappers, generate new exact binaries/closure, retain original upstream identity and patch diff | This changes upstream source/artifact identity; needs a separate explicit fork/build exception, owner, patch queue, upstream-diff/retirement and rollback plan. A one-line flag is not a proven compatible patch; no fork was made |
| Narrow supported time semantics or scope | State the exact supported dates/zones/precision, UTC versus wall-clock duration, holiday/overnight ownership, gap/fold policy and replay compatibility | Product/acceptance change requires explicit approval and coverage evidence; no global date truncation or rounding exception is proposed as an automatic fix |
| Accept a security/license exception | Identify exact artifact/component/advisory or license issue, applicability, exposure, compensating controls, owner and expiry | No blanket exception is requested. Current information is insufficient to grant one |

Future product consumption would update owning baseline/ADR/manifest, license/NOTICE,
locks and approved deployment profile together. Existing Frozen versions, instances,
grants and persisted due instants must retain their exact snapshots; rollback routes a
previously qualified snapshot without rewriting facts. None of these updates happened.

## Handoff

The repair checkpoint is ready for the parent review. This packet closes bounded
evidence preparation and the source-format/edge classification tasks; it does not close
the failed Calendar hard gate. Next ready is a qualified strict timezone mapping and
artifact provenance/license/security resolution, or an explicit scoped owner decision
on a proposed source-build/support change once its concrete patch/coverage is available.
CR001 remains approved; full C5/S6 incomplete, S7 NOT_STARTED, Gate A/B unchanged.
No additional runtime activation, occurrence or notification sending was enabled.
