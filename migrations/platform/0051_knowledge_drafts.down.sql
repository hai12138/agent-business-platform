DROP TABLE platform_content.source;
ALTER TABLE platform_content.asset DROP CONSTRAINT exact_current_revision;
DROP TABLE platform_content.asset_revision;
DROP FUNCTION platform_content.source_insert_guard();
DROP TABLE platform_content.asset;
DROP FUNCTION platform_content.asset_guard();
