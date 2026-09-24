# Blueprint v3 — explicit Enterprise Capability nodes

Authority: approved CR-S4-001 A1+A2. Opt-in `schema_version: "3"`; existing v1/v2 snapshots and
hashes remain unchanged. This contract extends authoring and TEST Runtime, not Release/PROD.

Approved CR-S5-002 adds opt-in [Blueprint v4](business-modeling.v4.md) requirements through the
same modeling API; v3 itself retains its legacy capability permission-reference contract.

`runtime_definition.capability_nodes` declares each semantic capability node exactly once:

- `node_id`: existing Workflow Node ID.
- `capability`: stable `capability_id` and exact positive integer `version`.
- `contract`: immutable published Enterprise Capability contract snapshot, never a provider SDK type.
- `service_identity_id`: real platform Service Identity, not a Human or caller-supplied grant.
- `input_mapping`: explicit bounded projection from `fields/<stable-field-id>`, or explicit null
  for empty input. Only the shared identity/trim/mask-phone transformations are available.
- `result_mapping`: explicit output projection to declared stable Business field IDs, or explicit
  null to retain output only as invocation evidence. No arbitrary expression or inferred field.

Authoring retains generated/confirmed requirements and explicit bindings. A node's exact confirmed
binding must agree with its capability reference before compilation. Readiness checks persisted
passed Test evidence, exact contract digest, current readable Published version and real enabled
Service Identity. A newer capability version does not replace an existing exact binding; Deprecated
is excluded from new bindings. Visibility/readiness never grants Business execution permission.

Input classifications come from the pinned field definitions and contract, not the caller. Result
patches must pass the existing scalar/bounds validation and cannot lower the contract classification.
PlatformOwned outputs require an explicit mapping. This initial continuation slice rejects writes
to ExternalReference, Snapshot and ControlledSync fields; source-governed result ingestion is not
implemented by relabelling external authority as PlatformOwned. Source version dependencies remain
independent from provider binding revisions. Required authoritative-source resolution still fails
closed when the owning resource catalog is unavailable.

Controlled source BPMN capability tags compile to platform-owned receive waits. Source XML cannot
provide expressions, scripts or provider invocation classes. Flowable alone traverses the graph.
Current exact capability lifecycle, real machine grants, source/binding and mandatory egress are
checked at enqueue/dispatch and before workflow continuation. Human causation remains the original
applicant; the machine does not complete a Human Task.

Migration 0024 links one observed historic activity occurrence to one durable invocation. Repeated
observations reuse it; a return loop creates another occurrence even when the engine reuses an
execution ID. Result fields, resume intent and Runtime Timeline/Outbox commit together before the
one engine write. Completion is proven by exact finished activity plus the unique atomic command
marker; uncertain writes are never automatically resent. A current denial holds progression.
Unknown/unreconciled capability history blocks platform workflow completion.

Public transport uses the existing Workflow Port and
[Flowable REST execution/history endpoints](https://www.flowable.com/open-source/docs/bpmn/ch14-REST),
never private engine tables. Integration state does not infer Business Status; existing explicit
status mappings keep their independent meaning. Operational rollback retains occurrence links,
results, pending/unknown intents and history. Destructive down is disposable-fixture-only and RESTRICT.

Evidence and limits are in the S4 task record. The service seam is implemented incrementally;
this document alone does not claim deployed HTTP/worker/UI composition or final S4 acceptance.
