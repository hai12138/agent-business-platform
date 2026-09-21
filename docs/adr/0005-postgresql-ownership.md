---
status: accepted
---

# PostgreSQL with isolated ownership

V1 uses PostgreSQL, with the S0 development snapshot fixed to `16.15-alpine3.24` by digest. Platform, Keycloak, and Flowable each receive an isolated database, credential set, volume, migration owner, and backup/restore responsibility; platform migrations never contain Flowable `ACT_*` DDL or Keycloak private-schema changes.
