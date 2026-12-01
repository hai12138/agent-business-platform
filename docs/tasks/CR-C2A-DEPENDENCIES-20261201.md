# CR-C2A-DEPENDENCIES-20261201: process-analytics dependency onboarding

Approved by the user on 2026-12-01 (STAGE-C2-DESIGN-20261201 section 11, item 1 and 2).

## Direct additions

| Package | Version | License | Published | Source |
|---|---|---|---|---|
| metricflow | 0.213.0 | Apache-2.0 | 2026-09-10 | https://pypi.org/project/metricflow/0.213.0/ |
| sqlglot | 30.31.0 | MIT | 2026-11-10 | https://pypi.org/project/sqlglot/30.31.0/ |
| echarts | 6.1.0 | Apache-2.0 | 2026-05-19 | https://www.npmjs.com/package/echarts/v/6.1.0 |

## Locked transitive additions

Python (`apps/api/uv.lock`, resolved with `--exclude-newer 2026-11-24`, so every package is at
least 7 days old; existing package versions are unchanged, including pydantic): attrs 26.1.0,
importlib-metadata 10.2.0, jinja2 3.1.6, jsonschema 4.26.0, jsonschema-specifications 2025.9.1,
lazy-importer 0.1.0, markupsafe 3.0.4, more-itertools 10.8.0, python-dateutil 2.9.0.post0,
pyyaml 6.0.4 (published 2026-11-20), rapidfuzz 3.14.6, referencing 0.37.0, rpds-py 2026.9.1,
six 1.17.0, tabulate 0.10.0, zipp 4.1.2. npm (`pnpm-lock.yaml`): zrender 6.1.0
(BSD-3-Clause, 2026-05-04), tslib 2.3.0 (0BSD, 2021-06-11).

The lock file was rewritten by uv 0.13.1 (lock revision 3 to 5, `upload-time` metadata added to
existing entries); artifact hashes of existing packages are unchanged.

## Evidence

- `third_party/evidence/c2a/sbom-c2a-added-packages.cdx.json`: CycloneDX 1.5 inventory of the 21 added packages (lock hashes, npm integrity, publish times).
- `third_party/evidence/c2a/osv-querybatch-request.json` / `osv-querybatch-response.json`: public OSV batch query for the 21 name+version pairs; no vulnerability records returned at check time (2026-12-01). This is not a release-wide audit.
- `third_party/evidence/c2a/licenses/`: installed LICENSE/NOTICE files with `SHA256SUMS`. None of the Python packages ships a NOTICE; Apache ECharts ships a NOTICE and a bundled `licenses/` directory.

## Bounds

Backend analytics use only; the model never submits SQL. Charts render in the web app. No existing
behaviour changes; rollback is removal of the three direct pins and the lock entries.
