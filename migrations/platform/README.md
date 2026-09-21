# Platform identity migration

The up migration owns only the platform_identity schema. It creates Platform User, Identity Provider, Identity Binding, and Service Identity storage. The down migration is the verified rollback for an isolated environment and drops only that platform-owned schema.

Application startup does not run migrations automatically. Operators run the reviewed migration through the platform migration owner before starting the API.
