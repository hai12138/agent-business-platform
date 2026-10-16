-- Restrictive: a retained Turn failure or failed-Turn feedback keeps this migration applied.
DO $$ BEGIN
    IF EXISTS (SELECT FROM platform_business.analyst_turns t
        WHERE t.payload ? 'failure')
        OR EXISTS (SELECT FROM platform_business.analyst_messages m
        JOIN platform_business.analyst_turns t ON t.id=m.turn_id
        WHERE m.role='assistant' AND t.status='failed') THEN
        RAISE EXCEPTION 'retained Analyst failure feedback' USING ERRCODE='23514';
    END IF;
END $$;
CREATE OR REPLACE FUNCTION platform_business.analyst_failure_guard()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP='INSERT' THEN
        RAISE EXCEPTION 'initial accepted Analyst turn required' USING ERRCODE='23514';
    END IF;
    IF OLD.status<>'generating' OR NEW.status<>'failed' OR NEW.revision<>OLD.revision+1
        OR OLD.payload->'job' IS NULL OR OLD.payload->'job'='null'::jsonb
        OR (NEW.payload - ARRAY['status','revision','trace_id','updated_at'])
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
        OR (NEW.role='assistant' AND t.status IN ('questions','proposal')))) THEN
        RAISE EXCEPTION 'Analyst message source mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
