CREATE OR REPLACE FUNCTION platform_runtime.guard_instance()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'instance facts are retained' USING ERRCODE = 'P1009';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM platform_runtime.deployments
        WHERE id = NEW.deployment_id AND business_id = NEW.business_id
          AND version_id = NEW.version_id AND definition_id = NEW.definition_id) THEN
        RAISE EXCEPTION 'instance requires exact verified deployment' USING ERRCODE = 'P1009';
    END IF;
    IF TG_OP = 'UPDATE' AND (
        ROW(NEW.id, NEW.business_id, NEW.version_id, NEW.deployment_id, NEW.definition_id,
            NEW.applicant_id, NEW.source, NEW.created_at)
        IS DISTINCT FROM
        ROW(OLD.id, OLD.business_id, OLD.version_id, OLD.deployment_id, OLD.definition_id,
            OLD.applicant_id, OLD.source, OLD.created_at)
        OR (OLD.process_instance_id IS NOT NULL AND NEW.process_instance_id IS DISTINCT FROM OLD.process_instance_id)
        OR NEW.revision <> OLD.revision + 1
        OR (OLD.workflow_state IN ('completed', 'cancelled') AND NEW.workflow_state <> OLD.workflow_state)
    ) THEN
        RAISE EXCEPTION 'instance immutable association or revision conflict' USING ERRCODE = 'P1009';
    END IF;
    RETURN NEW;
END;
$$;
CREATE OR REPLACE TRIGGER instance_guard BEFORE INSERT OR UPDATE OR DELETE
ON platform_runtime.instances FOR EACH ROW EXECUTE FUNCTION platform_runtime.guard_instance();
CREATE OR REPLACE TRIGGER immutable_instance_truncate BEFORE TRUNCATE ON platform_runtime.instances
FOR EACH STATEMENT EXECUTE FUNCTION platform_runtime.reject_evidence_change();
