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
