# CR-S6-MODEL-PERSISTENT-KEY-003

Approved product/code scope: the Human explicitly requests persistent API Keys and a
usable connection-test action in the unified create/edit form. Implement encrypted
storage with a mature library, restart recovery, no default thirty-minute expiry,
exact owner/revision/generation binding, replacement and explicit revocation/deletion.
Keep current menu/DENY/TEST/TLS/SSRF/egress/budget/at-most-once boundaries. No model call
or permission is authorized merely by saving a Key. No other R&D proceeds.

The prior process-memory-only and TTL contract is refined only for an explicitly
configured encrypted store. Legacy memory mode and records remain recognizable;
existing process Keys are never exported or silently migrated. Secret plaintext never
enters API output, browser persistence, logs, model metadata or SQL parameters.

Use PyCA cryptography 50.0.2 authenticated AES-256-GCM, with a random nonce per write
and authenticated exact binding metadata. Verified PyPI publishes Mac ARM and Linux
ARM/x86 wheels. Pin resolved artifacts and preserve upstream license notices. This
implements the expressly requested mature-library boundary, without a new service.
Additive schema code/isolated tests are allowed; actual schema activation and creation
of the installation encryption key remain pending the single deployment confirmation.

Proposed activation package: an owner-private master-key file outside the repository
and database, a reviewed additive credential migration, and one API reload selecting
the encrypted backend. The key directory must be 0700 and file 0600/0400, regular,
owned by the service account and not a symlink. Containers receive a separately mounted
owner-private file; never include it in an image or database backup. No automated key
generation on startup and no fallback to plaintext/memory when encrypted mode fails.

Backup the database ciphertext and escrow the master key separately. Restore requires
both the exact key and matching binding/history. Missing/wrong keys or tampered data
fail closed. A historical database restore can rewind revocation metadata; reconcile
revocations/rotate supplier Keys before re-enabling external use. Rollback disables
encrypted writes/use while preserving encrypted rows and all history; never run a
destructive down or reuse an incompatible old application over persistent records.

Validation uses only new isolated databases, synthetic Keys and disposable test master
keys. Required evidence: separate-process restart/use of the same synthetic Key,
replace/revoke invalidation, owner/menu/DENY isolation, no plaintext in responses/logs,
failure/rollback and backup/restore/missing-master behavior, legacy record incompatibility,
and browser create/edit save-and-preflight without a permanently disabled test button.

Actual installation key creation, file permission changes, persistent backend activation,
real Key re-entry and real provider qualification require the pending configuration
approval/Human action. Current API and user data remain untouched during code work.
