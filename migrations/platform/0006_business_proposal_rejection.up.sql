-- Additive terminal proposal outcome; no draft or immutable snapshot rewrite.
ALTER TABLE platform_business.proposals DROP CONSTRAINT IF EXISTS proposals_status_check;
ALTER TABLE platform_business.proposals ADD CONSTRAINT proposals_status_check
    CHECK (status IN ('pending', 'confirmed', 'rejected'));
