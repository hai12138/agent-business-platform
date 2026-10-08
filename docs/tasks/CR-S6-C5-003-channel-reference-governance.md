# CR-S6-C5-003 — independently governed notification Channel references

Status: **APPROVED**, explicit directed Human reply on 2026-10-08.
The user replied “这部分也是批准的” to the exact five-rights/immutable-owner/TEST-only
local-intent proposal. Approval evidence is retained in the task-local record.
Implementation and validation: [Channel governance](S6-channel-governance-20261008.md).
Entry Manifest-catalog checkpoint: `a4adf02`; Calendar research checkpoint: `3e0b0b1`.
Approved CR-S6-C5-001 A1–A3 remains effective and is not being resubmitted.

## Concrete gap and authority boundary

The approved notification contract requires exact Channel references and current
availability. At CR entry, `ResourceKind.CHANNEL` existed only as a reference kind,
without an authoritative Channel store/catalog/owner boundary; the base modeling catalog
had ROLE/SERVICE and the wrapper resolved actual Manifest publications. Entry production
HTTP demonstrated that a Manifest resolved but missing Channel and execution qualification
still blocked v5 freeze with `test_ready_required`. The linked implementation record now
closes Channel governance; Runtime qualification remains a separate gate.

V1 execution-plan lines 29–34 already authorize ordinary technical interface/data design
and implementation. That is sufficient for a Channel adapter to an established approved
source, but no such source was found. Creating new administration rights is the precise
new authority here. AGENTS requires treating permissions as frozen without an approved
Change Request; Execution Protocol retains the stop for authority expansion.
Neither a static fixture nor silently reusing `plugin_manifest/*` grants is acceptable.

## Approved decision — only the following authority delta

The user approved a separate TEST-only, platform-owned notification Channel metadata aggregate,
with these independently granted **Human Platform** actions:

| Resource type | Actions | Scope |
| --- | --- | --- |
| `notification_channel` | `read`, `create`, `update`, `publish`, `disable` | Existing Platform Data Scope semantics; exact resource checks, TEST only |

Collection search/create require installation-wide authority. Exact reads and commands
use the stored resource ID and immutable Human creator as owner. Updates/publication/
disable do not transfer ownership. No new Data Scope variant or role is introduced.
ADMIN_ACTIONS, bootstrap, existing grants, Service administration and Task authority
remain unchanged; an administrator must explicitly grant each needed action.

The first supported resource describes **local notification intent recording only**.
It makes no channel connectivity/delivery claim and has no external destination, URL,
credential, sender or retry-delivery operation. The approved local queued/blocked intent
is still associated with its original Instance/Task and exact Channel metadata version.
The current Service execution authority continues to come from approved CR001 Business
Runtime permissions and current original-resource checks, never the new Human rights.

This decision does not waive Calendar qualification, unresolved dependency checks,
current egress, Business freeze/deployment/activation rights or full C5 acceptance.

## Implementation scope

- Closed configuration: name (1–160), TEST, fixed local-intent-only mode. No arbitrary
  parameters/templates/addresses/secrets. Future external transports require their own
  qualified adapter and explicit send authorization; this metadata cannot admit them.
- Exact immutable published revisions and canonical digest, current disabled state,
  immutable command receipts and identity-only Outbox. Publication verifies this finite
  metadata schema; it does not establish delivery or Calendar qualification.
- Versioned public metadata contract and `/v1/notification-channels` create/read,
  revision-bound update/publish/disable and actor-bound receipt reads, matching existing
  governed command conventions. Backend only; no new sidebar, Figma edit or product CTA.
- An additive platform-owned migration 0059 after rechecking the queue (through
  0058 at entry), with parent/source guards and immutable history. Do not edit 0058 or engine tables.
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

The five rights and immutable-owner rule above are approved. Implement and review the
exact schema/contract under the existing technical mandate. The dependent runtime slice
remains a separate implementation checkpoint; approval is not execution evidence.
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

CR003 approval does not extend to model credentials, protected provider drafts, external sends,
Calendar qualification or full C5/V1 acceptance. Current priority is the bounded Channel
governance slice; separately approved model/manual-login development proceeds in its separate worktree.
