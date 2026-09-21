# Platform API

The FastAPI process exposes the S0 health check and the S1-01 platform identity contract under /v1.

Set PLATFORM_DATABASE_URL to the platform-owned PostgreSQL database after applying the reviewed SQL migration. The application opens Psycopg 3 connections on demand and does not access Keycloak or Flowable databases.

The identity contract supports Identity Provider registration, Platform User and Service Identity creation/lifecycle, Identity Binding/unbinding, and exact OIDC (iss, sub) resolution. It never accepts passwords or refresh tokens.

The S1-02 organization contract adds platform-owned Organizations, Organization Unit hierarchies, Platform User memberships, source-qualified external bindings, hierarchy queries, lifecycle changes, and controlled leaf deletion. PostgreSQL remains the authoritative source; Keycloak Groups are not organization master data.
