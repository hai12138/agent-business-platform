# Project Status

Last reconciled: 2026-10-15 (backend closure review). V1 is in development and is not
complete. Release scope and acceptance remain governed by `docs/baseline/V1_DOD.md`.

## Completed foundations

- The Windows host and development tools have completed a read-only preflight.
- The empty public GitHub repository was created manually and rechecked before local initialization.
- The local repository has been initialized on `main` for the S0-00B2 baseline.
- Phase 3 Technical Spike 2, Business Capability to DSH Runtime Adapter, completed on its isolated spike branch with verdict `PASS_WITH_LIMITATIONS`.
- The Spike used a fresh repository-local checkout of official DSH `dsh-v0.1.6-alpha.2` at commit `ddefc45fbc7f8e46dd73185e68295696d1297887`; DSH Core remained unchanged.
- The result validates an out-of-process, platform-owned adapter boundary only. It is not formal product implementation.
- Phase 3 Technical Spike 3, Keycloak + Platform User + Casbin, completed in an independent experiment directory with verdict `PASS_WITH_LIMITATIONS`.
- Keycloak `26.7.4` is pinned by immutable image digest; PyCasbin `1.43.0` is pinned by package hash and upstream commit. All 15 automated tests passed.
- The result freezes the V1 authentication/identity/authorization responsibility boundary only. It is not formal product implementation.

## In development

- Stages S1 to S5 and the S6 reuse-first V1 work are implemented in `apps/api`, `apps/web`,
  `services/workflow-adapter` and `migrations/platform` (68 approved platform migrations for a
  fresh install). Per-slice status lives in `docs/tasks/`.
- Domain, authorization, immutability and audit boundaries are broad and test-covered. Evidence
  is synthetic: real model, real channel, real external business systems and human visual
  approval remain pending.
- The model configuration, encrypted TEST credential and default-off owner-only Key reveal
  paths are implemented. Real Provider execution remains gated by its separate admission.

## Known gaps

The current end-to-end gap list is
`docs/reviews/backend-closure-3add19e-20261015/REPORT.md` (items B01 to B19). In summary, with
the default launch configuration the main product chain does not run end to end:

- Workflow dispatch requires an explicit engine file and an admitted local Flowable.
- Ordinary Agent routing, Analyst generation, capability runtime and event delivery are not
  composed by default.
- The resource catalog cannot satisfy every Test Ready dependency (CR proposed). v5 plugin
  execution is approved but not implemented beyond its migration; Calendar remains blocked.
- Migrations 0060 (local notification journal) and 0068 (Agent delivery) are committed and
  tested on a disposable database but are not part of the fresh-install manifest yet. Agent
  delivery has a default-off Query registration hook; no delivery worker or Gateway runs.
- The knowledge engine, WeCom/Feishu channels, S7 release/PROD and full delivery orchestration
  are not implemented or not admitted.

## Not started

- S7 release channel and PROD promotion implementation
- Real enterprise channel integration
- Single-customer delivery orchestration, backup/restore and upgrade/rollback evidence

This status file intentionally excludes computer names, personal filesystem paths, private email addresses, internal network details, credentials, and internal design material.
