# Platform migrations

This directory is reserved for platform-owned database migrations. It must never contain Flowable `ACT_*` DDL or Keycloak private-schema migrations; those schemas are owned and migrated by their respective products.

S1-03 uses `RoleMigrationRunner` for `0003_role_catalog.up.sql` / `0003_role_catalog.down.sql`.
Normal baseline apply order: Identity, Organization, Role. Disposable test reset order is the reverse.
Role up/down run in single transactions. Role down names only role-owned objects and uses no CASCADE;
unknown external dependencies block the reset rather than being removed.

Down destroys role/assignment/Outbox data and is for isolated disposable tests only. Production
rollback retains data and disables the role routes or rolls back the compatible application.
Future dispatcher integration must preserve/reconcile pending records. The S1 test fixture checks
the dedicated loopback host, port, database and user before any reset.
