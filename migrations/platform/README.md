# Platform identity migration

The up migration owns only the platform_identity schema. It creates Platform User, Identity Provider, Identity Binding, and Service Identity storage. The down migration is the verified rollback for an isolated environment and drops only that platform-owned schema.

Application startup does not run migrations automatically. Operators run the reviewed migration through the platform migration owner before starting the API.

The organization migration owns only the platform_organization schema and depends on the platform_identity Platform User table. Apply identity before organization. Roll back organization before identity. The organization down migration removes platform_organization without modifying platform_identity.
