# Blueprint v5 — governed plugin draft authoring

Authority: CR-S6-C5-001 A1+A2+A3, approved 2026-10-08. This independent authoring
checkpoint does not qualify or activate Runtime/Calendar. No old Blueprint is upgraded
automatically; v1-v4 omit and reject `plugin_runtime`, preserving their wire/hashes.

Opt-in `schema_version:"5"` retains v4's RuntimeDefinition/capability constraints and
requires closed `plugin_runtime:{bindings:[...]}` (0..50). Each binding has stable `id`,
exact `manifest:{resource_id,version}` (canonical published revision 1..1000000000),
declared `mechanism` (sla/calendar/trigger/notification), exact `service_identity`,
optional exact `calendar` and `channel`, optional `node_id` (1..160), and up to 50
unique named `parameters:{name,value}`. Names use lowercase ASCII identifiers; values
are strict boolean, bounded integer 0..31536000, text <=2000, or a closed exact resource
reference. Reference parameters additionally require `resource_kind` from the existing
ResourceKind catalog; scalar parameters omit/null it. Mutable latest/current/default/wildcard
versions reject. Text values retain whitespace and count Unicode code points. Secret
parameters use exact resource references; inline secret material rejects. References declare identity, not current availability,
qualification, Worker identity admission, message delivery or an execution grant.

SLA requires an existing Human Task node; other supplied node IDs must exist. Calendar
and channel references are optional declarations, not inferred defaults. Parameters
still need comparison against the exact Manifest schema by the later qualified runtime.
Duplicate binding/parameter identities, unknown fields, coercion and dangling nodes reject.

Initial v5 create may contain only an empty binding set. Existing proposals accept
`set_plugin_runtime` with the closed configuration. This explicitly opts the proposed
Draft into v5 and can be combined with existing runtime/workflow operations. Proposal
does not mutate the Draft or introduce grants; existing current Human propose/confirm
and expected-revision checks apply. Direct Draft save cannot introduce/change/remove
this opt-in or its binding configuration. Explicit confirmation records the new revision;
legacy revisions/Frozen versions remain unchanged. Unresolved references may be retained
in a clearly non-executable draft, never treated as a confirmed resource requirement.

Exact manifest/service/calendar/channel/resource-parameter dependency identities feed
existing draft impact and readiness. Every v5 gets a mandatory MissingDependency fact
`plugin_runtime/qualification` while no qualified adapter/issuer is composed. Freeze
returns the existing `test_ready_required`; the existing compiler rejects unsupported
v5. A successful resource lookup or Human confirmation cannot bypass this gate.
Activation, trusted event/plan, occurrence, SLA and notification intents remain required
under the approved CR and are not implemented by this checkpoint.

Storage reuses existing Blueprint/revision/proposal/dependency JSON and security latch;
no schema migration, new grant, endpoint, dependency or global sidebar. Generated OpenAPI
and typed client readers recognize v5; old readers reject it rather than drop fields.
Rollback stops v5 authoring/admission and retains all draft/history/engine facts.

## Approved policy authoring boundary — K01-BPP P3

The approved [v4 policy reference extension](business-modeling.v4.md) also governs the existing
v5 capability authorization branch: same-Business exact refs, explicit proposal/confirmation,
current eligible selection, exclusive inline/reference representation and no automatic grants.
This is documentation only; no new v5 field, migration or conversion of existing drafts is added.
Resolving a policy does not qualify plugins: mandatory `plugin_runtime/qualification` missing
facts, `test_ready_required` and unsupported-v5 compiler rejection above remain in force until
separately qualified. Neither this CR nor a policy binding admits v5 execution or PROD. The first
procurement acceptance path can use v4 without a plugin; it must not claim v5 runtime coverage.
