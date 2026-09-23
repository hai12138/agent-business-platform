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
| Uvicorn | 0.53.0 | BSD-3-Clause | Local ASGI runtime |
| Psycopg / psycopg-binary | 3.3.6 | LGPL-3.0-only | PostgreSQL repository/test driver and governed external PostgreSQL Provider Adapter (CR-S4-001 A3); pins/artifact hashes unchanged |
| pytest | 9.1.1 | MIT | Python tests |
| Ruff | 0.16.8 | MIT | Python linting |
| mypy | 2.3.1 | MIT | Python type checking |

LiteLLM and RAGFlow are absent because S0 does not approve an artifact. Their licenses and complete dependency trees must be verified when a candidate is proposed.
