# CR-S6-C5-003 — independently governed notification Channel references

Status: **PROPOSED — authority decision required**, 2026-10-08.
No permissions, migration, routes, Channel records or worker are implemented by this CR.
Current implementation checkpoint: `a4adf02`; Calendar research checkpoint: `3e0b0b1`.
Approved CR-S6-C5-001 A1–A3 remains effective and is not being resubmitted.

## Concrete gap and authority boundary

The approved notification contract requires exact Channel references and current
availability. Current `ResourceKind.CHANNEL` exists only as a reference kind. There is
no authoritative Channel store/catalog/owner boundary; `PostgresModelingResourceCatalog`
has ROLE/SERVICE, while the new wrapper resolves actual Manifest publications.
Production HTTP now demonstrates that an actual Manifest resolves but missing Channel
and execution qualification still block v5 freeze with `test_ready_required`.

V1 execution-plan lines 29–34 already authorize ordinary technical interface/data design
and implementation. That is sufficient for a Channel adapter to an established approved
source, but no such source was found. Creating new administration rights is the precise
new authority here. AGENTS requires treating permissions as frozen without an approved
Change Request; Execution Protocol retains the stop for authority expansion.
Neither a static fixture nor silently reusing `plugin_manifest/*` grants is acceptable.

## Requested decision — only the following authority delta

Approve a separate TEST-only, platform-owned notification Channel metadata aggregate,
with these independently granted **Human Platform** actions:

| Resource type | Actions | Scope |
| --- | --- | --- |
| `notification_channel` | `read`, `create`, `update`, `publish`, `disable` | Existing Platform Data Scope semantics; exact resource checks, TEST only |

Collection search/create require installation-wide authority. Exact reads and commands
use the stored resource ID and immutable Human creator as owner. Updates/publication/
disable do not transfer ownership. No new Data Scope variant or role is introduced.
ADMIN_ACTIONS, bootstrap, existing grants, Service administration and Task authority
remain unchanged; an administrator must explicitly grant each needed action.

Proposed first supported resource describes **local notification intent recording only**.
It makes no channel connectivity/delivery claim and has no external destination, URL,
credential, sender or retry-delivery operation. The approved local queued/blocked intent
is still associated with its original Instance/Task and exact Channel metadata version.
The current Service execution authority continues to come from approved CR001 Business
Runtime permissions and current original-resource checks, never the new Human rights.

This decision does not waive Calendar qualification, unresolved dependency checks,
current egress, Business freeze/deployment/activation rights or full C5 acceptance.

## Reviewable implementation after approval

- Closed configuration: name (1–160), TEST, fixed local-intent-only mode. No arbitrary
  parameters/templates/addresses/secrets. Future external transports require their own
  qualified adapter and explicit send authorization; this metadata cannot admit them.
- Exact immutable published revisions and canonical digest, current disabled state,
  immutable command receipts and identity-only Outbox. Publication verifies this finite
  metadata schema; it does not establish delivery or Calendar qualification.
- Versioned public metadata contract and `/v1/notification-channels` create/read,
  revision-bound update/publish/disable and actor-bound receipt reads, matching existing
  governed command conventions. Backend only; no new sidebar, Figma edit or product CTA.
- An additive platform-owned migration after rechecking the queue (currently through
  0058), with parent/source guards and immutable history. Do not edit 0058 or engine tables.
- Production exact Channel catalog sourced only from this persisted governance boundary.
  Missing/disabled/unpublished/unauthorized references remain non-bindable. Legacy
  versions, hashes and bindings are not backfilled or upgraded.
- Then implement the already approved non-Calendar notification matrix: exact v5
  Manifest/Service/Channel/deployment activation, trusted `task.completed` source reload,
  occurrence and local intent in the existing delivery/security-latch transaction,
  explicit subscription, dedup/restart/revoke and authorized Instance/Task projections.
  Supporting this finite matrix does not admit Calendar/SLA/schedule configurations.

No dependency or product-language stack changes are needed for the metadata store and
platform transaction mapping. This creates no general messaging engine.

## Alternatives, validation and rollback

Recommended: approve the five rights and immutable-owner rule above, then implement and
review the exact schema/contract and runtime slice under the existing technical mandate.
If an already governed authoritative Channel source exists outside the examined repo,
identify its contract/owner/version/current-availability evidence; adapt it instead of
duplicating governance. Do not approve a freeze bypass for missing channels.

Required tests: independent grants/no bootstrap inheritance, Human/Service/cross-scope
denial, exact-version and immutable-owner checks, disable/revoke races on the existing
security latch, forged source rejection, CAS/idempotency/unknown receipt recovery,
atomic journal/Outbox/Inbox, migration/restrictive disposable rollback and populated
backup/restore. The dependent real notification slice must show two distinct Business
configurations, trusted task source, one occurrence/intent on duplicate delivery and
current original Instance/Task read intersection. No external send or delivered state.

Rollback disables new admission/subscriptions and retains versions, commands, events,
occurrences and intents. No historical deletion, grant rewrite, old-volume operation or
automatic down. Browser/visual evidence remains unrun under the current user constraint;
API checks cannot substitute for final production Web/H5 or human acceptance.

If this authority delta is not approved, preserve the concrete missing-channel state;
continue ordinary Calendar artifact/security work and other independent approved slices.
This is a scoped decision, not a request to reauthorize all C5 development.
