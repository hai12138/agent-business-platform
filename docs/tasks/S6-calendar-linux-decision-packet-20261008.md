# C5 Calendar — Linux candidate evidence and decision packet

TASK: finish the bounded evidence packet after the UTC/audit repairs.
STATUS: **PASS_WITH_LIMITATIONS** for evidence preparation; full Calendar qualification
remains **FAIL**. Branch `codex/s6-c5-runtime-20261008`; repair checkpoint
`091fd71f188c93bad0e57e585363bd0640dfd508`; exact TZIF mapping repair `63e4ee6`.
CR-S6-C5-002 remains **PROPOSED / DECISION_NOT_READY** for separately proposed material
exceptions. Ordinary selection and in-scope consumption follow the existing V1 authority
and qualification/promotion gates; this candidate has not passed all of them.
Do not promote or consume the existing binary snapshot on behavioral passes alone.

This packet applies AGENTS, the P0 Dependency/Tech/Execution/DoD baselines, ADR 0006,
V1 R07 and approved CR001. It records evidence and exact future change boundaries;
it does not grant a license exception, fork, new runtime policy or dependency promotion.
The original protected work, archives, locks, backups and stopped resources remain intact.
The prior 103+15 containers and the four narrow ZoneInfo validation containers are all
retained and stopped; no volumes were created or deleted. Latest evidence:
`.local/s6-opening-linux-20261008/zoneinfo-resources-final.json`.

## Established behavior and retained historical precision failure

[Repair evidence](S6-calendar-utc-boundary-remediation-20261008.md) closes the three
original P2 issues with 73/73 native ARM and 73/73 emulated AMD behavior, 52 offline
guards, source hashes, actual containment and independent review. Full qualification is
still FAIL for independent qualification gaps. The fixed pytz mapping produced
`1972-01-06T10:14:00Z` instead of `10:14:30Z` for the Monrovia working-rule counterexample.
The correct expected value and raw FAIL remain. The [ZoneInfo repair](S6-calendar-zoneinfo-mapping-20261008.md)
now closes this demonstrated precision defect without changing upstream source or
shortening the diagnostic date range: 79/79 related cases + 13/13 boundary cases on
native ARM and emulated AMD; same-process old/new/old snapshot replay and 62 guards pass.
This replaces only the timezone boundary mapping, not the mature interval parser.

The original rounding exposure in the diagnostic `[1970, 2038)` range is confined to
`Africa/Monrovia` before `1972-01-07T00:44:30Z`: offset −2670 seconds rounded to −2640.
A bounded read of all 598 TZIF files used by that fixed pytz snapshot found no such
offset interval in `[2026, 2038)`. This is not evidence of a general 2026 SLA failure,
a post-2038 guarantee, or full Calendar qualification. Retained metadata evidence:
`pytz-subminute-impact-2026.json`.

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

### Upstream wheel metadata and remaining build evidence

Both wheels contain ten files; every RECORD hash/size and the complete file inventory
match. Each includes a CycloneDX 1.5 SBOM generated by cargo-cyclonedx 0.5.9, declaring
144 components and 145 dependency entries, `all_targets=true` and the `stub_gen` target.
All 141 registry component checksums match the fixed Cargo.lock; three workspace entries
have no registry checksum. The component sets are identical. Differences are UUID,
timestamp and the ARM-only `cpufeatures 0.2.17 -> libc 0.2.186` dependency edge.

| Retained metadata | SHA-256 |
| --- | --- |
| ARM wheel `dist-info/sboms/opening-hours-py.cyclonedx.json` | `0ae24095c7b308a110c562eab4a0df91172e3b3fcbd1ef5da9fb53a53bde6ab1` |
| AMD wheel equivalent | `573973e2f81c64fbd194f88186bb6e790e761baa983896de56e2f12ba1171edd` |
| Cached sdist | `d81e43909b89aaaa8a946024540bbae523d028be5e81f789b88216e1ce44117a` |
| Identical sdist PKG-INFO / both wheel METADATA | `2d3b4db374e24dacbef5e8d20429fdac853e8cb77d2d8a8f2d7bbf4e155e3d33` |

Evidence: `zoneinfo-wheel-metadata-evidence.json`, SHA
`ea4b1b574c34856ab861dd77b8974ec900fce9c1b506c6b1253b3798f678223d`.
These are upstream component declarations, not a complete verified binary SBOM,
build attestation or function-reachability proof. The separate conservative source
envelope above has a different scope and must not be merged into a binary claim.

Both exact wheel PEP 740 endpoint requests returned 404. This does not prove tampering
or absence of GitHub build attestations. The cached deployment workflow declares
GitHub provenance, but no corresponding run/attestation has been obtained. Unmodified
fixed-source rebuilding is another ordinary technical route, not automatically a fork.
No reproducible wheel build or complete binary-to-source correspondence is established.

Both WHEEL files declare maturin **1.14.1**. The source pyproject permits a range;
Poetry's 1.14.0 and the workflow-generation comment's 1.12.6 cannot substitute for the
actual declared builder. The cached workflow uses mutable action tags, `manylinux: auto`,
Python `3.10` and `--release --out dist -i python3.10`, without explicit `--locked`.
The sdist has no fixed Rust toolchain or full VCS commit identity. A deterministic
unmodified build still needs exact Rust/cargo/target stdlib, maturin artifact, build-image
digest, Python patch, linker/strip tool identities, features, environment and commands.
The default tzf-rs build uses checked-in generated code; protoc is not a default required
input. Generated SBOM UUID/time differences require an explicit comparison policy;
normalized similarity must not be called byte-identical reproduction. No build/download
was performed in this bounded check. Old 2024 research images are not production targets.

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

Wheel license files contain the root MIT and Apache texts only. However, the bundled
SBOM explicitly declares tzf-dist ODbL; it is incorrect to say there is no ODbL notice.
The SBOM labels tzf-rs MIT and country-boundaries Apache-2.0 without covering the extra
source/data terms above. Neither missing full texts nor Cargo labels alone decide
compliance. The owner can prepare an exact NOTICE/data-offer delivery package now;
license applicability and any exception require the responsible owner's disposition.
[ODbL](https://opendatacommons.org/licenses/odbl/1-0/) excludes computer programs in
2.3(a); 4.2–4.3 cover notices/attribution, while 4.4–4.6 conditionally require share-alike
and a database or complete modification offer. It does not automatically open-source
the platform. Applicability depends on the actual delivery/use and derivative database.

## Security triage by dependency edge

The retained public OSV query covered 218 registry versions from the whole lock plus
opening-hours-py/pytz (220 queries). It is an advisory match set, not exploitability proof.
`decision-dependency-triage.json` now records exact manifest/archive hashes and edge types.

| Finding | Source classification | Remaining disposition |
| --- | --- | --- |
| anyhow 1.0.102, RUSTSEC-2026-0190; advisory fixed version 1.0.103 | Normal paths exist: binding → pyo3-stub-gen → anyhow; hard-enabled opening-hours → tzf-rs → anyhow. Both bundled SBOMs declare it required, with exact source-lock hash. Cannot classify it wholly build-only | Actual native membership and affected `downcast_mut` reachability unresolved; no waiver or upgrade applied |
| crossbeam-epoch 0.9.18, RUSTSEC-2026-0204; advisory fixed version 0.9.20 | Retained lock's only reverse chain starts at root **dev-dependencies** criterion → rayon → rayon-core → crossbeam-deque → crossbeam-epoch. Neither bundled SBOM lists it | Source dev/bench classification and upstream omission are useful evidence, not proof of actual native absence. Advisory title/body uncertainty remains |
| Six UNIC 0.9.0 unmaintained advisories | Both bundled SBOMs declare all six required with versions/hashes matching the source lock | Maintenance risk, actual use and support ownership remain unresolved; unmaintained does not itself prove an exploitable defect |
| Debian image scan | Each architecture queried 73 source package/version pairs; 31 returned advisories | Not triaged. No clean image claim; custom CPython 3.12.7 is not fully scanned |

Targeted reads of the named consumers found no `downcast_mut` calls, but are not a
whole-program reachability proof. Fixed versions above come from retained advisories;
their new artifacts were not acquired, pinned or applied. No severity/exception was
invented and no scan gate was waived.

## Concrete compatibility choices and approval deltas

**Recommendation now: retain the current candidate as unpromoted; do not consume this
incompletely qualified snapshot.** Ordinary technical work is already authorized by
the [V1 execution plan](V1-reuse-first-execution-plan.md), lines 29–34 and 49–56, and
CR001. Preserve failed evidence; do not invent an additional blanket approval gate.

| Choice | Exact prospective change | Authority / unmet prerequisite |
| --- | --- | --- |
| Continue unmodified mature-component qualification | The strict ZoneInfo mapping now passes the retained related matrix. Complete build evidence, license/NOTICE/data obligations, affected-code triage and target operations profile | Ordinary R07 qualification is already authorized; no repeat approval for technical investigation or unmodified fixed-source build design |
| Consume an eventually qualified snapshot | Promote the reviewed exact direct/native/data/OS closure, verified provenance, license/security disposition and target profile; record versioned policy consistent with approved semantics, then compose the governed issuer | Ordinary selection, reviewed promotion and in-scope consumption are already authorized. Proceed only after all applicable gates pass and exact change/compatibility/rollback records are reviewed. New material exceptions need a scoped CR; PROD deployment and external sending remain excluded |
| Remove automatic geography from a source build | At minimum change the binding's explicit `auto-country`/`auto-timezone` feature requests and any affected Python wrappers, generate new exact binaries/closure, retain original upstream identity and patch diff | This changes upstream source/artifact identity; needs a separate explicit fork/build exception, owner, patch queue, upstream-diff/retirement and rollback plan. A one-line flag is not a proven compatible patch; no fork was made |
| Narrow supported time semantics or scope | State the exact supported dates/zones/precision, UTC versus wall-clock duration, holiday/overnight ownership, gap/fold policy and replay compatibility | Product/acceptance change requires explicit approval and coverage evidence; no global date truncation or rounding exception is proposed as an automatic fix |
| Accept a security/license exception | Identify exact artifact/component/advisory or license issue, applicability, exposure, compensating controls, owner and expiry | No blanket exception is requested. Current information is insufficient to grant one |

Future product consumption would update owning baseline/ADR/manifest, license/NOTICE,
locks and approved deployment profile together. Existing Frozen versions, instances,
grants and persisted due instants must retain their exact snapshots; rollback routes a
previously qualified snapshot without rewriting facts. None of these updates happened.

## Handoff

The precision repair and related validation are committed at `63e4ee6`. This packet
also closes bounded source-format/edge and bundled-metadata checks; it does not close
the complete Calendar hard gate. Next ready is artifact provenance/license/security
resolution under existing authority, followed by reviewed snapshot promotion when every
applicable gate passes. Request a separate decision only for a concrete upstream-source,
support/acceptance, risk or authority exception, not merely for an unmodified build.
CR001 remains approved; full C5/S6 incomplete, S7 NOT_STARTED, Gate A/B unchanged.
No additional runtime activation, occurrence or notification sending was enabled.

## Subsequent exact disposition and ARM image checkpoint

The [admission continuation](S6-calendar-admission-20261008.md) supersedes the unresolved
classifications above where explicitly stated: anyhow actual membership is now proved;
crossbeam's fixed-source issue is Pointer formatting; UNIC remains a maintenance issue.
Rust compiler identity is recovered from both binaries; public attestation queries are
rate-limited rather than proof of absence. 23 license/data candidate files are prepared.
A separate exact official 3.12.15 ARM snapshot passed narrow operations/timezone checks
and has a new official OSV result with five specifically verified package fixes. It does
not inherit old image behavior evidence or claim complete security qualification.
Ordinary ARM integration gates, native AMD qualification and first-delivery mirroring
are explicitly separated. The candidate remains unpromoted.

Following the user's later explicit cleanup instruction, the prior 122 plus five new
verified stopped qualification containers were removed, with raw evidence and rebuild
inputs retained; all other containers/volumes/images remain. Historical retention claims
above describe their original checkpoint, not the post-cleanup inventory.
