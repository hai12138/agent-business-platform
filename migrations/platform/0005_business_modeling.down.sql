-- Isolated disposable tests only. Production rollback disables writes and retains all facts.
-- RESTRICT intentionally blocks unknown future references; never CASCADE across ownership.
DROP TABLE IF EXISTS platform_business.outbox;
DROP TABLE IF EXISTS platform_business.dependency_edges;
DROP TABLE IF EXISTS platform_business.release_evidence;
DROP TABLE IF EXISTS platform_business.versions;
DROP TABLE IF EXISTS platform_business.proposals;
DROP TABLE IF EXISTS platform_business.audit;
DROP TABLE IF EXISTS platform_business.revisions;
DROP TABLE IF EXISTS platform_business.drafts;
DROP TABLE IF EXISTS platform_business.businesses;
DROP FUNCTION IF EXISTS platform_business.reject_immutable_change();
DROP SCHEMA IF EXISTS platform_business;
