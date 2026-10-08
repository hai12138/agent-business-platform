# C5 Calendar — artifact disposition and updated ARM target

TASK: execute the remaining bounded artifact/security/operations qualification after
`fd28140`, without repeating the closed Calendar behavior matrix.
STATUS: **PASS_WITH_LIMITATIONS** for this checkpoint. Calendar is unpromoted;
full C5/S6 remain incomplete, S7 NOT_STARTED, Gate A/B unchanged.
Branch: `codex/s6-c5-runtime-20261008`. Sole repository writer; independent reviewers
read code, fixed sources and evidence without modifying them.

## Authority, gates and preserved work

Applied AGENTS, baseline README/Source-of-Truth order, CONTEXT, protected historical
PROJECT_STATUS, Architecture/Dependency/Tech/Execution/DoD, ADR 0006, V1 reuse-first
execution plan, S6/S7 plan, approved CR001 and the current Linux/ZoneInfo records.
P0 > Figma > contracts > code > fixtures > assumptions. Ordinary qualification and
reviewed technical integration are already authorized; a PROPOSED technical record
does not itself require another human approval.

An ARM target can be qualified independently. Missing native AMD evidence blocks AMD
qualification and a dual-architecture delivery claim. Organization-controlled mirrors
are required before first private delivery, not automatically before local integration.
Neither distinction waives the ARM artifact/license/security/adapter gates.

No production dependency, application lock, engine image, upstream source, grant,
Calendar issuer, runtime policy, migration or external sender changed. Original
41 protected paths / 42 dirty records / nine archives / five locks / two backups remain
unchanged. The human subsequently authorized cleanup of unused test containers;
the exact safe cleanup below supersedes earlier instructions to retain those containers.

## Exact evidence completed

### Provenance and bundled SBOM

Official PyPI metadata matches the exact two wheel and sdist hashes already recorded in
the [decision packet](S6-calendar-linux-decision-packet-20261008.md). Its cached hash is
`86500f9af972dff7e277a3943537f29f3b4fae73f2bb3e19c9705fc2ff204b36`.
Both wheel RECORD inventories, identical wheel/sdist metadata and 144-component bundled
SBOMs with 141 matching registry checksums are established. The SBOM declares all targets,
including stub generation; it is not the final native extension's link map.

ELF `.comment` in both exact modules declares rustc 1.96.1; embedded standard-library
paths identify compiler commit `31fca3adb283cc9dfd56b49cdee9a96eb9c96ffd`.
ARM also declares clang 22.1.0-rc2/GCC 4.8.5; AMD declares LLD 22.1.2/LLVM
`1cb4e3833c1919c2e6fb579a23ac0e2b22587b7e`, GCC 10.2.1/4.8.5.
These are binary declarations, not signed provenance. The cached publishing workflow
can publish from master; release tags must not be assumed mandatory.

One bounded request each for the two digest-specific GitHub attestations and the dated
workflow-run list returned HTTP 403 anonymous rate limit. No retry or credential access;
403 does not establish absent provenance. The official wheel/sdist/hash chain is useful
evidence even though a verified build attestation has not been obtained. P0 does not
require every official wheel to be reproduced byte-identically. An unmodified fixed-source
build is an authorized alternative; exact build inputs/link evidence and the resulting
new artifact would need its own qualification. A modified upstream feature build remains
a separate fork exception, with owner/diff/retirement obligations.

### Actual native members and advisory applicability

| Finding | New verifiable result | Remaining condition |
| --- | --- | --- |
| anyhow 1.0.102 / RUSTSEC-2026-0190 | Each exact Linux module has 22 named anyhow symbols: actual membership is confirmed. Fixed source defect requires context plus `downcast_mut`; four direct consumers have no such call. The selected naive path disables coordinate inference; bounded constructor/iterator disassembly is consistent with that path | This is bounded source/path evidence, not complete machine-code absence or reachability proof. AMD indirect calls remain unresolved. Fix version from the retained advisory is 1.0.103; no upgrade/exception was applied |
| crossbeam-epoch 0.9.18 / RUSTSEC-2026-0204 | Only reverse source path is criterion dev/bench → rayon → rayon-core → crossbeam-deque. Neither wheel SBOM declares it. Fixed `atomic.rs` defect is `fmt::Pointer`, despite the advisory body's Display wording | Close the claim that the whole-lock match proves a normal runtime dependency; do not claim absent inlined machine code from absent names alone. Advisory fix is 0.9.20 |
| Six UNIC 0.9.0 notices | All are `unmaintained`, without an affected function/fixed release. Normal pyo3-stub-gen → RustPython paths and separate host-macro paths are established; bundled all-target SBOM declares all six | Maintainership/support disposition and target-level membership remain open. They are neither six confirmed exploitable defects nor six dismissed false positives |

Raw fixed archives/advisories, module hashes and bundled SBOMs remain under the ignored
evidence root. Public parser uses Pest; interval enumeration uses TimeDomainIterator.
No new vulnerability matcher, native code modification or candidate execution outside
the controlled Linux entry was introduced.

### License/data materials actually prepared

`notice-data-candidate-20261008/` now contains **23 verified files, 14,969,428 bytes**:
three exact crate archives; their original license/README/data materials; both wheel
license/SBOM records; DATA-SOURCES, LICENSE-DISPOSITION and a data-offer draft.
Manifest SHA: `6628001f0565caf9ec7b7383bc88e4795f1639cc9162615abb4ce1bc1c5a405d`.
This is a candidate bundle for the named geography components, not a complete 141-package
and OS release notice, approved license conclusion or customer commitment.

Two tzf-dist blobs are confirmed byte-for-byte inside both wheels. The country-boundaries
302,177-byte source data is preserved (SHA
`aaab80c67007f7881bfa7f9758a83c3e28b1fde381f66f43f2d64fb3786f36a4`);
its raw-DEFLATE build transformation still lacks exact binary correspondence.
Geographic ODbL data and the TZIF timezone snapshot are different materials.

The tzf-rs README states MIT **and** Anti-CSDN. ACSL sections 2–4 and 7 require an
entity-specific disposition; neither MIT-only nor an unrestricted OR election is
established. Retain the [fixed original license](https://raw.githubusercontent.com/ringsaturn/tzf-rs/be2a3adcedafb7434fec9f29ee0fd769d86a8e4f/LICENSE_ANTI_CSDN.md).
[ODbL](https://opendatacommons.org/licenses/odbl/1-0/) distinguishes program code from
database obligations. The candidate includes exact data and source/format materials,
but does not assert that three blobs alone satisfy any applicable complete-database
offer. Private recipients outside organizational control are not automatically exempt.

Precise remaining owner facts: using/receiving entities; ACSL section 7 applicability;
classification and complete scope of delivered derived data; recipient data-offer channel
and customer-contract treatment. No fee, risk exception or external commitment was accepted.

## Updated ARM image and actual operations

Old 3.12.7 images remain the identity of prior 79+13 behavior evidence. The closed runner
now accepts an explicit `--python-version 3.12.15` research snapshot for ARM only; default
3.12.7 is preserved, unknown versions and unsupported new AMD selection reject.

Official new ARM image:
`docker.io/library/python:3.12.15-slim-bookworm@sha256:739ba32ae445e8d58f3d90feb85f83bebc8346f8dd280fa1eb5848f4ff1ed163`.
Official Docker source commit `2a3b794c223ab067d122719541cdd54a068732a5`,
[Dockerfile](https://raw.githubusercontent.com/docker-library/python/2a3b794c223ab067d122719541cdd54a068732a5/3.12/slim-bookworm/Dockerfile),
Python source SHA `c2c4321961fab0fb999d66e0cecf521c2ab3994c7992873ea99e306c1094fd5a`.
Index/body digest and ARM submanifest were verified from the public registry before
anonymous exact-digest acquisition. No historical image/container was upgraded in place.

Five newly named native ARM containers passed:

| Report under `.local/s6-opening-linux-20261008/` | Scope | Seconds |
| --- | --- | --- |
| `linux-arm64-bc8678ba/result.json` | Same owned container, two distinct process start times, identical input/TZIF/snapshot/result; Monrovia `10:14:30Z` | 1.727 total |
| `linux-arm64-d4b7ff86/result.json` | Actual CPython 3.12.15 / 105 installed binary packages | 0.370 |
| `linux-arm64-ed4251d9/result.json` | Read-only writes/removal/rename/mkdir rejected; no routed egress | 0.417 |
| `linux-arm64-0505de36/result.json` | Narrow six timezone regressions plus 13 boundary assertions | 0.963 |
| `linux-arm64-cf730bf2/result.json` | Actual cgroup OOM at 256 MiB, confirmed stopped | 0.445 |

All five source identities: runner
`2db9dbf01a2cb8d4b1996cd942446d8aa93f95af5b638f62571af76008565dd7`,
mature mapper `54c94701bcf5b2356555cee1e3132e996174a4d351495febe80e579292838eab`,
profile `ec8dc18b50d3f82fb2ef485ededc868078e0781051e06166873552564bfd4851`.
Limits remain three seconds **per attach**, two CPU seconds, 64 KiB output, 256 MiB,
one CPU, 32 PIDs, read-only root/bind, no network/capabilities, uid 65534.
This verifies stateless candidate restart, not platform occurrence/journal recovery.
No new-image complete behavior matrix, snapshot roundtrip or native AMD run is claimed.

Official OSV query of 73 actual Debian source/version pairs returned **26 source packages /
110 advisory entries**, versus old 31/228. Entries include overlapping DSA/CVE semantics;
neither count nor reduction is a count of independently proven exploitable/fixed defects.
Evidence `osv-debian-arm64-python31215.json`, SHA
`0d8527c4c5ab3608250a55e44dcea787d9854d7f0c781d49a503fc0253e5c6e9`.

| Concrete advisory | Actual new package | Verified disposition |
| --- | --- | --- |
| [glibc CVE-2025-0395](https://security-tracker.debian.org/tracker/CVE-2025-0395) | `2.36-9+deb12u14` | Debian fixed from u10; no longer matched |
| [OpenSSL CVE-2025-15467](https://security-tracker.debian.org/tracker/CVE-2025-15467) | `3.0.22-1~deb12u1` | Fixed from 3.0.18-1~deb12u2; no longer matched |
| [SQLite CVE-2025-6965](https://security-tracker.debian.org/tracker/CVE-2025-6965) | `3.40.1-2+deb12u2` | Debian backport fixed; no longer matched |
| [XZ CVE-2025-31115](https://security-tracker.debian.org/tracker/CVE-2025-31115) | `5.4.1-1+deb12u2` | Fixed from 5.4.1-1; no longer matched |
| [GCC CVE-2023-4039](https://security-tracker.debian.org/tracker/CVE-2023-4039) | `12.2.0-14+deb12u1` | Current package fixed; no inference about the wheel's original compiler |
| [zlib CVE-2023-45853](https://security-tracker.debian.org/tracker/CVE-2023-45853) | `1:1.2.13.dfsg-1` | Debian did not build affected MiniZip; current zlib1g not affected by this entry |
| [zlib CVE-2026-27171](https://security-tracker.debian.org/tracker/CVE-2026-27171) | same | Unfixed `crc32_combine64`/`crc32_combine_gen64`; no-dsa is not a waiver |

Remaining entries, including zlib CVE-2026-85091, still need member/function/input
classification and any actual exposed-risk disposition. CPython source-installed/native
components are outside dpkg matching. [PSF 3.12.15](https://www.python.org/downloads/release/python-31215/)
fixes the documented later CPython issues; a full PSF advisory set was not obtained
(public directory API rate limit, oversized full changelog). The previous specific ZIP
bzip2/LZMA condition did not match the five fixed all-DEFLATE wheels; legacy sourceless
pyc input is rejected by the inventory guard. Neither statement makes Python audit a
complete native sandbox or this snapshot fully security-qualified.

## Cleanup, validation and remaining bounded work

Human-authorized cleanup examined **127** recorded stopped Calendar containers: the
previous 122 and five new ones. Every ID had its exact ownership label, read-only root,
one retained read-only synthetic bind, no volume, and saved raw evidence with matching
hash. Docker diff showed only its created `/work` mountpoint, no changed data files.
Initial conservative classification retained all until this directory-only change was
verified against the actual mount/workdir configuration. No unique data was discarded.

127 exact IDs were removed with `docker container rm`, without force or `-v`. Total
containers changed 152 → 25; **all other container IDs, all volume names and all image
IDs remained identical**. Bind bundles, raw results, original failures, package archives
and backups remain. Exact names/IDs/reasons/fresh inspect/diff and results are retained
in `cleanup-plan.json`, `cleanup-reviewed-plan.json`, `cleanup-removals.json` and
`cleanup-result.json`. Historical records saying containers were retained describe their
checkpoint time; this later explicit cleanup does not erase that evidence.

80 offline source/negative/lifecycle tests passed (18 new); focused Ruff/strict mypy,
workflow boundary and baseline validation passed. Independent tool/evidence review found no
confirmed P0/P1/P2. No assertion, deadline or existing accepted behavior was weakened.
No full stress/behavior/PG/UI/browser acceptance is claimed for the qualification tool.
The separately verified Manifest modeling catalog product change is committed in its
own checkpoint.

Remaining gate conditions are now concrete: complete native source/link and maintenance
disposition; the four license/entity/data facts above; remaining target security entries;
reviewed product Calendar policy and governed issuer. Native AMD and delivery mirrors
remain target/delivery-specific. Notification activation separately lacks a real Channel
catalog; this is not evidence that all non-Calendar development needs Calendar approval.
No blanket exception is requested, and no unresolved gate was silently accepted.
