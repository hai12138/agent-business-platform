-- UNREGISTERED. Retained facts are never erased to roll back deployment.
LOCK TABLE platform_content_provider.policy, platform_content_provider.admission,
 platform_content_provider.lease, platform_content_provider.revocation,
 platform_content_provider.reservation, platform_content_provider.dispatch,
 platform_content_provider.completion, platform_content_provider.reconciliation IN ACCESS EXCLUSIVE MODE;
DO $$ DECLARE name text; retained boolean; BEGIN
 FOREACH name IN ARRAY ARRAY['policy','admission','lease','revocation','reservation','dispatch',
   'completion','reconciliation'] LOOP
   EXECUTE format('SELECT EXISTS(SELECT 1 FROM platform_content_provider.%I)',name) INTO retained;
   IF retained THEN RAISE EXCEPTION 'retained content provider evidence prevents down'; END IF;
 END LOOP;
END $$;
DROP FUNCTION platform_content_provider.current_parent(platform_content_provider.admission,boolean);
DROP TABLE platform_content_provider.reconciliation, platform_content_provider.completion,
 platform_content_provider.dispatch, platform_content_provider.reservation,
 platform_content_provider.revocation, platform_content_provider.lease,
 platform_content_provider.admission, platform_content_provider.policy;
DROP FUNCTION platform_content_provider.guard_close(), platform_content_provider.guard_dispatch(),
 platform_content_provider.guard_reservation(), platform_content_provider.guard_lease(),
 platform_content_provider.guard_admission(), platform_content_provider.guard_policy(),
 platform_content_provider.exact_ref(jsonb), platform_content_provider.immutable();
DROP SCHEMA platform_content_provider;
