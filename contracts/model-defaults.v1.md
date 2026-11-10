# Model purpose defaults — v1

Authority: CR-PLATFORM-SIMPLIFY-001 step 3b-1. Per-purpose default model references
for the merged model configuration page. A default stores the model identity only;
consumers resolve the registry's current revision at use time. It is never a pinned
revision, capability proof, credential, policy binding or activation.

## Closed purposes and required types

Four fixed purposes: `business_analysis` and `agent_default` require a `Chat`
registry; `knowledge_embedding` requires `Embedding`; `knowledge_rerank` requires
`Reranker`.

`GET /v1/model-defaults` returns all four items in fixed purpose order, each
`{purpose, registry_id|null, model_name|null, type_required, status, revision}`.
`status` is `unset` (no stored row), `set` (reference usable) or `unavailable`
(the referenced registry is now disabled, non-TEST or type-mismatched; the stored
row is retained and reported, never silently repaired). `revision` is the entry's
own optimistic version (`0` when unset), not a model revision.

`PUT /v1/model-defaults/{purpose}` accepts `{registry_id: uuid|null,
expected_revision: int|null}`. `expected_revision` must equal the current entry
version; mismatch returns 409 `metadata_revision_conflict` with no partial write.
`registry_id:null` clears the default. Setting requires the registry to exist, be
enabled, TEST and match the purpose's required type; violations return 409
`model_default_unavailable` or `model_default_type_mismatch`. Unknown purpose path
values reject 422 `invalid_metadata_input`; any query parameter rejects 422
`unknown_metadata_query`.

Read requires a current `model_registry/read` decision; write requires
`model_registry/update` through the same central authorization as registry
metadata — installation administrator coverage and explicit grants apply, and an
explicit DENY remains authoritative. Accepted writes append an audit decision and
a `purpose_default.set` or `purpose_default.cleared` event to the shared
`platform_model_governance.outbox` (schema `model-governance.v1`) in the same
transaction as the row change.

Defaults are advisory prefill metadata. They never select a model for execution,
rewrite public model policies or private configuration bindings, change knowledge
asset pins, operator files or credential state, and confer no provider, egress,
budget, metering or verification authority. Each consumer still applies its own
eligibility rules: passed connection qualification, enabled TEST registry, exact
revision and required type.
