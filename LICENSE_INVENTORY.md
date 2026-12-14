# License inventory

This file inventories the S0 direct dependency surface. Exact transitive packages are authoritative in `pnpm-lock.yaml` and `apps/api/uv.lock`; release builds must generate a transitive SBOM and license report from those locks.

| Dependency | Exact version | License | Role |
|---|---:|---|---|
| Flowable OSS Engine | 8.0.0 | Apache-2.0 | Workflow engine behind Adapter |
| bpmn-js | 18.28.0 | bpmn.io | BPMN modeler; visible watermark required |
| DeepSeek Harness | 0.1.6-alpha.2 | MIT | Agent runtime behind DSH Gateway |
| Keycloak | 26.7.4 | Apache-2.0 | Authentication and federation |
| PyCasbin | 1.43.0 | Apache-2.0 | Authorization engine behind platform interface |
| SimpleEval | 1.0.8 | MIT | Exact previously verified PyCasbin transitive dependency; no user expression execution |
| PostgreSQL | 16.15-alpine3.24 | PostgreSQL | Isolated development databases |
| React / react-dom | 19.3.0 | MIT | Web runtime |
| Vite | 8.3.0 | MIT | Web build tool |
| TypeScript | 6.0.3 | Apache-2.0 | Web type checker |
| @vitejs/plugin-react | 6.1.1 | MIT | React build integration |
| ESLint / @eslint/js | 10.11.0 / 10.0.1 | MIT | Web linting |
| typescript-eslint | 8.70.0 | MIT | TypeScript lint support |
| globals | 17.12.0 | MIT | ESLint globals data |
| Vitest | 5.0.1 | MIT | Web unit tests |
| @types/react / @types/react-dom | 19.3.0 / 19.3.0 | MIT | Web type declarations |
| FastAPI | 0.141.1 | MIT | Platform HTTP interface |
| PyCA cryptography | 50.0.2 | Apache-2.0 OR BSD-3-Clause | Approved bounded AES-256-GCM credential encryption; CR-S6-MODEL-PERSISTENT-KEY-003 |
| cffi | 2.1.1 | MIT-0 | Locked cryptography dependency; preserve installed license |
| pycparser | 3.11 | BSD-3-Clause | Locked cffi dependency; preserve installed license |
| pypdf | 6.21.4 | BSD-3-Clause | Local L04 text PDF extraction; no extras |
| Uvicorn | 0.53.0 | BSD-3-Clause | Local ASGI runtime |
| Psycopg / psycopg-binary | 3.3.6 | LGPL-3.0-only | PostgreSQL repository/test driver and governed external PostgreSQL Provider Adapter (CR-S4-001 A3); pins/artifact hashes unchanged |
| metricflow | 0.213.0 | Apache-2.0 | Process-data analytics SQL compiler (STAGE-C2-DESIGN-20261201 §11); CR-C2A evidence |
| sqlglot | 30.31.0 | MIT | Analytics SQL parsing and permission injection |
| echarts | 6.1.0 | Apache-2.0 | Web chart rendering; NOTICE retained |
| zrender | 6.1.0 | BSD-3-Clause | Locked echarts dependency |
| tslib | 2.3.0 | 0BSD | Locked echarts/zrender dependency |
| qrcode | 1.5.4 | MIT | Web QR rendering for the WeChat ClawBot bind pages (CR-CHANNEL-CLAWBOT-20261208) |
| dijkstrajs, pngjs, yargs (15.4.1) and helpers | 1.0.3, 5.0.0, 15.4.1 | MIT | Locked qrcode dependencies |
| attrs | 26.1.0 | MIT | Locked metricflow/sqlglot transitive dependency; preserve installed license |
| importlib-metadata | 10.2.0 | Apache-2.0 | Locked metricflow/sqlglot transitive dependency; preserve installed license |
| jinja2 | 3.1.6 | BSD-3-Clause | Locked metricflow/sqlglot transitive dependency; preserve installed license |
| jsonschema | 4.26.0 | MIT | Locked metricflow/sqlglot transitive dependency; preserve installed license |
| jsonschema-specifications | 2025.9.1 | MIT | Locked metricflow/sqlglot transitive dependency; preserve installed license |
| lazy-importer | 0.1.0 | Apache-2.0 | Locked metricflow/sqlglot transitive dependency; preserve installed license |
| markupsafe | 3.0.4 | BSD-3-Clause | Locked metricflow/sqlglot transitive dependency; preserve installed license |
| more-itertools | 10.8.0 | MIT | Locked metricflow/sqlglot transitive dependency; preserve installed license |
| python-dateutil | 2.9.0.post0 | BSD-3-Clause OR Apache-2.0 | Locked metricflow/sqlglot transitive dependency; preserve installed license |
| pyyaml | 6.0.4 | MIT | Locked metricflow/sqlglot transitive dependency; preserve installed license |
| rapidfuzz | 3.14.6 | MIT | Locked metricflow/sqlglot transitive dependency; preserve installed license |
| referencing | 0.37.0 | MIT | Locked metricflow/sqlglot transitive dependency; preserve installed license |
| rpds-py | 2026.9.1 | MIT | Locked metricflow/sqlglot transitive dependency; preserve installed license |
| six | 1.17.0 | MIT | Locked metricflow/sqlglot transitive dependency; preserve installed license |
| tabulate | 0.10.0 | MIT | Locked metricflow/sqlglot transitive dependency; preserve installed license |
| zipp | 4.1.2 | MIT | Locked metricflow/sqlglot transitive dependency; preserve installed license |
| playwright (PyPI) | 1.65.2 | Apache-2.0 | Remote client of the agent browser sandbox (STAGE-D-DESIGN-20261202); CR-D1 evidence |
| greenlet | 3.5.6 | MIT AND PSF-2.0 | Locked playwright transitive dependency; preserve installed licenses |
| playwright / playwright-core (npm) | 1.65.2 | Apache-2.0 | Sandbox image server, installed from infra/browser-sandbox/package-lock.json; NOTICE retained |
| Playwright browser image | v1.65.2-noble | image components under their own licenses | Pinned by digest; Chromium 159.0.8154.6 (BSD-3-Clause and bundled third-party licenses) and Node.js 26.14.0 (MIT); license files in third_party/evidence/d1/licenses/ |
| pytest | 9.1.1 | MIT | Python tests |
| Ruff | 0.16.8 | MIT | Python linting |
| mypy | 2.3.1 | MIT | Python type checking |
| LiteLLM (Python) | 1.112.2 | MIT | Model gateway library; transitive packages and licenses listed in docs/tasks/CR-MODEL-GATEWAY-LITELLM-20261214.md |

RAGFlow is absent because S0 does not approve an artifact. Its license and complete dependency tree must be verified when a candidate is proposed.

## GATE-DSH-01 artifact closure

The standalone archive's `provenance.json` records the full bundled source closure and every Git
blob identifier. All 13 packages below come from the unchanged frozen DSH commit, not new npm runtime
dependencies. Runtime requires Node 24.13.0 separately; no npm install is performed at runtime.

| Bundled package | Version | License |
|---|---|---|
| @deepseek-ai/cordis | 4.0.2 | MIT; preserved vendor LICENSE |
| @deepseek-ai/cosmokit | 1.8.3 | MIT; preserved vendor LICENSE |
| @deepseek-ai/schemastery | 3.18.2 | MIT; preserved vendor LICENSE |
| @deepseek-ai/dsh-brand, dsh-llm, dsh-sandbox, dsh-scope, dsh-system-prompt | 0.1.6-alpha.2 | MIT; preserved DSH LICENSE |
| @deepseek-ai/dsh-timeout, dsh-tools, dsh-typert-protocol, dsh-util-crypto, dsh-util-values | 0.1.6-alpha.2 | MIT; preserved DSH LICENSE |

Build-only esbuild and @esbuild/win32-x64 0.28.1 are already pinned in the frozen upstream pnpm
lock. Their actual downloaded archive SHA256 values are recorded in
`services/dsh-gateway/artifact.lock.json`; bootstrap also verifies locked SHA512 integrity.
Both are MIT, excluded from the runtime ZIP. Preserve their packaged licenses if redistributing
the offline build kit. The SDK-only test dependency tree is likewise not bundled. Node's own
distribution/third-party notices remain required when delivering Node alongside this ZIP.

## S5 forwarding Gateway 1.1.0

The separately built forwarding artifact retains all 13 exact packages and licenses above, the same
frozen DSH Core commit and existing build-only archives. No npm/Python dependency is added or upgraded.
Its actual package/source/blob/license closure is embedded in provenance.json and pinned by
`services/dsh-gateway/forwarding/artifact.lock.json`. Two independently restored offline builds were
byte-identical: archive SHA-256 `49faffa334389029be1de42946a1ae73fe130cd08ea509bc01384555461163fc`;
content-manifest SHA-256 `fd1dab0ecf95de844cab0b2b474a2fba14d8653ca311e070fb02d32183404c05`.
The 1.0.0 archive/provenance remain retained separately. Distribution must preserve the same DSH,
vendor and Node license/notice obligations; this TEST integration artifact is not PROD approval.

## S5 approved Linux forwarding target

CR-S5-RMD-001 A2 approves the separate Linux x64 target. Its 13-package DSH MIT
closure and original notices are retained; the original Windows pins stay intact.
`services/dsh-gateway/forwarding/linux/artifact.lock.json` records the actual two-build
archive/payload hashes. Build-only @esbuild/linux-x64 0.28.1 declares MIT, is checked
against the approved SHA-512 and measured SHA-256, and is excluded from the runtime ZIP.
Preserve esbuild/Node/image license materials when distributing their separate build
or runtime packages. The pinned Node image's OS inventory and security scan are retained
in the S5 task evidence; vulnerability findings are not a clean-security or PROD claim.
