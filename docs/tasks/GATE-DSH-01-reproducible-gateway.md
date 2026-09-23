# GATE-DSH-01 — Reproducible Gateway and Runtime Boundary

Start: S4 `e27eda48279de3caaaf5e4828b78d2582d6c031c`.
Branch: `codex/gate-dsh-01-reproducible-gateway`.
Status: FAIL — implementation/acceptance in progress; not a gate pass.

The explicit task authorizes formal Gateway/Adapter/wire/build/test/provenance work only.
Keep DSH `dsh-v0.1.6-alpha.2`, commit `ddefc45fbc7f8e46dd73185e68295696d1297887`, Core untouched.
No S5, Agent Builder/Router/Conversation, new production dependencies, S1–S4 domain changes,
Figma changes, push or PR. Existing Business Capability Query/Action schema remains unchanged.

Start gate read: AGENTS, canonical baselines, CONTEXT/PROJECT_STATUS, ADR 0001–0007, Phase 3
DSH records, S4 acceptance, contracts, gateway placeholder, manifest/license/notices. Apply
P0 > Figma > contracts > code > fixtures > assumptions. Exact source/tag verified; upstream clean.
All 32 pre-existing dirty/untracked files are protected, hashed and remain unstaged: PROJECT_STATUS,
two Phase 3 task records and spikes. Third-party checkout/artifacts stay under ignored `.local`.

User confirmed tests through build/verification CLI, standalone HTTP/SSE Gateway, public
DshRuntimeAdapter and S4 Provider/runtime seam, with unchanged regressions; no private internals.

## Checkpoints

1. Deterministic archive, source/lock/runtime provenance, independent rebuild and standalone health.
2. Versioned fail-closed wire, signed execution context, real ToolRuntime Query/Action/structured
   result, lifecycle SSE, error/empty/timeout/soft/hard cancellation and isolation.
3. Platform Adapter normalization and S4 public runtime compatibility; existing SDK contracts.
4. Inventory/notices, installation/runbook, regression, core/protected-work checks and local handoff.

Package direct ToolRuntime public entrypoints as independently runnable JavaScript; no tsx at
runtime. Only existing locked build tools may be used. Agent-session and true token-delta behavior
are not inferred from this gate. Any new dependency or frozen-boundary conflict requires a stop.
