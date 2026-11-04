# Knowledge source processing selection /1

Authority: approved current-local system completion plan L04 (2026-11-04). This adds normal Human
selection over the existing immutable configured-generation journal. It does not start parsing,
consume a model budget, publish knowledge, grant permission or replace any prior generation.

All routes are under `/v1/knowledge-assets/{asset_id}/source-processing`, use the current authenticated
Human and return no-store responses. The existing content error envelope applies; invalid fields and
query parameters are rejected without reflecting request bodies. No endpoints or secrets are input.

- `GET /options`: current knowledge read + ingest and every current source File read. Returns exact
  current `source_revision` and installed environment-matching configuration choices. Each choice
  contains `reference {id, revision, sha256}` plus the immutable configuration (engine, processing,
  embedding and egress references). Choices are metadata, not execution readiness.
- `GET /generations?revision=N&limit=20&offset=0`: current knowledge and exact historical source
  authority. Lists retained captures for this asset/revision in `(created_at,id)` order, maximum 50;
  includes `next_offset`. No read creates a capture or changes current source revision.
- `POST /generations`: accepts existing `CaptureConfiguredGeneration` fields `expected_revision`,
  exact `configuration` reference and `idempotency_key`. The existing capture service checks current
  ingest/source authority, current source revision, catalog digest/environment and immutable receipt.
  Returns the captured generation with 201. A repeated original key retains its original semantics.
- `GET /receipts/{key}`: original Human's existing configured-generation receipt. Different actor,
  asset, key, revision or configuration cannot replace the submitted command. Unknown/404 does not
  authorize a replay in the browser; it retains the original lookup until resolved.

`GET /live-v2/capabilities` additionally accepts one optional UUID `generation_id`. It selects that
exact installed generation only if its asset and source revision match the current asset. A missing,
foreign, stale or no-longer-configured selection fails; there is no latest/first fallback. Without the
parameter the previous unique-generation selection behavior is unchanged. The returned current
publication remains an independent fact; selecting another generation cannot rewrite it. Writes still
carry exact generation IDs and retain all existing current execution checks and separate budgets.

The normal page exposes a configuration selector, save action, exact retained generation selector,
and read-only original receipt recovery. Current source changes reset the effective selection. The
legacy pending profile and old frozen references remain unchanged. No schema increment is needed.
Actual engine processing, multiple formats and online retrieval are separately tracked in L04.
