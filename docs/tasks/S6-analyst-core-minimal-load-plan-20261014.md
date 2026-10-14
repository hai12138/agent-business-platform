# Analyst core minimum local load plan

Execution update: the Human subsequently approved this exact plan. It was loaded and
API restarted at 2026-10-14 15:39 Asia/Shanghai; see the
[local load record](S6-analyst-core-local-load-20261014.md) for acceptance, explicit
one-hour manual window and limitations. The text below retains the original review
scope; its earlier offline-only status is historical, not the current deployment state.

Scope: CR-S6-ANALYST-CORE-002. This plan is a reviewable future action, not deployment
authority. Current task is offline only. Keep pinned DSH `ddefc45fbc7f8e46dd73185e68295696d1297887`.
The running API remains at `376d57e`; development base is `bbb394f` (only status/task
documents differ between those commits). Current real activation has expired; do not
renew it, change its account/egress/window or issue a request as part of loading code.

## Exact production overlay

The [review-only runtime manifest](S6-analyst-core-runtime-manifest-20261014.json)
records SHA-256 for all 19 artifacts below. Check these against the accepted checkpoint
before loading; it is not permission to copy them into the running platform.

Ten Python sources, relative to the reviewed clean release:

- `apps/api/agent_platform_api/analyst/domain.py`
- `apps/api/agent_platform_api/analyst/provider_service.py`
- `apps/api/agent_platform_api/analyst/provider_worker.py`
- `apps/api/agent_platform_api/analyst/service.py`
- `apps/api/agent_platform_api/persistence/analyst_repository.py`
- `apps/api/agent_platform_api/provider_boundary.py`
- `apps/api/agent_platform_api/provider_execution/configured_model.py`
- `apps/api/agent_platform_api/provider_execution/service.py`
- `apps/api/agent_platform_api/provider_execution/dsh_offline.py`
- `apps/api/agent_platform_api/provider_execution/dsh_transport.py`

Six Web sources:

- `apps/web/src/data/analyst-api.ts`
- `apps/web/src/data/analyst-contract.ts`
- `apps/web/src/data/model-execution.ts`
- `apps/web/src/features/useAnalystInterview.ts`
- `apps/web/src/features/BusinessWorkspace.tsx`
- `apps/web/src/features/AnalystProposalReview.tsx`

DSH runtime: `host-runner.mjs`, `validate_analyst.py` and rebuilt `model-host.mjs` under
`services/dsh-gateway/model-validation/`. Its bundle hash must equal the final accepted
closure evidence; do not build from a different upstream or accept an unpinned bundle.
Bridge TypeScript, tests, test supervisors and evidence are not runtime overlays.

No migration, quota refill, account grant, W04 path, dependency update, external adapter,
RAGFlow replacement or whole-development-tree copy. Keep existing secrets outside the
candidate and outside review evidence. Load API/DSH as one compatible set and Web as
the matching set; restart only the explicitly approved API process. Web refresh/HMR
must be verified by served resource hashes; an additional Web restart needs its own
explicit scope. This document does not execute any restart.

## Preconditions and observable checks

1. Obtain approval for this exact manifest after offline acceptance. Check sole writer,
   in-flight work and actual running paths/SHAs; retain original bytes/hashes for every
   overlaid file and launcher artifact reference. Refuse unrelated dirty-path overlap.
2. Keep provider dispatch closed during loading. No synthetic fixture mode may be
   selected in a product launcher. Do not start saved accepted/unknown work on startup.
3. Verify health, compiled/imported API artifact, served Web modules, pinned DSH bundle,
   and no unexpected process. Check finite counts of admissions/claims/completions and
   existing Draft revisions before/after; they must not increase during code loading.
4. Separately review any future real test activation. Analyst has no Agent policy or
   consumption quota; it retains technical limits, owner/credential/egress validation,
   truthful metering and a selected model. An expired activation is not auto-renewed.
5. Only after that separate approval may the Human exercise natural multi-turn input,
   Proposal review, explicit confirmation, refresh, and separately approved restart
   readback with fictitious data. Offline success does not prove real supplier quality.

## Rollback

Before any new-profile invocation, restore the exact saved production bytes and bundle
reference, then restore only the approved process; no database or receipt rollback.
Verify old hashes/health and unchanged finite ledger counts. Do not use Git reset/clean.

After new-profile records exist, do not blindly load old strict DTOs: they do not know
the optional execution profile/pending Proposal field or expanded result envelope.
Close new dispatch and retain the accepted read-compatible API/DTO and Web decoders
while investigating. A compatibility rollback needs its own reviewed artifact and
readback proof against the retained new records. Never delete unknown/completions,
rewrite history, refund quota or retry an old claim to make rollback appear successful.

## Acceptance authority

See `S6-analyst-core-offline-20261014.md` for the final per-behavior offline result and
limitations. Linux ARM/AMD, real supplier semantics and customer delivery are separate
gates. Do not advance to broader work packages until the real core closure is verified.
