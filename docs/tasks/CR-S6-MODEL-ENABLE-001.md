# CR-S6-MODEL-ENABLE-001 — explicit TEST model re-enable

Status: APPROVED option A by explicit Human reply on 2026-10-11: “批准变更单 A（独立启用权限及确认流程）”. The 2026-10-11 Human request
asks to fix model selection and provide a Human-confirmed re-enable action; this
original code approval does not authorize actual data or permission changes.
Selection and action-target repairs proceed independently under existing authority.

Subsequent bounded rollout approval on 2026-10-11 separately authorized verified backup/
isolated restore, only migration 0069, and one exact TEST enable grant for the named
existing Human and first disabled model. That rollout is complete; no model was enabled
and no credential permission was granted. See
[the rollout record](S6-model-enable-rollout-20261011.md) for evidence and retained gates.

## Conflict and exact sources

`contracts/model-governance.v1.md`, Identity and closed content, explicitly says
"No enable/delete." `migrations/platform/0048_model_registry.up.sql`, draft_guard,
rejects `(OLD.disabled AND NOT NEW.disabled)`. The existing permission catalog has
read/create/update/disable/test_connection, with no enable action. A frontend-only
button cannot implement this transition. Ordinary metadata save must continue to
preserve disabled state. The existing disabled record and all historical facts stay
unchanged. This is a state/contract/permission extension, not a browser cache defect.

AGENTS.md and `docs/baseline/EXECUTION_PROTOCOL.md` require an approved Change Request
before changing these frozen boundaries. That approval now authorizes only the bounded implementation and disposable tests below.

## Approved option A

- TEST only: add independently granted Human Platform `model_registry/enable`, using
  the existing exact resource ID, environment, scope, current authorization and
  security latch. Existing read must also pass. No default grant, ADMIN_ACTIONS or
  role/account mutation. Existing update/disable does not imply enable.
- Add POST `/v1/model-registry/{id}/enable` with closed `expected_revision`, `reason`
  and literal `confirmed: true`. Reject enabled/PROD targets, stale revisions,
  non-Human callers and missing/revoked authority. Never automatically retry a write.
- Preserve stable identity/configuration, append one immutable revision and an atomic
  identity-only `registry.enabled` Outbox event. Keep all previous revisions and
  events; the new record remains unverified and not runtime eligible.
- Use a newly allocated additive migration after checking reserved numbers. Never
  edit/reapply 0048 or consume 0068/S7 drafts. Permit only a validated revision/event
  transition; ordinary metadata/credential writes still cannot re-enable a model.
- The existing model detail shows `启用模型` only for a disabled TEST target, under
  independent advisory permission. Confirmation names the exact model/revision and
  explains that activation does not restore Key material, change exact policy
  bindings, grant egress, qualify a model or call a supplier.

## Affected files and verification

The approved implementation touches the model governance service/repository/
DTO/API, existing authorization catalog/advisory/middleware, additive migration and
runner manifest, client/detail/confirmation components, scoped tests, contract,
Access Control baseline, Figma mapping and this task record. No Figma file, dependency,
secret store, Provider adapter or unrelated module redesign.

Validate two synthetic models (first disabled, second active), explicit selection and
late-response isolation, disabled-to-enabled confirmation, deny/PROD/stale/no-op cases,
atomic revision+Outbox, preserved historical content, default-grant non-expansion,
reload and existing credential/test gates. Use a fresh explicitly authorized disposable
PostgreSQL target for migration tests; do not start an old AMD database or migrate the
manual platform as part of a code-only approval. Scoped API/Web tests, types/lint,
build, browser and baseline validation precede the local checkpoint.

## Rollout, rollback and stop

Approval for code and disposable tests is separate from applying a migration to the
actual local platform, granting the new permission or enabling a real model. The Human
selects and confirms the actual record after those separately authorized prerequisites.
Rollback closes the enable action and deploys a compatible enforcing build; preserve
new histories/events, never force an unsafe destructive down. Existing instances,
policies, credential generations and provider reservations remain unchanged.

Decision: option A approved. No second approval is required for ordinary implementation,
review, disposable tests or a local checkpoint. Actual data/grants/service migration
remain outside this original code approval. Execution and validation are recorded in
`docs/tasks/S6-model-selection-enable-20261011.md`.
