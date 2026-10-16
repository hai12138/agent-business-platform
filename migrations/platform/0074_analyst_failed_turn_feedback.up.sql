-- CR-S6-ANALYST-AUTONOMY-001 A4-M: a provider Turn may fail with one structured failure object
-- and one assistant feedback message (UNIQUE (turn_id,role) bounds it). Every other failed-Turn
-- field stays fixed; existing rows, payloads and hashes are unchanged. No grant or admission.
CREATE OR REPLACE FUNCTION platform_business.analyst_failure_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP='INSERT' THEN
        RAISE EXCEPTION 'initial accepted Analyst turn required' USING ERRCODE='23514';
    END IF;
    IF OLD.status<>'generating' OR NEW.status<>'failed' OR NEW.revision<>OLD.revision+1
        OR OLD.payload->'job' IS NULL OR OLD.payload->'job'='null'::jsonb
        OR OLD.payload ? 'failure'
        OR (NEW.payload ? 'failure' AND (jsonb_typeof(NEW.payload->'failure') IS DISTINCT FROM 'object'
            OR NEW.payload->>'execution_kind' IS DISTINCT FROM 'provider_execution'))
        OR (NEW.payload - ARRAY['status','revision','trace_id','updated_at','failure'])
            IS DISTINCT FROM (OLD.payload - ARRAY['status','revision','trace_id','updated_at']) THEN
        RAISE EXCEPTION 'invalid Analyst failure transition' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
CREATE OR REPLACE FUNCTION platform_business.analyst_message_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_business.analyst_turns t
        WHERE t.id=NEW.turn_id AND ((NEW.role='user' AND t.status='accepted'
            AND (t.payload->>'message_id')::uuid=NEW.id AND t.payload->'request'->>'text'=NEW.payload->>'text')
        OR (NEW.role='assistant' AND t.status IN ('questions','proposal'))
        OR (NEW.role='assistant' AND t.status='failed'
            AND t.payload->>'execution_kind'='provider_execution'
            AND jsonb_typeof(t.payload->'failure')='object'))) THEN
        RAISE EXCEPTION 'Analyst message source mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
