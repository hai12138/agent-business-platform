"""Explicit owning-contract projections. Never search arbitrary payloads or credentials."""

# Rows share kind/id/version/name/state/current/owner_id/parent_id/refs columns.
NODES = r"""
SELECT 'business' kind,b.id,'draft:'||d.revision version,
 d.blueprint#>>'{metadata,name}' name,'Draft' state,true current,b.owner_id,
 NULL::uuid parent_id,'{}'::jsonb refs
 FROM platform_business.businesses b JOIN platform_business.drafts d ON d.business_id=b.id
UNION ALL
SELECT 'business',v.business_id,v.revision::text,v.snapshot#>>'{blueprint,metadata,name}',
 e.state,false,b.owner_id,v.id,'{}'::jsonb
 FROM platform_business.versions v JOIN platform_business.businesses b ON b.id=v.business_id
 JOIN platform_business.release_evidence e ON e.version_id=v.id
UNION ALL
SELECT 'agent',a.id,'draft:'||a.revision,a.payload#>>'{configuration,name}','Draft',true,
 a.created_by,NULL,jsonb_build_object('configuration',jsonb_build_object('extra_knowledge',a.payload#>'{configuration,extra_knowledge}','model_policy',a.payload#>'{configuration,model_policy}','model',a.payload#>'{configuration,model}'))
 FROM platform_agent.agents a
UNION ALL
SELECT 'agent',v.agent_id,v.revision::text,v.payload#>>'{configuration,name}','Frozen',false,
 a.created_by,v.id,jsonb_build_object('configuration',jsonb_build_object('extra_knowledge',v.payload#>'{configuration,extra_knowledge}','model_policy',v.payload#>'{configuration,model_policy}','model',v.payload#>'{configuration,model}'))
 FROM platform_agent.versions v JOIN platform_agent.agents a ON a.id=v.agent_id
UNION ALL
SELECT 'capability',c.id,c.version::text,c.payload->>'name',c.state,
 c.version=(SELECT max(v.version) FROM platform_capability.catalog v WHERE v.id=c.id),NULL,NULL,
 jsonb_build_object('source_id',c.payload->>'source_id') FROM platform_capability.catalog c
UNION ALL
SELECT 'data_source',id,revision::text,payload->>'name',
 CASE WHEN (payload->>'enabled')::boolean THEN 'Enabled' ELSE 'Disabled' END,true,NULL,NULL,
 '{}'::jsonb FROM platform_integration.sources
UNION ALL
SELECT 'knowledge',a.id,r.revision::text,r.name,
 CASE WHEN a.disabled THEN 'Disabled' WHEN EXISTS (
   SELECT 1 FROM ({publications}) p WHERE (p.asset_id,p.revision)=(a.id,r.revision))
 THEN 'Published' ELSE 'Draft' END,
 r.revision=a.revision,a.owner_id,NULL,
 jsonb_build_object('embedding_id',r.embedding_registry_id,'embedding_version',r.embedding_revision,
 'reranker_id',r.reranker_registry_id,'reranker_version',r.reranker_revision)
 FROM platform_content.asset a JOIN platform_content.asset_revision r ON r.asset_id=a.id
 WHERE a.environment=%(environment)s
UNION ALL
SELECT 'file',id,'1',name,CASE WHEN disabled THEN 'Disabled' ELSE 'Stored' END,true,owner_id,NULL,
 '{}'::jsonb FROM platform_content.file WHERE environment=%(environment)s
UNION ALL
SELECT 'model',a.id,r.revision::text,r.configuration->>'name',
 CASE WHEN a.disabled THEN 'Disabled' ELSE 'Configured' END,r.revision=a.revision,a.created_by,NULL,
 '{}'::jsonb FROM platform_model_governance.registry a
 JOIN platform_model_governance.registry_revision r ON r.aggregate_id=a.id
 WHERE a.environment=%(environment)s AND to_jsonb(a)->>'deleted_at' IS NULL
UNION ALL
SELECT 'model_policy',a.id,r.revision::text,r.configuration->>'name',
 CASE WHEN a.disabled THEN 'Disabled' ELSE 'Configured' END,r.revision=a.revision,
 a.created_by,a.agent_id,
 jsonb_build_object('parent_policy',r.configuration->'parent_policy','bindings',r.configuration->'bindings')
 FROM platform_model_governance.policy a
 JOIN platform_model_governance.policy_revision r ON r.aggregate_id=a.id
 WHERE a.environment=%(environment)s
 AND coalesce(r.configuration->>'name','') NOT LIKE 'direct-model:%%'
UNION ALL
SELECT 'business_policy',h.id,v.version::text,v.definition->>'name',
 CASE WHEN h.enabled THEN 'Enabled' ELSE 'Disabled' END,v.version=h.current_version,
 v.created_by,h.business_id,'{}'::jsonb FROM platform_business_policy.heads h
 JOIN platform_business_policy.versions v ON v.policy_id=h.id AND v.business_id=h.business_id
UNION ALL
SELECT 'egress_policy',id,revision::text,'出网策略 · '||(payload->>'scope'),
 CASE WHEN (payload->>'enabled')::boolean THEN 'Enabled' ELSE 'Disabled' END,true,NULL,
 (payload->>'business_id')::uuid,'{}'::jsonb FROM platform_egress.policies
 WHERE payload->>'environment'=%(environment)s
UNION ALL
SELECT 'business_role',id,'current',name,status,true,NULL,NULL,'{}'::jsonb
 FROM platform_role.business_roles
UNION ALL
SELECT 'platform_role',id,'current',name,status,true,NULL,NULL,'{}'::jsonb
 FROM platform_role.platform_roles
UNION ALL
SELECT 'service',id,'current',name,status,true,NULL,NULL,'{}'::jsonb
 FROM platform_identity.service_identities
UNION ALL
SELECT 'plugin',m.id,r.revision::text,r.configuration->>'name',
 CASE WHEN m.disabled THEN 'Disabled' WHEN EXISTS (SELECT 1 FROM platform_plugins.manifest_version v
 WHERE (v.manifest_id,v.version)=(m.id,r.revision)) THEN 'Published' ELSE 'Draft' END,
 r.revision=m.revision,m.owner_id,NULL,'{}'::jsonb
 FROM platform_plugins.manifest m JOIN platform_plugins.manifest_revision r ON r.manifest_id=m.id
 WHERE m.environment=%(environment)s
UNION ALL
SELECT 'channel',m.id,r.revision::text,r.configuration->>'name',
 CASE WHEN m.disabled THEN 'Disabled' WHEN EXISTS (SELECT 1 FROM platform_channel.channel_version v
 WHERE (v.channel_id,v.version)=(m.id,r.revision)) THEN 'Published' ELSE 'Draft' END,
 r.revision=m.revision,m.owner_id,NULL,'{}'::jsonb
 FROM platform_channel.channel m JOIN platform_channel.channel_revision r ON r.channel_id=m.id
 WHERE m.environment=%(environment)s
UNION ALL
SELECT 'release',d.id,d.revision::text,
 COALESCE(v.payload#>>'{configuration,name}',d.agent_id::text),
 d.state,true,d.owner_id,d.agent_id,jsonb_build_object('agent_version_id',d.agent_version_id)
 FROM platform_release.deployment d JOIN platform_agent.versions v ON v.id=d.agent_version_id
 WHERE d.environment=%(environment)s
UNION ALL
SELECT 'channel_binding',id,revision::text,kind||' 入口','Configured',true,owner_id,agent_id,
 jsonb_build_object('deployment_id',deployment_id) FROM platform_release.channel
 WHERE environment=%(environment)s
UNION ALL
SELECT 'workflow_deployment',d.id,'1',
 (v.snapshot#>>'{blueprint,metadata,name}')||' · r'||v.revision,
 CASE WHEN d.definition_id IS NULL THEN 'Prepared' ELSE 'Deployed' END,
 true,b.owner_id,d.business_id,
 jsonb_build_object('business_version_id',d.version_id)
 FROM platform_runtime.deployments d JOIN platform_business.versions v ON v.id=d.version_id
 JOIN platform_business.businesses b ON b.id=d.business_id WHERE d.environment=%(environment)s
"""
# Exact recorded dependencies retain their version/path. Current-only mutable resources keep
# the recorded version on the edge and point to their current head, never fake a historic snapshot.
BUSINESS_EDGES = """SELECT business_id,revision,resource_kind,resource_id,resource_version,path
 FROM platform_business.dependency_edges ORDER BY business_id,revision,path"""
AGENT_EDGES = """SELECT a.agent_id,a.revision,c.business_version_id,c.capability_id,
 c.capability_version,c.publication_id,p.payload#>>'{declaration,name}' capability_name
 FROM platform_agent.version_capabilities c
 JOIN platform_publication.candidates p ON p.id=c.candidate_id
 JOIN platform_agent.versions a ON a.id=c.version_id"""
DRAFT_AGENT_EDGES = """
 SELECT a.id agent_id,a.revision,c.business_version_id,c.capability_id,p.id publication_id,
 c.payload#>>'{declaration,name}' capability_name
 FROM platform_agent.agents a CROSS JOIN LATERAL
 jsonb_array_elements_text(a.payload#>'{configuration,publication_ids}') x
 JOIN platform_publication.publications p ON p.id=x.value::uuid
 JOIN platform_publication.candidates c ON c.id=p.candidate_id"""
KNOWLEDGE_EDGES = """SELECT asset_id,revision,file_id FROM platform_content.source"""
POLICY_EDGES = """SELECT policy_id,version,role_id,role_version
 FROM platform_business_policy.role_dependencies"""
