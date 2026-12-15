-- CR-EGRESS-BUSINESS-OPTIONAL-20261215: the database side of "lower scopes may only tighten".
-- An analyst claim needs the platform allow rule; a Business rule applies only when one exists, and the
-- per-destination Business rule that older versions created by themselves is ignored while it is still
-- exactly what they created (its id is the derived uuid5 and it is untouched: revision 1, TEST, allow,
-- enabled, Public only, one destination). The claim's `egress_revisions` evidence must list exactly the
-- rules that apply, so Python and this guard use the same exclusion. Rewrites the live source_guard.
CREATE FUNCTION platform_provider_execution.sha1_bytes(message bytea) RETURNS bytea
LANGUAGE plpgsql IMMUTABLE AS $f$
DECLARE
    h0 bigint := 1732584193; h1 bigint := 4023233417; h2 bigint := 2562383102;
    h3 bigint := 271733878; h4 bigint := 3285377520; mask bigint := 4294967295;
    bits bigint := length(message) * 8; padded bytea; blocks integer; w bigint[];
    a bigint; b bigint; c bigint; d bigint; e bigint; f bigint; k bigint; temp bigint;
    block integer; i integer; offset_ integer;
BEGIN
    padded := message || '\x80'::bytea;
    WHILE length(padded) % 64 <> 56 LOOP padded := padded || '\x00'::bytea; END LOOP;
    padded := padded || decode(lpad(to_hex(bits), 16, '0'), 'hex');
    blocks := length(padded) / 64;
    FOR block IN 0..blocks - 1 LOOP
        w := ARRAY[]::bigint[];
        FOR i IN 0..15 LOOP
            offset_ := block * 64 + i * 4;
            w[i + 1] := (get_byte(padded, offset_)::bigint << 24) | (get_byte(padded, offset_ + 1)::bigint << 16)
                | (get_byte(padded, offset_ + 2)::bigint << 8) | get_byte(padded, offset_ + 3)::bigint;
        END LOOP;
        FOR i IN 16..79 LOOP
            temp := ((w[i - 2] # w[i - 7]) # w[i - 13]) # w[i - 15];
            w[i + 1] := ((temp << 1) | (temp >> 31)) & mask;
        END LOOP;
        a := h0; b := h1; c := h2; d := h3; e := h4;
        FOR i IN 0..79 LOOP
            IF i < 20 THEN f := (b & c) | ((mask # b) & d); k := 1518500249;
            ELSIF i < 40 THEN f := (b # c) # d; k := 1859775393;
            ELSIF i < 60 THEN f := ((b & c) | (b & d)) | (c & d); k := 2400959708;
            ELSE f := (b # c) # d; k := 3395469782; END IF;
            temp := ((((a << 5) | (a >> 27)) & mask) + f + e + k + w[i + 1]) & mask;
            e := d; d := c; c := ((b << 30) | (b >> 2)) & mask; b := a; a := temp;
        END LOOP;
        h0 := (h0 + a) & mask; h1 := (h1 + b) & mask; h2 := (h2 + c) & mask;
        h3 := (h3 + d) & mask; h4 := (h4 + e) & mask;
    END LOOP;
    RETURN decode(lpad(to_hex(h0), 8, '0') || lpad(to_hex(h1), 8, '0') || lpad(to_hex(h2), 8, '0')
        || lpad(to_hex(h3), 8, '0') || lpad(to_hex(h4), 8, '0'), 'hex');
END $f$;

CREATE FUNCTION platform_provider_execution.uuid5_url(name text) RETURNS uuid
LANGUAGE sql IMMUTABLE AS $f$
    SELECT encode(set_byte(set_byte(substring(h FROM 1 FOR 16), 6, (get_byte(h, 6) & 15) | 80),
        8, (get_byte(h, 8) & 63) | 128), 'hex')::uuid
    FROM (SELECT platform_provider_execution.sha1_bytes(
        decode('6ba7b8119dad11d180b400c04fd430c8', 'hex') || convert_to(name, 'UTF8')) AS h) s
$f$;

CREATE FUNCTION platform_provider_execution.is_auto_business_policy(
    policy_id uuid, policy_revision integer, policy jsonb) RETURNS boolean
LANGUAGE sql IMMUTABLE AS $f$
    SELECT COALESCE(
        policy->>'scope' = 'business' AND policy->>'business_id' IS NOT NULL
        AND policy->>'deployment_id' IS NULL
        AND policy->>'environment' = 'TEST' AND policy->>'effect' = 'allow'
        AND policy->'enabled' = 'true'::jsonb
        AND policy_revision = 1
        AND policy->'classifications' = '["Public"]'::jsonb
        AND jsonb_typeof(policy->'destinations') = 'array' AND jsonb_array_length(policy->'destinations') = 1
        AND policy_id = platform_provider_execution.uuid5_url(
            's6-dsh-core:' || (policy->'destinations'->>0) || ':' || (policy->>'business_id')),
        false)
$f$;

DO $migration$
DECLARE
    source text := pg_get_functiondef('platform_provider_execution.source_guard()'::regprocedure);
    changed text := source;
    anchors text[][] := ARRAY[
        ARRAY[$b1$            OR (NEW.source='analyst_job' AND p.payload->>'scope'='business'
                AND p.payload->>'business_id'=NEW.business_id::text)) LOOP$b1$,
              $a1$            OR (NEW.source='analyst_job' AND p.payload->>'scope'='business'
                AND p.payload->>'business_id'=NEW.business_id::text
                AND NOT platform_provider_execution.is_auto_business_policy(p.id,p.revision,p.payload))) LOOP$a1$],
        ARRAY[$b2$    IF NOT platform_allow OR (NEW.source='analyst_job' AND NOT business_allow)
        OR egress_count<>$b2$,
              $a2$    IF NOT platform_allow
        OR egress_count<>$a2$]
    ];
    hits integer;
BEGIN
    FOR n IN 1..array_length(anchors, 1) LOOP
        hits := (length(changed) - length(replace(changed, anchors[n][1], ''))) / length(anchors[n][1]);
        IF hits <> 1 THEN
            RAISE EXCEPTION 'source_guard egress block differs (anchor %)', n;
        END IF;
        changed := replace(changed, anchors[n][1], anchors[n][2]);
    END LOOP;
    EXECUTE changed;
END
$migration$;
