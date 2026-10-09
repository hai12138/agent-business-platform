# Analyst Provider receipt continuation

Status: **IN PROGRESS — UNCOMMITTED IMPLEMENTATION DRAFT; NOT QUALIFIED**.
Branch `codex/s6-c5-runtime-20261008`, source checkpoint `ddace9d`.
Scope: approved CR-S6-LOCAL-MODEL-001 and CR-S5-RMD-001 A3, preserving all
legacy Analyst payloads/hashes and existing authority. No actual Provider activation,
paid request, Human password/API Key inspection, new public execution endpoint or
automatic schema application. Calendar remains an independent gate.

The coordinator requested a safe stage handoff before completion. Current owned
drafts remain in the shared checkout and must be continued, not overwritten:

- `analyst/domain.py`: separate strict Provider context/job/result/Turn variants,
  actual receipt kind and output canonical binding, legacy models unchanged.
- `analyst/provider_service.py`: authoritative context preview, exact admission
  preparation, persistent claim/completion/output checks, question/proposal path
  and cancellation-preserving technical failure path.
- `analyst/service.py`, `analyst/application.py`, `analyst/api.py`, `analyst/worker.py`
  and `persistence/analyst_repository.py`: typed stored-Turn union with legacy
  preparation/completion guards; the existing worker still runs legacy models.
- `provider_execution/domain.py` and `service.py`: typed post-receipt rejection
  and a no-network current-result recheck for the future consuming transaction.

These drafts pass scoped Ruff, strict mypy for the touched source set, and the
two existing PostgreSQL Analyst context/service regressions on isolated ARM 55433.
The local security/launcher regressions also pass. This is compatibility smoke
evidence only: no new Provider end-to-end result, new migration or worker is done.

Required next work:

1. Add 0063 up/restrictive-down without editing 0035/0041/0062. Separate Provider
   source/transition guards; preserve cancel/fail immutability. Nullable generated
   admission FK and successful receipt FK to completion, unique Provider job ID.
   Preparation must not require a not-yet-created claim. Add claim→pinned job
   binding and deferred per-revision snapshot/Outbox/assistant checks.
2. Wire a trusted explicit turn→admission worker. Commit generating before any
   transport, use current Human authority before/after, share the API's existing
   volatile credential service, and keep late rejection outside model-failure
   handling. No admission means no dispatch or automatic retry.
3. Connect real connection-test receipts without secret resolution before durable
   reservation. Complete same-process bounded worker composition, initially closed.
4. Extend truthful Web evidence decoding; update owning additive contracts. Test
   forged job/admission/owner/context/output/kind, lost authority, cancellation,
   uncertain outcomes, restart/no-retry, old hash compatibility and restrictive down.
5. Supply exact 0063 name/hash and qualification before adding it to the manual
   database's separately recorded migration snapshot. It is not in the approved 61.

The current dirty source list/checksums and scoped diff are retained in ignored
task evidence. Original protected41/dirty42/archives9/locks5/backups2 are unchanged.
No push/PR or next-phase work is authorized by this handoff.
