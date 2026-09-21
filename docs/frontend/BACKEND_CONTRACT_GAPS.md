# Backend Contract Gaps

These are frontend adapter gaps, not approved backend changes. Mock/Hybrid preview remains complete. API-only reports unsupported operations explicitly. No backend schema, migration, or endpoint is added by this task.

| ID | Module | Missing capability | Current handling |
| --- | --- | --- | --- |
| GAP-001 | Platform User | Profile name, phone, profile updates | Mock profile contract |
| GAP-002 | Platform User | List/search/pagination/detail | Mock query repository |
| GAP-003 | Identity Provider | List/detail/lifecycle | Mock query repository |
| GAP-004 | Identity Binding | List/search/detail | Mock query repository |
| GAP-005 | Organization | Organization list/detail; roots/unit list | Mock tree repository |
| GAP-006 | Membership | List by unit, end membership, change primary | Mock membership view; future commands |
| GAP-007 | Identity/Organization | Import/diff/batch and external-sync reads | Mock import workflows |
| GAP-008 | Role/Audit | Platform/business roles and audit queries | Preview-only repositories; no S1-03 |
| GAP-009 | Business/Agent | Drafts, revisions, proposals, publish, assembly | Mock versioned frontend contracts |
| GAP-010 | Resources | Knowledge, retrieval, providers, events, plugins, lineage | Mock repositories |
| GAP-011 | Operations | Tests, deployments, rollback, channels, instances, tasks, trace | Mock repositories |
| GAP-012 | Model/System | Registry, validation, policies, entitlements | Mock reference-only credentials |
| GAP-013 | End User | Session/OIDC initiation, conversation streaming, attachments, actions | Mock session and structured events; not production authentication |

Existing real operations live exclusively in HttpRepository. No guessed future HTTP URL is called. A failed supported HTTP request remains an error, never an automatic mock success. Hybrid keeps mock-origin entities in the preview workspace; explicit real operations use real platform identifiers and return API-origin responses.
