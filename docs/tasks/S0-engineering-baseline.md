# Phase 4 / S0 — Engineering Baseline

## Goal

Establish the reproducible repository, dependency, local infrastructure, CI, and architecture-decision baseline required before S1. This task does not implement product business behavior.

## Starting state and protected work

- `main`, `origin/main`, and the starting HEAD were all `7f53e454a567b5706978ab6e379c58199e984aed`.
- Work began on local branch `phase4/s0-engineering-baseline`.
- Pre-existing changes in `docs/PROJECT_STATUS.md`, `docs/tasks/PHASE3-SPIKE2-dsh-runtime-adapter.md`, `docs/tasks/PHASE3-SPIKE3-keycloak-platform-user-casbin.md`, and `spikes/` were treated as user work and were not overwritten, staged, or committed.
- Spike 1 evidence remains on local branch `spike/flowable-bpmn-js` at `8d1c5f6945bfb4e3da2ff2a097e31bb911a2f1bc`.

## Acceptance criteria

1. Required repository roots exist and contain ownership/boundary guidance.
2. React + TypeScript + Vite and FastAPI baselines have exact direct versions and reproducible lockfiles.
3. PostgreSQL, Keycloak, and Flowable local services use immutable `linux/amd64` image digests and separate databases/credentials/volumes.
4. `.env.example` contains placeholders only; real `.env` remains ignored.
5. CI runs lint, typecheck, unit tests, builds, lock consistency, immutable-action, floating-version, and Compose checks.
6. Seven ADRs record the frozen Workflow, DSH, Identity, Authorization, PostgreSQL, Versioning, and Business Capability decisions.
7. Phase 3 evidence is referenced without copying POC implementation into production modules.
8. `python tools/validate_s0.py` reports `PASS`, `PASS_WITH_LIMITATIONS`, or `FAIL` and exits non-zero only for failure.

## Hard boundaries

- Do not modify DSH Core.
- Do not access Flowable `ACT_*` tables or expose Flowable credentials to the browser/business modules.
- Do not equate Platform User ID with Keycloak `sub`.
- Do not put Permission or Business Rule content in prompts.
- Do not add business semantics or unapproved middleware.
- Do not use `latest`, `^`, `~`, open version ranges, or mutable CI action tags.

## Evidence

- Spike 1: `git show spike/flowable-bpmn-js:spikes/flowable-bpmn-js/docs/RESULTS.md`
- Spike 2: `spikes/business-capability-dsh-runtime-adapter/docs/RESULTS.md`
- Spike 3: `spikes/identity-access-keycloak-casbin/docs/RESULTS.md`

## Result

Status: `PASS_WITH_LIMITATIONS`

### Verification completed

- `pnpm install --frozen-lockfile` — PASS; lock is current.
- `pnpm run ci` — PASS; ESLint, TypeScript, one Vitest test, and the Vite production build completed.
- `uv lock --project apps/api --check` and `uv sync --project apps/api --locked --all-groups` — PASS; lock is current.
- `uv run --project apps/api ruff check apps/api tests tools` — PASS.
- `uv run --project apps/api mypy apps/api/agent_platform_api apps/api/tests` — PASS.
- `uv run --project apps/api pytest` — PASS; two tests passed.
- `python tools/validate_s0.py` — PASS_WITH_LIMITATIONS; all enforceable checks passed.
- `docker compose --env-file .env.example -f infra/compose.yaml config --quiet` — PASS.
- Runtime smoke — three digest-pinned PostgreSQL containers became healthy and returned the expected isolated database/user pairs; digest-pinned Keycloak `26.7.4` served OIDC discovery successfully.
- Smoke-test containers and network were removed after verification; the three named development data volumes were retained.

### Recorded limitations

1. The organization registry destination is not yet supplied, so mirror targets remain pending.
2. LiteLLM and RAGFlow remain non-consumable `candidate_pin` entries with no fabricated versions.
3. DSH needs a reproducibly packaged gateway artifact and output hash before formal runtime integration.
4. The pinned Flowable REST image manifest and Compose configuration were verified, but its runtime smoke did not complete because one image layer stalled during download. Spike 1 remains the execution evidence for Flowable `8.0.0`; rerun the full Compose smoke when the image is locally available.

### S1 entry recommendation

S1 may begin for repository-, web-, API-, contract-, and database-foundation work that respects these ADRs. Flowable integration work must first complete the pinned REST-image smoke, and DSH integration work must first satisfy the packaged-gateway artifact gate. Candidate middleware remains out of scope.
