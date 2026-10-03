# CR-S5-RMD-003 — A04 creation fields versus frozen S5 configuration

Status: APPROVED A — explicit user decision 2026-10-03. Implementation/validation tracked separately.
Existing CR-S5-RMD-001/002 approvals are unchanged.

## CONFLICT REPORT / exact sources

Formal Figma A04 `109:489` was read with high-fidelity context and screenshot on 2026-10-03.
Its annotated fields include editable required `唯一标识` (example enterprise-service), administrator
selection, interaction selection, model-policy inheritance and initial semantic version selection.
The example values are explicitly not production defaults. Existing preview code stores these
as generic RecordModel metadata; it is not an API/domain authority.

`contracts/agent-assembly.v1.md` Content/Identity and HTTP sections, and
`apps/api/agent_platform_api/agent/domain.py:28`, define a closed S5 configuration: name,
description, instruction, exact policy reference, publication IDs, exact extra-knowledge references,
channel intent and fixed router configuration. Agent ID is platform-generated; creator is the
verified Human, not a caller-nominated administrator. There is no code, ownership assignment,
interaction configuration, inherited model policy or user-selected semantic version. Neither
CR-S5-RMD-001 A1 nor CR-S5-RMD-002 A adds these fields or their schema/permission semantics.

P0 scope/closed-contract constraints and P1 form cannot both be satisfied by silently inventing
attributes, using preview storage, discarding editable inputs after create, treating creator as
administrator authority, or calling a Frozen revision a Published/production semantic version.
This is not a missing directory route (that approved gap is implemented); it is a field semantic
decision. Stop before interpreting or implementing the A04 create slice; other authorized slices
can continue. Formal Figma and old S5 contracts remain unchanged.

## Recommended A — bounded S5 API-state presentation exception

Keep the A04 modal, layout, name/purpose input, cancel-preserving behavior and explicit create
action. In API mode only, the fields without an approved S5 semantic contract are readonly facts:

- Unique identifier: platform-generated stable ID; before create, say it will be assigned by the
  platform. Do not collect/store a business code or claim server uniqueness for a discarded code.
- Administrator slot: show the current verified creator as creator, explicitly not an ownership
  assignment/grant. No user chooser, implicit role, bootstrap or authority.
- Interaction: show the existing Conversation + schema projection behavior, not a saved option.
- Model-policy source: exact configured reference or unconfigured; no implicit inheritance,
  registry default, provider availability or S6 capability.
- Initial version: initial draft revision, not a fabricated semver/Published version.

Name/purpose use the existing configuration fields; the modal can require nonempty purpose without
loosening backend validation. New Agent starts with empty publication/knowledge references and no
implicit model reference; channel intent uses the existing contract, not active channel exposure.
Creation does not freeze, test, enable, deploy or grant. Continue into the same formal Builder and
explicit Business chooser using its returned stable Agent ID. No schema, migration, public DTO,
permission, model service, dependency or Figma-file edit. Mock/Hybrid existing presentation remains.

This is an explicit API-state conformance exception, not a claim that all A04 inputs are already
supported. Record the accepted exception in owning S5 task/contract and frontend mapping; do not
rewrite protected audit evidence or broader baseline semantics.

## Alternative B — full new domain fields (not recommended in this remediation)

Define code uniqueness, actual ownership transfer/scope, interaction behavior, version naming and
policy inheritance, then separately approve public contracts, permissions, persistence/migration,
compatibility and tests. No such implementation is authorized by choosing to consider B; it needs
a detailed product/architecture decision and could overlap deferred S6 governance.

## Validation / compatibility / rollback

For A: public HTTP + browser create/cancel/error preservation/fresh-navigation tests; current Human
not nominated owner; no discarded editable fields; create/save/freeze/TEST/availability remain
separate; Mock/Hybrid regression; per-slot Figma visual review records actual exception. Existing
IDs/revisions/hashes/facts and independent grants remain unchanged. Isolated PG positive checks
are still mandatory, not replaced by transport doubles. Rollback removes only the additive API
presentation adapter, retaining created facts and all previous UI behavior.

Decision: A bounded readonly presentation approved; B domain expansion remains unauthorized.

CP3 implementation: RealAgents / RealAgentBuilder API branches, typed AgentAssemblyClient and
owning contract/frontend mapping. Browser public HTTP-double run
f1-browser-fixture-20261003123604950-eb1f945b verifies readonly slots/current creator, cancellation,
422 input preservation, exact closed create payload, stable returned ID and A05. Original failing
runs are retained. No positive PostgreSQL/real HTTP/SSO proof is claimed; those checks remain
NOT_RUN while the isolated Linux engine is unavailable. Full Agent UI/Gate A is not complete.
