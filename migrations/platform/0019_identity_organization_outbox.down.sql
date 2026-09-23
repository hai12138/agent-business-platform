-- Disposable fixture rollback only; production rollback retains events and installed capture.
DROP TRIGGER IF EXISTS s4_fact_outbox ON platform_identity.platform_users;
DROP TRIGGER IF EXISTS s4_fact_outbox ON platform_identity.identity_providers;
DROP TRIGGER IF EXISTS s4_fact_outbox ON platform_identity.identity_bindings;
DROP TRIGGER IF EXISTS s4_fact_outbox ON platform_identity.service_identities;
DROP TRIGGER IF EXISTS s4_fact_outbox ON platform_organization.organizations;
DROP TRIGGER IF EXISTS s4_fact_outbox ON platform_organization.organization_units;
DROP TRIGGER IF EXISTS s4_fact_outbox ON platform_organization.organization_memberships;
DROP TRIGGER IF EXISTS s4_fact_outbox ON platform_organization.external_organization_bindings;
DROP TABLE IF EXISTS platform_fact.outbox RESTRICT;
DROP FUNCTION IF EXISTS platform_fact.capture() RESTRICT;
DROP FUNCTION IF EXISTS platform_fact.reject_change() RESTRICT;
DROP SCHEMA IF EXISTS platform_fact RESTRICT;
