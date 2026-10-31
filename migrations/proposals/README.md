# Isolated migration proposals

These SQL files are not registered platform migrations and must never be discovered or
applied by the normal startup, bundle or retained-environment migration runner.

0079_content_live_rc2 is approved only for A–E/D1 implementation and explicitly owned,
disposable qualification. Its exact SQL, retained TEST backup/restore plan and registration
require separate Human review before moving to the platform directory. All 74 registered
entries and original 73 hashes remain unchanged. Populated downgrade is forbidden; rollback
disables composition while retaining evidence.

The isolated test explicitly selects this directory after its strict S1 target guard. No
manual environment, production database, existing schema or legacy receipt may be reset.
