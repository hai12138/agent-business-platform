# W07-a — isolated organization and user import closure

Status: **PASS_WITH_LIMITATIONS** for the synthetic Mock/Hybrid preview path.
Start HEAD `cd5e76c` on `codex/deepseek-connection-20261012`; the isolated tree
was clean. This package does not change a Backend Contract, migration, permission,
real identity source, deployed API, or live database.

## Authority and boundary

The repository Source-of-Truth order, Product/Domain/Architecture/UI/Frozen UI
baselines, ADR 0003/0005, S1-01/02 task records, `contracts/access-control.v1.md`,
F9 O03/O16 mapping and the W04-a menu conflict govern this slice. The formal O03
preview applies only valid rows after explicit confirmation. Source-qualified external
identifiers remain separate from platform IDs; import does not grant roles or bind
login identities. The seven unresolved menu groups from W04-a were not interpreted.

## Closed in the isolated preview path

- CSV/XLSX import tables retain physical row numbers and row-shape errors through
  field mapping. A quoted multi-line CSV field does not shift later error locations.
  Bad rows remain visible and are excluded from the existing confirmed apply action.
- Organization preview keeps duplicate source IDs/codes, missing or disabled parents,
  malformed rows and cycles out of the valid set. A mapped malformed parent also blocks
  its planned descendants. The result table shows source row numbers.
- User preview validates required name/phone, stable source mapping, duplicates and
  revision/field authority before writes. One accepted user row now commits its
  Platform User update/create and optional membership creation in a single existing
  MockRepository transaction. A failed write leaves neither object half-created.
- Repeated synthetic imports use existing source-qualified matching and preserve
  stable Platform User/Organization Unit IDs, memberships and unrelated role/identity
  facts. Import stays fail-closed in API mode; it does not chain individual real API
  writes as a substitute for batch semantics.

## Exact gap card — real import contract

`S1-02` and its `/v1` routes provide individual Organization/Unit/Membership and
external-binding operations. `contracts/access-control.v1.md` adds authorized reads
and narrow versioned metadata edits; neither freezes an import dry-run/confirm API,
source-field authority record, batch authorization, receipt, or cross-batch
idempotency rule. The current frontend explicitly rejects API-mode import. A real
write cannot be inferred from the Mock/Hybrid flow.

Before real API/DB closure, approve or locate an authoritative contract defining:

1. Exact Human import action(s), target scope and current permission checks; the
   unresolved W04-a navigation map does not supply them.
2. Source-qualified employee/unit binding and field-authority ownership, with no
   phone/email/name identity merge or automatic login binding.
3. File limits and parsed row/error DTO, immutable or revision-bound dry-run,
   explicit confirmation, stale-state handling and the O03 partial-valid policy.
4. Durable actor/source/batch idempotency fingerprint and item receipts across
   retries/restarts, with transactional User+Membership and Unit+binding effects,
   conflict/Outbox evidence and query read-back.
5. Required additive platform schema/migration, isolated PostgreSQL tests and
   rollout/rollback ownership, if current storage cannot satisfy those semantics.

No new endpoint, identity protocol, grant, or migration was invented for this
package. Mock atomicity and sequential replay tests do not prove concurrent real
database idempotency or customer identity-source integration.

## Validation and handoff

- Synthetic frontend suite: 131 files, 1882 tests passed after the final
  failure-isolation regression.
- Frontend ESLint, TypeScript typecheck and Vite production build passed. The Vite
  large-chunk advisory remains informational.
- No browser visual, actual PostgreSQL import integration, real identity provider,
  deployment, push or human acceptance was performed. Those are separate evidence
  states, not implied by this checkpoint.

Next ready: resolve the exact real-import contract gap with a reviewed change
record, then implement and test its backend transaction and read-back in an
isolated database. Stop this W07-a package after its local checkpoint.
