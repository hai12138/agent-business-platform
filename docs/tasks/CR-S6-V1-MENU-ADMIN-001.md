# CR-S6-V1-MENU-ADMIN-001 — V1 menu authority and deployment admin

Status: APPROVED bounded implementation by explicit Human decisions on 2026-10-11:
V1 uses menu-level permission, and deployment creates an admin with all implemented
menu/function permission. The subsequent execution instruction authorizes the model-first
code slice, deployment initializer, readiness diagnostics and safe probe setup entry.
The Human separately approved promoting only the verified existing local-access-admin
Human in this installation; shared roles and the other account must not be upgraded.

This explicitly changes the earlier independent model-action and bounded-bootstrap
rules in ACCESS_CONTROL_BASELINE and the model contracts. Ordinary menu grants cover
the finite mapped model actions on all current/new TEST models in this installation.
The reserved installation-admin capability covers known implemented functions, but
never unknown actions, absent data/identity facts, matching DENY, credential Owner,
Business/state constraints, external-call admission or security invariants. Legacy
unmigrated grants remain compatible and unchanged; migrated roles need no per-action
ALLOW. No automatic role assignment or shared-role expansion on upgrade.

The implementation may add a closed menu catalog, central server enforcement, privileged
role escalation guard, additive last-superadmin/setup persistence, operator-only default
admin initializer, read-only non-secret readiness and probe-only configuration preview.
Default admin is a Keycloak Human with verified issuer/subject Platform mapping; password
is supplied by the deployment operator, never fixed/logged/persisted by the platform,
and first login must change it. Repeated initialization verifies recorded state, does not
reset/recreate/reassign or reopen completed setup. Preserve last-admin and audit history.

Probe setup is distinct from menu authority. A preview may safely derive exact current
revision/generation references from operator-approved input; it must not grant egress,
invent prices/budgets/IPs, activate transport, dispatch or rewrite shared model policy.
Real runtime loading, fees/egress and Key entry retain their explicit approval boundaries.
No new actual admin/password, other module redevelopment, S7/0068, dependency upgrade,
paid call, history scan, push, reset or cleanup is authorized by this CR.

Acceptance: menu direct-call denial/allow, DENY/Owner/current facts and unknown actions,
no indirect privilege escalation, default-admin repeated/partial/conflicting setup,
last-admin concurrency, shared-role preservation, precise readiness/error and preview
without secrets or network calls. Use synthetic tests plus isolated restored PostgreSQL.
Review all staged files/full diff; local checkpoints allowed. Before actual additive
migration/promoting the single approved Human, verify backup by isolated restore and
preserve other policies/accounts/data. Load once after validation; API restart clears
temporary Keys and must be reported. No actual supplier acceptance is implied.

Rollback preserves history and old policies, disables only the new assignment/capability
through reviewed governance while retaining a valid administrator, and loads a compatible
enforcing build. Never silently drop DENY or force destructive down with retained setup.
