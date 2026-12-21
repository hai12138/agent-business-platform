-- CR-LIVE-TEST-FIXES-20261221: the completeness check learns the people / departments selector.
CREATE OR REPLACE FUNCTION platform_agent.runtime_subjects_complete() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE policy jsonb; access_users jsonb; access_roles jsonb; audience jsonb;
BEGIN
    policy := NEW.payload->'policy';
    SELECT COALESCE(jsonb_agg(user_id ORDER BY position) FILTER (WHERE selector='access_user'), '[]'::jsonb),
        COALESCE(jsonb_agg(role_id ORDER BY position) FILTER (WHERE selector='access_role'), '[]'::jsonb),
        COALESCE(jsonb_agg(user_id ORDER BY position) FILTER (WHERE selector='audience_user'), '[]'::jsonb)
        INTO access_users,access_roles,audience FROM platform_agent.runtime_entry_subjects
        WHERE configuration_id=NEW.configuration_id AND revision=NEW.revision;
    IF NOT ((policy->'access'->>'kind'='users' AND access_users=policy->'access'->'user_ids'
            AND jsonb_array_length(access_users)>0 AND access_roles='[]'::jsonb)
        OR (policy->'access'->>'kind'='business_roles' AND access_roles=policy->'access'->'role_ids'
            AND jsonb_array_length(access_roles)>0 AND access_users='[]'::jsonb)
        OR (policy->'access'->>'kind'='subjects'
            AND jsonb_typeof(policy->'access'->'subjects')='array'
            AND jsonb_array_length(policy->'access'->'subjects')>0
            AND access_users='[]'::jsonb AND access_roles='[]'::jsonb)) IS TRUE
        OR audience IS DISTINCT FROM policy->'test_audience_user_ids' OR jsonb_array_length(audience)=0 THEN
        RAISE EXCEPTION 'runtime configuration selectors incomplete' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END; $$;
