# C6 safe configuration closure

Status: **PASS_WITH_LIMITATIONS** for this bounded configuration checkpoint.
Image acquisition is partial; engine/model admission remains BLOCKED.
Start 2026-10-05 at `61fbe13`, branch
`codex/s5-remediation-real-test-delivery`.

## Authority and bounded design

The coordinating user explicitly requested implementation of safe credential-reference
replacement, declared Embedding dimensions/local validation, and budget configuration
with server constraints. Ordinary technical contract changes are delegated under
`V1-reuse-first-execution-plan.md`; CR-S6-001 A1/A2/A3 remains the metadata foundation.
Read AGENTS, baseline Source-of-Truth order and relevant baselines/ADRs, CONTEXT,
protected historical PROJECT_STATUS, current S6 plans, model-governance contract,
Figma implementation mapping, current code and existing test harnesses.

Reuse M01/M03/A02, current metadata PUT with expected revision, exact references,
immutable history, independent current authorization, and the existing projection.
Add an optional `embedding_dimensions` integer (1..65536, Embedding only), a declared
configuration fact rather than provider verification. Absent/null dimensions serialize
as absent so legacy eight-field configurations and their digests remain unchanged.
Existing JSON revision storage needs no migration. Declared dimensions, when supplied,
must match the exact processing descriptor; legacy unspecified drafts stay supported.

The existing edit modal reviews reference replacements explicitly. No credential store,
secret input, lookup, new permission, provider implementation or model test is added.
Existing money strings retain exact precision and explicit currency. Improve input
validation, inheritance/missing-value explanations, and saved-revision projection reasons;
server parent ceilings and currency equality remain authoritative. No invented default
budget, currency conversion, monetary reservation or paid-call authorization.

Alternative rejected: a second configuration API or credential subsystem would duplicate
approved capabilities and cross the secret/permission boundary. A required dimension
would invalidate historical drafts. Runtime enforcement/metering remains outside this
metadata checkpoint; every response stays unverified, unresolved and not eligible.

## Acceptance, protection and stop

- Reference replacement preserves history, uses current grants and optimistic revision,
  and does not rewrite exact consumers or claim credential rotation succeeded.
- Invalid dimensions fail server validation; historical digests remain stable; conflicting
  declared/processing dimensions fail closed without any provider invocation.
- Budget forms expose invalid values and server denials, exact inherited ceilings and
  missing facts. Unsaved input is not presented as server-validated configuration.
- Test domain/serialization, real owned PostgreSQL/HTTP, response decoding, browser forms,
  conflict/revocation, lint/typecheck/build and applicable regression. Transport doubles
  and synthetic identity are labeled; no claim of real SSO or human visual approval.
- Preserve all 41 pre-existing dirty paths and nine archived originals byte-for-byte;
  particularly the four paused model/provider files. No Figma, DSH, dependency, migration,
  security configuration or existing service changes. Evidence stays under ignored
  `.local/s6-model-configuration-20261005/`. Explicit stage and local commit only.
- Stop at this checkpoint. Gate A remains NOT_PASSED; Gate B NOT_STARTED. Actual safe
  credential provisioning, model execution and engine admission remain separately gated.

## Separately approved image acquisition

User approval relayed with timestamp 2026-10-05 00:42:58 UTC: “允许” to downloading
the five exact linux/amd64 candidates in `S6-engine-admission-preflight.md` for inspection,
without startup. Sequential pulls only, initial free disk >=30 GiB, expansion <=30 GiB
and host free memory >=6 GiB; no backend regression concurrently with pulls. Preserve
all existing images, containers and volumes. Record actual local image identity/size and
manifest compressed bytes separately from unknown wire-transfer bytes. No new tools,
account/login, agreements, SBOM/package/metadata upload or Scout scan is authorized.
Read-only help/official data-flow research and demonstrably local inspection are allowed.
This approval does not promote any dependency or authorize engine startup.

## Acquisition result and scanner boundary

Four exact candidates were acquired and inspected locally: matching RepoDigest and
linux/amd64 for Elasticsearch, MySQL, Silo and Valkey. Exact references remain those
in the preflight allowlist; no tag was re-resolved or version substituted.

| Candidate | Manifest compressed layer bytes | Docker inspect Size bytes | Result |
| --- | ---: | ---: | --- |
| Elasticsearch 8.11.3 | 673285089 | 673295258 | ACQUIRED, digest/platform matched |
| MySQL 8.0.40 | 170967197 | 170976977 | ACQUIRED, digest/platform matched |
| Silo RELEASE.2026-08-06T00-00-00Z | 54534076 | 54545302 | ACQUIRED, digest/platform matched |
| Valkey locked :8 digest | 43449746 | 43454501 | ACQUIRED, digest/platform matched |
| RAGFlow v0.27.2 | 3799637237 | unavailable | INCOMPLETE, memory stop |

These are manifest content bytes and daemon-reported content size, **not measured
wire-transfer bytes or unpacked filesystem size**. Docker's image-list displayed sizes
include different storage accounting. Wire transfer, partial RAGFlow bytes and actual
peak extraction working set are unknown. Initial disk free was 227626176512 bytes;
after acquisition it was 213437517824 bytes (about 13.21 GiB lower, including partial
layers and other concurrent host activity). No cleanup was performed.

The first RAGFlow pull stopped when the host-memory bound was crossed; disk growth
was only about 6.7 GiB. After memory recovered to 13449572352 bytes, one retry retained
the same bounds and downloaded the four smaller images first. The second RAGFlow
attempt stopped at 2026-10-05T01:00:39.8491174Z with free memory **4759306240 bytes**
(4.43 GiB), below the 6 GiB stop threshold. Its retry-period disk growth was
6945988608 bytes. No further retry, resource change, engine container or volume creation,
existing-service stop or cleanup was performed. Registry digest verification does not
constitute signature/provenance, license or CVE qualification. GATE-DEP-01 is BLOCKED.

Installed Scout help was read without running analysis. Docker's official
[data-handling document](https://docs.docker.com/scout/deep-dive/data-handling/)
states that local analysis transmits PURLs and layer digests to the Scout platform,
without persistent storage for that local analysis. The `local://` option only prevents
registry fallback; it is not an offline-analysis guarantee. Consequently no `sbom`,
`cves` or `quickview` analysis was executed, and no account, subscription or repository
monitoring was enabled. To use Scout later, separately approve transmitting **only
package URLs and layer digests of these five public candidate images to Docker Scout**;
do not include private/workspace images, business information or runtime environment.
Exact local command behavior/authentication and any further data requirement must still
be checked before executing. Alternatively prepare a separately approved offline tool
and advisory database. Neither alternative is silently authorized here.

Evidence: pull allowlist, per-image logs, first stop record, second resource-stop record,
final-image-inventory.json, installed help, container/volume snapshots, and protection
hashes under the task evidence directory. The first attempt's partial layers are retained.

Automatic approval review rejected a proposed read of the Docker settings store because
the file might contain sensitive configuration and the command would copy matched values
to evidence. The rejected command did not run; no indirect workaround was attempted.
Approval was requested separately to read only Scout/SBOM automatic-analysis switches.
Until resolved, Docker Desktop background-analysis configuration and any automatic
metadata transmission remain **unknown**. The proven claim is no agent-invoked scan,
not a proof of zero Docker-daemon background traffic. This does not block C6 validation.

## Implementation and validation evidence

The registry's existing modal now checks reference syntax, requires acknowledgement of
reference replacement/removal, resets acknowledgement when the reference changes, and
uses the existing expected-revision PUT. It accepts optional bounded Embedding dimensions
and shows their declared/unverified status in the existing detail panel. Changing to a
non-Embedding type removes that inapplicable declaration. Old exact consumers remain
unchanged. Server/API/JSON persistence preserve absent dimensions and historical hashes.

Policy forms validate quantities and decimal-string/currency pairs before sending, retain
exact monetary precision, explain unset/inherited/zero budgets, and show server projection
reasons and its saved revision. Unsaved edits disable “检查已保存配置”. Projection budget
labels are human-readable; 409 points to revision/reference/parent ceiling/currency checks
without guessing which condition failed. The server rejects currency mismatch and even
one-millionth monetary widening against the exact parent. No new quota/metering or
runtime scheduler is claimed. All configured models/policies remain non-effective.

Commands/evidence under the task evidence directory:

- `docker exec ... python -m pytest -o addopts= -q -p no:cacheprovider
  tests/test_model_governance_domain.py tests/test_model_governance_http.py
  tests/test_content_admission_postgres.py`: **63 passed, 41.31 s**; actual owned PG/TCP
  HTTP, synthetic external identity only. Scope includes invalid dimensional input,
  immutable history, exact old serialization/hash, replacement/stale writer/revocation,
  amount precision/parent budget denial, declared-processing dimension mismatch and
  unchanged default unavailable qualification.
- `pnpm --filter @agent-business-platform/web test`: **80 files / 487 tests passed**.
- Frontend lint and final build/typecheck passed. Existing >500 kB chunk warning remains;
  no bundling/dependency refactor in this bounded task.
- Scoped Ruff and strict mypy (`--follow-imports=silent`): **6 files passed** each.
- `python tools/validate_baseline.py`: PASS; `python tools/validate_workflow_boundary.py`:
  PASS, 978 files. No baseline or manifest changed.
- Final `tools/frontend-s6-model-metadata-browser.cjs`: **10 check groups passed** at
  `.local/s6metadata-20261004/browser-1791162410344-7fea6c91/`. Actual App/form/client with
  explicit public HTTP transport doubles, existing installed Edge/Playwright, owned
  loopback Vite only; no database/browser SSO/provider integration claim. Checks cover
  create/reload, dimension rejection, reference acknowledgement reset, exact decimal
  persistence, saved-vs-unsaved projection, 409, stale identity and 403 editor clearing.
  Screenshots inspected by the implementation agent; human visual approval remains open.

Full applicable backend regression: **1536 passed in 683.19 s (11:23)**, ten additional
backend cases over the preceding 1526 checkpoint. Command: `docker exec` the verified
owned runner, `PYTHONDONTWRITEBYTECODE=1`, repository API/test paths in `PYTHONPATH`,
`python -m pytest -o addopts= -q -p no:cacheprovider`, with four `--ignore=tests/...`
arguments for the paused groups `test_provider_boundary.py`, `test_provider_http.py`,
`test_deepseek_protocol.py` and `test_agent_model_policy.py`. Focused tests overlap it;
do not add those counts as independent coverage. No provider or paid-model call occurred.

## Handoff and next ready

All 41 protected dirty paths and nine archived originals match their starting hashes.
Only the 16 explicitly listed task paths were staged: three backend source files,
three backend test files, five frontend source/test files, the browser harness, contract,
Figma implementation mapping, task record and V1 execution-plan pointer. The full staged
diff and names were reviewed. Evidence/source hashes and the resulting commit identity
are retained locally; no push or PR. All 19 existing container identities and the one
named volume remain present; no engine container was created. The owned browser Vite
is closed. No protected provider implementation, dependency, migration, formal Figma,
DSH or security setting was modified. No unresolved product/source conflict was found.

Limitations: public HTTP browser doubles and synthetic external identity are not real
SSO; screenshots are not human visual approval; budgets are draft constraints, not
runtime metering; dimensions/references are declared/unresolved, not provider evidence.
Actual secure credential provisioning, permitted provider/endpoint/region/data/spend,
real model validation, real engine qualification, RAGFlow acquisition/resource margin,
Scout metadata transmission and PROD remain separate gates. Gate A **NOT_PASSED**,
Gate B **NOT_STARTED**. Docker automatic-analysis state remains unknown pending the
separate narrowed read approval described above.

Next ready: independent C4 contextual Attachment can be scoped against current contracts;
do not start it automatically. For engine work, resolve the resource/acquisition and
scanner-data decisions first; do not stop old services, relax security or repeat large
pulls automatically. Stop after this handoff.
