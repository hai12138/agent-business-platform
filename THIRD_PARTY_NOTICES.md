# Third-party notices

This engineering baseline records direct third-party dependencies and their provenance. It is an engineering inventory, not legal advice. Distribution owners must preserve the upstream license and notice materials required by each dependency and regenerate a full transitive SBOM for every release.

## Frozen architecture dependencies

- **Flowable OSS Engine 8.0.0** — Apache License 2.0. Preserve license and notice obligations. The Flowable name and marks are not granted by Apache-2.0; do not imply official endorsement.
- **bpmn-js 18.28.0** — bpmn.io license. The bpmn.io watermark and link must remain visible, unmodified, and unobscured. Full de-branding requires separate written permission or licensing.
- **DeepSeek Harness 0.1.6-alpha.2** — MIT License. DSH Core is not modified by this repository.
  GATE-DSH-01 preserves its complete LICENSE and THIRD_PARTY_NOTICES inside the standalone archive,
  plus original Cordis, Cosmokit and Schemastery vendor LICENSE files. Actual bundled inputs and
  versions are in the archive provenance and `services/dsh-gateway/artifact.lock.json`; the full
  upstream notices also describe optional components NOT shipped in this bounded artifact.
  Build-only esbuild 0.28.1 / @esbuild/win32-x64 0.28.1 are MIT and not runtime dependencies.
  S5's separate forwarding Gateway 1.1.0 retains the same exact licensed closure and original
  notices; its source/blob/artifact provenance is in `services/dsh-gateway/forwarding/artifact.lock.json`
  and the packaged provenance.json. The original 1.0.0 pin and license record remain unchanged.
  The approved Linux x64 forwarding target has a separate artifact/payload pin in
  `services/dsh-gateway/forwarding/linux/artifact.lock.json`, preserving the same DSH
  notices and MIT workspace closure. Its build-only @esbuild/linux-x64 0.28.1 package
  is MIT and is not included in the runtime ZIP. Node and Debian notices belong to
  their separate pinned image; no image-security acceptance is implied by this notice.
- **Keycloak 26.7.4** — Apache License 2.0. Configuration belongs to the platform deployment; no upstream core fork is created.
- **PyCasbin 1.43.0** — Apache License 2.0. The platform owns its authorization model, policy, interface, and tests.
- **SimpleEval 1.0.8** — MIT License. Verified PyCasbin transitive dependency; preserve its MIT notice. Only the adapter's fixed model is evaluated, never user-supplied matcher expressions.
- **PostgreSQL 16.15** — PostgreSQL License. The development image is locked separately in `infra/images.lock`.

## Candidate dependencies

CR-S6-MODEL-PERSISTENT-KEY-003 adds **PyCA cryptography 50.0.2**, licensed under
Apache-2.0 OR BSD-3-Clause. Preserve its LICENSE, LICENSE.APACHE and LICENSE.BSD.
Its locked closure adds **cffi 2.1.1** (MIT-0) and **pycparser 3.11** (BSD-3-Clause);
preserve both distributed LICENSE files. No upstream code is modified. Platform wheels
and source hashes are recorded in `apps/api/uv.lock`; distribution must also preserve
notices for the wheel's bundled native components. The local test SBOM, exact installed
license hashes and public OSV query are evidence for this addition, not a release-wide audit.

STAGE-C2-DESIGN-20261201 section 11 adds **metricflow 0.213.0** (Apache-2.0), **sqlglot 30.31.0**
(MIT) and their locked transitive closure for process-data analytics: attrs, importlib-metadata
(Apache-2.0), jinja2 (BSD-3-Clause), jsonschema, jsonschema-specifications, lazy-importer
(Apache-2.0), markupsafe (BSD-3-Clause), more-itertools, python-dateutil (BSD-3-Clause OR
Apache-2.0), pyyaml, rapidfuzz, referencing, rpds-py, six, tabulate and zipp. None of the Python
packages ships a NOTICE file; preserve each distributed LICENSE (copies and SHA-256 sums are in
`third_party/evidence/c2a/licenses/`). It also adds **Apache ECharts 6.1.0** (Apache-2.0) with
**zrender 6.1.0** (BSD-3-Clause) and **tslib 2.3.0** (0BSD). The Apache ECharts NOTICE
("Apache ECharts, Copyright 2017-2026 The Apache Software Foundation. This product includes software
developed at The Apache Software Foundation") and its bundled `licenses/` directory must be preserved
in redistributed web bundles. The unchanged exact artifacts are in `apps/api/uv.lock` and
`pnpm-lock.yaml`; the transitive SBOM and OSV query are in `third_party/evidence/c2a/`. No upstream
code is modified.

STAGE-D-DESIGN-20261202 adds the agent browser sandbox: **playwright 1.65.2** (PyPI client, Apache-2.0) with
its locked transitive **greenlet 3.5.6** (MIT AND PSF-2.0), and the image
`mcr.microsoft.com/playwright:v1.65.2-noble` (pinned by digest) extended with the npm packages **playwright**
and **playwright-core 1.65.2** (Apache-2.0). The Playwright NOTICE ("Playwright, Copyright (c) Microsoft
Corporation. This software contains code derived from the Puppeteer project, Copyright 2017 Google
Inc.") must be preserved with any redistributed sandbox image, as must the ThirdPartyNotices files. The image
bundles Chromium (Google Chrome for Testing 159.0.8154.6; its full third-party license list is
`third_party/evidence/d1/licenses/image-chromium-headless-shell-LICENSE`, plus the Widevine notice) and Node.js
26.14.0 (MIT, `image-nodejs-copyright`); distribution of the image must carry these notices. The unchanged exact
artifacts are in `apps/api/uv.lock`, `infra/browser-sandbox/package-lock.json` and `infra/images.lock`; the
SBOM and OSV query are in `third_party/evidence/d1/`. No upstream code is modified.

LiteLLM and RAGFlow are recorded only as `candidate_pin`. No version, commit, artifact, license conclusion, or production use is approved by S0.

## Release procedure

Before distribution, collect the exact upstream LICENSE/NOTICE files for the promoted dependency snapshot, generate npm/Python/container SBOMs, compare them with `LICENSE_INVENTORY.md`, and attach the results to the release evidence. A mirror must copy artifacts by digest without rewriting them.


## Current-local document extraction

The approved local completion plan L04 uses **pypdf 6.21.4**, BSD-3-Clause, from
[the upstream PyPI release](https://pypi.org/project/pypdf/6.21.4/). Preserve its distributed
LICENSE and copyright notice when packaging. The exact wheel and source hashes are recorded
in the manifest and Python lock. No optional extra, OCR, password decryption, or upstream
modification is included; Python 3.12 needs no additional runtime dependency for this package.
