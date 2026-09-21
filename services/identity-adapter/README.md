# Identity Adapter

This module will translate supported OIDC/admin interactions into platform identity contracts. Keycloak owns authentication protocols and credentials; the platform owns stable Platform Users and Identity Bindings.

`Keycloak sub` is never a Platform User ID. Keycloak private tables are outside the interface and may not be queried.
