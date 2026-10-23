# Runtime Dispatch Admission v1 — additive S5 guard

Authority: S5 and approved CR-S5-001 A1+A2. This is a trusted internal Port and durable
association, not a new permission, HTTP command, engine adapter, Business status or grant.

An owning application may atomically enqueue an existing S3 command and bind an immutable
`DispatchAdmission(authority, reference_id)` to its command ID. The reference identifies the
owning application's stored intent; it is not client-supplied actor/role evidence. The binding
must be made in the same transaction, while the command remains pending. One command has at
most one binding and one reference identifies at most one command. Only the owning application
can interpret its reference and current authority. A Port must reject unknown authority kinds.

Both RuntimeDispatcher and TaskDispatcher check the persisted association before marking a
pending command dispatching and again under the existing security transaction immediately
before the external effect. A binding without an installed admission Port denies; an admission
denial follows the existing failed-receipt behavior. Successful additional admission never
replaces S3 current identity, Business/version, task relationship/state or action validation.
Ordinary unbound commands keep their existing S3 behavior. The existing pre-S5 schema remains
supported, but cannot enqueue guarded commands because its binding table is absent.

Unknown external outcomes retain the existing single-attempt/read-only reconciliation semantics.
Recovery may observe an already completed external effect without creating new authority or
repeating that effect. Task reconciliation that would commit a previously unperformed local
participant action still requires admission: it is not merely observation.

Migration `0028_dispatch_admission` adds only the owned
`platform_runtime.command_admissions` table and insert/immutability guards. Command and future
downstream references are restrictive; updates, deletes and truncation reject. Up is repeatable.
Down is only for the guarded disposable integration database and does not cascade through
downstream references. Operational rollback pauses all admission/dispatch and retains rows;
never use a pre-enforcement binary or remove this table to process previously guarded commands.

This infrastructure checkpoint alone does not create an S5 Action, validate a publication,
implement Conversation confirmation or prove a Flowable/Gateway effect. Those owning services
must supply current validation and atomically persist their own intent and binding.

## Approved policy guard obligations — K01-BPP P3

[CR-K01-BPP-001 A–F](../docs/tasks/CR-K01-BPP-001-business-permission-policy-20261023.md)
extends the owning admission checks to frozen independent policy references, not the admission DTO.
This is an implementation obligation, not evidence that a policy Port/worker is installed today.
The Port reloads stored actor, exact Business/Version, policy version, capability/target and mapping;
current head enabled state, identity, Role/assignment, live grant/DENY and original S3/S4 checks apply.
No client facts, management grant or enqueue-time permission snapshot substitutes for these checks.

Keep atomic intent/S3 command/admission/Outbox enqueue, then check pending-to-dispatching and final
side-effect admission. Definition revisions/enable/disable and every relevant authority mutation
participate in the same existing security lock ordering. If revocation commits first, final guard
rejects with zero engine calls and the original denied receipt. If execution holds the critical
section and passes first, that single call may finish; revocation waits until that section ends.
Effective revocation time is its commit, not the user's click. Uncovered mutation paths or lock
orders block activation until reviewed and concurrency-tested; do not weaken existing DB guards.

Persist dispatching before sending; do not send in the enqueue transaction. Sent/timed-out/crashed
commands retain dispatching/unknown correlation for observation, never automatic redispatch or a
new idempotency key. Re-enable does not replay them. Observation of an already completed effect may
reconcile history; a new local participant effect or later action still needs fresh admission.
Audit exact policy version/head etag, authority version and command/trace without public body leaks.
Workers lacking the compatible resolver/guard must reject the new reference, including on recovery.
Old unrelated commands keep existing behavior; rollback preserves facts with compatible enforcement.
