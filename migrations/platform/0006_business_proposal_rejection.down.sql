-- Fails atomically if rejected facts exist. Production rollback retains them.
ALTER TABLE platform_business.proposals DROP CONSTRAINT proposals_status_check;
ALTER TABLE platform_business.proposals ADD CONSTRAINT proposals_status_check
    CHECK (status IN ('pending', 'confirmed'));
