---
status: accepted
---

# Keycloak authenticates; the platform owns identity

V1 uses Keycloak `26.7.4` for authentication and federation while the platform owns durable Platform Users and `(provider, issuer, subject)` Identity Bindings, as validated by Spike 3. A Keycloak `sub` is never a Platform User ID, one Platform User may have multiple bindings, and all integration uses supported OIDC/admin interfaces rather than Keycloak private tables.
