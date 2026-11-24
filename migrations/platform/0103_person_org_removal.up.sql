-- People are removed logically: status 'deleted' is a terminal, non-enabled principal state.
ALTER TABLE platform_identity.platform_users DROP CONSTRAINT platform_users_status_check;
ALTER TABLE platform_identity.platform_users ADD CONSTRAINT platform_users_status_check
    CHECK (status IN ('enabled', 'disabled', 'deleted'));
