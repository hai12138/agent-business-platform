-- Fixture-only down; production rollback retains subscriptions, receipts and pending deliveries.
DROP TABLE IF EXISTS platform_delivery.attempts RESTRICT;
DROP TABLE IF EXISTS platform_delivery.inbox RESTRICT;
DROP TABLE IF EXISTS platform_delivery.deliveries RESTRICT;
DROP TABLE IF EXISTS platform_delivery.subscriptions RESTRICT;
DROP FUNCTION IF EXISTS platform_delivery.guard_delivery() RESTRICT;
DROP FUNCTION IF EXISTS platform_delivery.reject_change() RESTRICT;
DROP SCHEMA IF EXISTS platform_delivery RESTRICT;
