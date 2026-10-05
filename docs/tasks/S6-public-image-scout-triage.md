# Public candidate image Scout triage — 2026-10-05

Status: PASS_WITH_LIMITATIONS for bounded analysis; **GATE-DEP-01 remains BLOCKED**.
Authority: user 2026-10-05 02:08:18 UTC approved transmission of only public package URLs
and layer digests for the five exact candidates in `S6-engine-admission-preflight.md`.
Four complete local linux/amd64 candidates were analyzed sequentially with installed
Docker Scout 1.18.3, `cves --platform linux/amd64 --format sarif --output ... local://<exact ref>`.
No new login, agreement, monitoring, subscription, private/workspace image, source or runtime
payload was requested or sent by these commands. The CLI advertised an available newer version;
no scanner upgrade was performed. RAGFlow is incomplete and was not scanned.

## Recorded matching evidence

| Exact candidate | Critical rules | High rules | Medium / Low / unspecified | Total rules | Package findings | C/H rules with reported fix / without |
| --- | ---: | ---: | --- | ---: | ---: | --- |
| Valkey locked :8 digest | 0 | 5 | 4 / 35 / 0 | 44 | 44 | 2 / 3 |
| Silo RELEASE.2026-08-06T00-00-00Z | 4 | 26 | 15 / 5 / 1 | 51 | 55 | 23 / 7 |
| MySQL 8.0.40 | 6 | 168 | 149 / 13 / 0 | 336 | 503 | 174 / 0 |
| Elasticsearch 8.11.3 | 4 | 34 | 94 / 14 / 0 | 146 | 167 | 38 / 0 |

Counts come from SARIF rule properties `cvssV3_severity` and result entries, without
suppressing unfixed/base-image findings. Rule IDs may alias the same underlying issue
(e.g. CVE/GHSA); counts are neither deduplicated independent vulnerabilities nor proof of
exploitation. A reported package fix does not identify a compatible rebuilt image/digest.
Database snapshot version was not exposed by the command; retained SARIF, logs and SHA-256
provide reproducibility of this observation, not a permanently current advisory view.

## Runtime scope and remediation groups

No candidate engine container has been started. Intended RAGFlow scope is private MySQL
metadata, Elasticsearch search, Silo S3 storage and Valkey cache/queue. This observation
establishes no reachable deployed service today; it does not establish safe future startup.
The reports contain no artifact path map or call graph, and package presence cannot prove
which binary loads a component. All runtime reachability below is pending validation.

- **Potential request-path libraries:** Elasticsearch Netty, Jackson, JOSE and crypto
  components need enabled protocol/plugin and load-path verification. Critical report hints
  include netty-handler 4.1.94.Final -> 4.1.137.Final and bc-fips 1.0.2 -> 1.0.2.7. Use a
  vendor-built supported Elasticsearch release, never replace individual bundled JARs.
- **Optional parsing/notification mechanisms:** Elasticsearch Tika 2.7.0 has Critical
  CVE-2025-54988/CVE-2025-66516 with reported 3.2.2 fixes. Silo amqp091-go 1.10.0 has three
  Critical rules with reported 1.13.0 fixes. The intended S3/search scope does not require
  AMQP notification or ingest attachment parsing, but no runtime configuration/load-path
  evidence currently proves they are unreachable. Absence from the intended feature list
  is not a vulnerability exception or permission to enable them later.
- **Compiled/runtime and base packages:** Silo Go stdlib 1.26.5 has a Critical rule with
  reported 1.26.6 fix. MySQL's six Critical rules all match Go stdlib 1.18.2; the report
  does not identify its executable or prove this is the mysqld request path. Treat these
  as unresolved bundled-binary findings, not six demonstrated database-server exploits.
  MySQL High matches also span OS/Python/crypto libraries and need owner/vendor review.
- **Reported unfixed items:** Valkey has three High rules without fixes (gcc/zlib family),
  plus pcre2 and OpenSSL High fixes reported as 10.46-1~deb13u3 and 3.5.7-1~deb13u3.
  Silo has seven C/H rules without reported fixes, including inherited MinIO identity and
  base-library matches. Fork/version identity and distribution backports require primary
  vendor evidence; neither name matching nor a newer-looking version proves unaffectedness.

Retained `scout-offline-triage.json` lists each C/H rule, package PURL, reported fix and
Scout advisory link; it is ignored generated evidence, not a replacement for vendor
advisories, license/provenance review or exact-image qualification.

## Exceptions and local cleanup warnings

MySQL CLI printed `4 exceptions obtained`. No SARIF result contains a `suppressions`
array, and exception identities/justifications were not included. No `--ignore-suppressed`
flag was used. Do not claim four risks were accepted or subtract four from the counts;
exception content and applicability remain unknown, and no new account/organization query
was made to retrieve them.

Valkey, Silo and Elasticsearch reported failure deleting a local temporary image archive
because another process held the file. Each command exited 0 and wrote parseable SARIF;
this warning does not itself invalidate the completed match, but retains temporary disk
usage and leaves cleanup unresolved. No manual deletion, cache cleanup or lock workaround
was attempted. Docker background analysis settings remain unknown; the previously rejected
full settings-store read was not retried.

## Minimum next decision package

Do not promote or start these candidates on these scan results alone. Prepare a bounded
replacement-candidate review, retaining the five-service architecture and public adapter
contracts: vendor-supported rebuilt MySQL, Elasticsearch, Silo and Valkey images with fixed
bundled libraries where available. Selection still needs official release/advisory and
RAGFlow compatibility evidence, exact linux/amd64 manifest digest, source/binary provenance,
licenses/NOTICE/SBOM, fresh scan and regression/restore evidence. No replacement version or
hash is nominated without verifying those official sources; advisory package fix numbers
above are not approved image versions. Unfixed or unreachable claims need explicit justified
acceptance by the dependency owner. No lockfile, candidate promotion or package substitution
was made during this offline analysis.

Evidence: `.local/s6-instance-attachment-20261005/{valkey,silo,mysql,elasticsearch}.sarif.json`,
per-image `*-scout.txt`, `scout-summary.json` and `scout-offline-triage.json`.
Model/provider authorization, real SSO, human visual and PROD gates remain independent.


RAGFlow acquisition follow-up: the approved temporary 8 GB memory attempt stopped before
pull because effective default swap became 2 GiB instead of the required 4 GiB. Original
config absence was restored, but Docker Desktop restart then failed on its local Inference
manager listener. Task PG backups are verified and retained; original-container restore
is pending Docker recovery. See `S6-instance-attachments.md`; no fifth scan was performed.
