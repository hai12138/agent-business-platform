-- The knowledge base "public" flag lives beside the asset, not on it: platform_content.asset is guarded
-- (a row may only change by a new revision or by being disabled), and the flag changes at any time.
CREATE TABLE platform_content.asset_public (
    asset_id uuid PRIMARY KEY REFERENCES platform_content.asset(id) ON DELETE RESTRICT,
    public boolean NOT NULL,
    changed_by uuid NULL,
    changed_at timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE platform_content.asset DROP COLUMN IF EXISTS public;
