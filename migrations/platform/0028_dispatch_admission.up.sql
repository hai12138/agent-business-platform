CREATE TABLE IF NOT EXISTS platform_runtime.command_admissions (
    command_id uuid PRIMARY KEY REFERENCES platform_runtime.commands(id) ON DELETE RESTRICT,
    authority text NOT NULL CHECK (length(authority) BETWEEN 1 AND 80),
    reference_id uuid NOT NULL UNIQUE,
    UNIQUE (command_id,reference_id)
);
CREATE OR REPLACE FUNCTION platform_runtime.admission_insert_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_runtime.commands WHERE id=NEW.command_id AND state='pending') THEN
        RAISE EXCEPTION 'admission must bind pending intent' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_runtime.admission_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'dispatch admission immutable' USING ERRCODE='P1004'; END; $$;
CREATE OR REPLACE TRIGGER admission_insert BEFORE INSERT ON platform_runtime.command_admissions
FOR EACH ROW EXECUTE FUNCTION platform_runtime.admission_insert_guard();
CREATE OR REPLACE TRIGGER admission_update_delete BEFORE UPDATE OR DELETE ON platform_runtime.command_admissions
FOR EACH ROW EXECUTE FUNCTION platform_runtime.admission_immutable();
CREATE OR REPLACE TRIGGER admission_truncate BEFORE TRUNCATE ON platform_runtime.command_admissions
FOR EACH STATEMENT EXECUTE FUNCTION platform_runtime.admission_immutable();
