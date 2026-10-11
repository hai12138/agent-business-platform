# S6 exact second-model Key permissions — 2026-10-11

Status: PASS_WITH_LIMITATIONS. Branch: `codex/s6-c5-runtime-20261008`.
Parent checkpoint: `1ca33230d8cef297afd11c707f46fae3d07213c5`.
Running implementation remains `c404455e7723b96e3f887372641ee271c44cb9e5`.

## Approved scope and sources

The Human explicitly approved the reviewable proposal to give the existing local access
administrator four TEST actions on only the second, enabled DeepSeek-flash model:
model_credential/read, provision, use and model_registry/test_connection. The existing
Human mapping, exact resource identity, TEST environment, enabled state, model/provider
and revision 1 were rechecked before any write. A mismatch would abort the transaction.
The earlier first-model enable approval remains separate. No credential was entered,
model enabled, provider configured, budget/egress admitted or supplier request sent.

Sources remain AGENTS, the canonical Source-of-Truth order and execution/access rules,
the approved model CR and preceding rollout record, model-governance/credentials
contracts, current authorization advisory/service/repositories and credential UI.
This changes only explicitly approved role data, not permission semantics, ownership,
DENY precedence, contracts, dependencies, UI structure or migrations. No new conflict.
All 46 original dirty paths remain unchanged and unstaged; PROJECT_STATUS and S7/0068
are protected. No other development, container start, push/PR or cleanup occurred.

## Committed operation and actual decisions

Used the existing role service, policy repository, audited authorization decisions,
event context and shared database security latch in one bounded transaction. A new
separate role contains exactly the four actions, EXPLICIT_RESOURCES with the one target,
TEST, and one assignment to the verified Human. Current registry read and governance
create/update/assign authority were checked and audited before the corresponding writes.

Policy version advanced from 3 to 4. Four allow audit decisions and three durable events
(role created, assigned, policy replaced) were verified. All previous policies and roles
are retained; tester facts and first-model credential/test decisions are unchanged.
The other 163 table counts and hashes are unchanged, including model, credential,
provider, budget, egress and model-enabled event facts. No existing DENY was removed.

Post-commit inspection independently re-resolved the Human and read current policies:

| Target action | Before | After | Meaning |
| --- | --- | --- | --- |
| Credential read | no_matching_allow | allowed | State can be read |
| Credential provision | no_matching_allow | allowed, all intersections pass | Initial Key entry is authorized |
| Credential use | facts_unavailable | facts_unavailable | The grant exists; no Key binding exists yet |
| Registry test_connection | facts_unavailable | facts_unavailable | The grant exists; no Key binding exists yet |

The use/test decisions correctly require a current credential owned by the Human.
Initial provision checks explicit prospective use authorization without inventing an
owner or binding. Revoke was not granted. No real or synthetic Key was written to the
actual model. Permissions alone do not authorize a provider request.

## Validation, runtime and evidence

Five isolated browser checks passed using the actual policy-version-4 capability
snapshot mapped to synthetic records: initially missing Key entry enabled; synthetic
Key plus reason enables Save; missing binding blocks Test; Revoke stays disabled;
credential denial clears/disables the input and removes write controls. The fixture
uses a synthetic HTTPS origin entirely fulfilled by controlled transport. Public Web
source assets are fetched from the running local server with CA validation. There are
zero actual API requests, credential POSTs or provider requests. This is not evidence
of the Human browser's certificate trust or authenticated live interaction. Harness
selector/public-asset corrections required no production change or weakened guard.

Verified-CA live checks return 200 for login/models/API/proxy/OIDC and 401 for anonymous
offer. Enable route, current transformed source, no-cache headers and implementation
source hashes remain correct. API/Web processes were retained, so temporary Keys were
not cleared. No production code changed; preceding scoped test/build evidence remains
applicable and the full project was not rerun. Documentation baseline validation passes.

Ignored private evidence under `.local/model-key-scope-20261011/` records exact Human,
model, role, assignment and policy UUIDs; approval; before/after decisions; policy/audit
trace and event IDs; the five-check browser result; and runtime/protection checks. No
service connection material or real Key is printed or committed. Existing verified
backups from the prior rollout remain retained. Rollback, if separately requested,
revokes only this new assignment/role through governance and preserves audit history.

## Human next steps and retained real-call gates

Refresh the trusted local HTTPS models page as the approved administrator, select the
second active DeepSeek-flash model, then open API Key and connection testing. Wait for
the missing-credential state, enter the supplier Key in the password field and a
non-secret operation reason, then save. This saves a temporary reference without
contacting the provider; material is process-memory-only for 30 minutes. The Human
must perform the entry. Actual save and supplier connectivity were not tested here.

Real testing remains unavailable until separately approved configuration supplies:

- Verified supported supplier/model and tariff with currency and price validity;
  code currently supports only deepseek-chat/1, deepseek-flash and the fixed official
  DeepSeek chat-completions endpoint. Commercial availability is not established.
- Per-call and total money ceilings, total attempt limit, and exact provider,
  destination and budget reference versions; operator approval reference and expiry.
- Current public destination IP pins and approved Public synthetic-probe egress.
- After Key save changes the registry revision, the separately authorized existing
  TEST platform_ai/business_modeling policy must bind that exact current revision;
  the provider/probe runtime must be explicitly loaded under its own startup approval.

No values are fabricated and none of these configurations were created by this grant.
Only after all gates pass does the Human read the test conditions, explicitly confirm
them and submit one call; unknown outcomes never automatically retry. Stop here.
