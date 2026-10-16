import { describe, expect, it } from 'vitest';
import { MockRepository } from './mock';
import { HttpRepository } from './http';
import { PlatformService } from './service';
import { BusinessWorkspaceService } from './business-workspace';
import { workflowXml, interviewDraft, saveBusiness, confirmDependencies } from './business';

const setup = () => { const platform = new PlatformService(new MockRepository(), new HttpRepository()); return { platform, business: new BusinessWorkspaceService(platform) }; };
describe('Business workspace public commands', () => {
  it('reprojects an edited BPMN graph instead of retaining obsolete formal example branches',async()=>{
    const {platform,business}=setup(),draft=await platform.get('businesses','biz1-draft');
    const saved=await business.saveWorkflow(draft,workflowXml(['自定义步骤'],['custom-step']));
    const graph=business.blueprint(saved).projections?.roles;
    expect(graph?.nodes.some(node=>node.nodeId==='custom-step')).toBe(true);
    expect(graph?.nodes.some(node=>node.id==='amount')).toBe(false);
    expect(graph?.edges).toHaveLength(2);
  });
  it('keeps an accepted reminder branch in both the formal swimlane and saved BPMN graph',async()=>{
    const {platform,business}=setup(),draft=await platform.get('businesses','biz1-draft');
    const proposal=await business.proposeReminder(draft,'department',24,'等待24小时 → 提醒');
    const saved=await business.accept(draft,proposal),blueprint=business.blueprint(saved);
    expect(blueprint.projections?.roles?.nodes.some(node=>node.nodeId==='reminder-'+proposal.id)).toBe(true);
    expect(String(saved.fields.bpmn_xml)).toContain('attachedToRef="department"');
    expect(String(saved.fields.bpmn_xml)).toContain('PT24H');
    expect(String(saved.fields.bpmn_xml)).toContain('sourceRef="amount" targetRef="create-order"');
  });
  it('generates knowledge requirements when the saved BPMN change introduces a knowledge-dependent task',async()=>{
    const {platform,business}=setup(),draft=await platform.get('businesses','biz2');
    const saved=await business.saveWorkflow(draft,workflowXml(['依据安全操作规程核查','反馈'],['safety-review','reply']));
    const requirement=(await platform.list('requirements')).find(row=>row.fields.business===saved.id&&row.fields.source_node==='safety-review');
    expect(requirement?.fields).toMatchObject({origin:'business-analysis',source_revision:saved.revision,knowledge:'',version:''});
    expect(requirement?.status).toBe('Missing Dependency');
  });
  it('does not treat a Confirmed requirement with a missing knowledge version as a satisfied dependency',async()=>{
    const {platform,business}=setup(),source=await platform.get('businesses','biz1'),requirement=await platform.get('requirements','requirement1');
    await platform.save({...requirement,status:'Confirmed',fields:{...requirement.fields,knowledge:'missing-asset',version:'1.2.0',coverage_confirmed:true,validity_confirmed:true,access_confirmed:true}});
    const readiness=await business.readiness(source);
    expect(readiness.facts.find(fact=>fact.label==='Business Required Knowledge')?.state).toBe('Missing Dependency');
    expect(readiness.test).toBe(false);
  });
  it('does not infer human role confirmation from an enabled role reference alone',async()=>{
    const {platform,business}=setup(),source=await platform.get('businesses','biz1');
    const blueprint=business.blueprint(source);for(const node of blueprint.nodes)delete node.roleConfirmed;
    const readiness=await business.readiness({...source,fields:{...source.fields,blueprint:JSON.stringify(blueprint)}});
    expect(readiness.facts.find(fact=>fact.label==='全局角色引用')?.state).toBe('Needs Confirmation');
    expect(readiness.design).toBe(false);
  });
  it('does not leave an independent Business revision when a new published capability declaration is invalid',async()=>{
    const {platform,business}=setup(),published=await platform.get('businesses','biz1'),before=await platform.list('businesses');
    await expect(business.reviseCapability(published,{name:'能力修订',code:'purchase.create_order',version:'1.1.1-draft',kind:'Action',input:'',output:'result',permission:'明确范围',precondition:'明确条件',executionBinding:'cap3'})).rejects.toThrow('契约');
    expect(await platform.list('businesses')).toEqual(before);
    expect(await platform.get('businesses',published.id)).toEqual(published);
  });
  it('creates no orphan declaration when concurrent new contracts lose the Business revision race',async()=>{
    const {platform,business}=setup(),owner=await platform.get('businesses','biz1-draft');
    const contract={name:'显式能力',code:'new.race.first',version:'1.0.0-draft',kind:'Action' as const,input:'input',output:'result',permission:'明确范围',precondition:'明确条件',executionBinding:'cap3'};
    const outcomes=await Promise.allSettled([business.declareCapability(owner,contract),business.declareCapability(owner,{...contract,code:'new.race.second'})]);
    expect(outcomes.filter(outcome=>outcome.status==='fulfilled')).toHaveLength(1);
    expect((await platform.list('capabilities')).filter(cap=>String(cap.fields.code).startsWith('new.race.'))).toHaveLength(1);
    expect((await platform.get('businesses',owner.id)).revision).toBe(owner.revision+1);
  });
  it('keeps a Business Capability code fixed when editing its Draft contract',async()=>{
    const {platform,business}=setup(),draft=await platform.get('businesses','biz1-draft'),cap=await platform.get('capabilities','cap-order-draft');
    await expect(business.declareCapability(draft,{name:cap.name,code:'different.identity',version:String(cap.fields.version),kind:'Action',input:String(cap.fields.input),output:String(cap.fields.output),permission:String(cap.fields.permission),precondition:String(cap.fields.precondition),executionBinding:'cap3'},cap)).rejects.toThrow('编码');
    expect(await platform.get('capabilities',cap.id)).toEqual(cap);
    expect(await platform.get('businesses',draft.id)).toEqual(draft);
  });
  it('does not partly edit a capability when concurrent edits lose the Business revision race',async()=>{
    const {platform,business}=setup();let owner=await platform.get('businesses','biz1-draft');
    const contract={name:'显式能力',code:'test.first',version:'1.0.0-draft',kind:'Action' as const,input:'original',output:'result',permission:'明确范围',precondition:'明确条件',executionBinding:'cap3'};
    const first=await business.declareCapability(owner,contract);owner=await platform.get('businesses',owner.id);
    const second=await business.declareCapability(owner,{...contract,code:'test.second'});owner=await platform.get('businesses',owner.id);
    const outcomes=await Promise.allSettled([business.declareCapability(owner,{...contract,input:'changed'},first),business.declareCapability(owner,{...contract,code:'test.second',input:'changed'},second)]);
    expect(outcomes.filter(outcome=>outcome.status==='fulfilled')).toHaveLength(1);
    const saved=[await platform.get('capabilities',first.id),await platform.get('capabilities',second.id)];
    expect(saved.filter(cap=>cap.fields.input==='changed')).toHaveLength(1);
    expect((await platform.get('businesses',owner.id)).revision).toBe(owner.revision+1);
  });
  it('creates only the explicitly confirmed Business capability contract without exposing internal nodes',async()=>{
    const {platform,business}=setup(),draft=await platform.get('businesses','biz1-draft');
    const before=await platform.list('capabilities');
    const declared=await business.declareCapability(draft,{name:'创建订单',code:'purchase.create-order',version:'1.1.0-draft',kind:'Action',input:'requestId, amount',output:'orderId, status',permission:'Resource=Order; Action=Create; Scope=current; Condition=approved',precondition:'申请已审批且金额匹配',executionBinding:'cap3'});
    expect(declared.status).toBe('Draft');
    expect(declared.description).toBe('由业务明确声明的对外契约');
    expect(declared.fields).toMatchObject({scope:'business',business:draft.id,contract_confirmed:true,code:'purchase.create-order',execution_binding:'cap3',input:'requestId, amount',output:'orderId, status'});
    expect(declared.links).toEqual([draft.id,'cap3']);
    expect((await platform.list('capabilities')).length-before.length).toBe(1);
    const revised=await platform.get('businesses',draft.id);
    expect(revised.revision).toBeGreaterThan(draft.revision);
    expect(revised.fields.tests_passed).toBe(false);
    expect(revised.fields.production_approved).toBe(false);
  });
  it('generates unresolved knowledge requirements from Business analysis with stable node provenance',async()=>{
    const {platform,business}=setup();
    const draft=await business.start('供应商接入','接收申请 → 依据供应商准入制度核查 → 完成反馈');
    const generated=(await platform.list('requirements')).filter(row=>row.fields.business===draft.id);
    expect(generated).toHaveLength(1);
    expect(generated[0].fields).toMatchObject({origin:'business-analysis',source_node:'node-1',source_revision:draft.revision,knowledge:'',version:'',required:true});
    expect(generated[0].status).toBe('Missing Dependency');
    expect((await business.readiness(draft)).test).toBe(false);
  });
  it('detects a new requirement from a Business supplement and does not duplicate it when the same note is sent again',async()=>{
    const {platform,business}=setup();const draft=await business.start('独立业务','接收申请 → 完成反馈');
    const updated=await business.supplement(draft,'需要参考服务操作手册');
    const repeated=await business.supplement(updated,'需要参考服务操作手册');
    const generated=(await platform.list('requirements')).filter(row=>row.fields.business===draft.id);
    expect(generated).toHaveLength(1);
    expect(generated[0].fields).toMatchObject({origin:'business-analysis',source_node:'analysis-note-0',source_revision:updated.revision,knowledge:''});
    expect(business.blueprint(repeated).nodes.map(node=>node.name)).toEqual(['接收申请','完成反馈']);
    expect(generated[0].status).toBe('Missing Dependency');
  });
  it('generates a requirement after a confirmed node change introduces a knowledge dependency',async()=>{
    const {platform,business}=setup(),draft=await business.start('业务变更','接收申请 → 完成反馈');
    const node=business.blueprint(draft).nodes[0];const saved=await business.saveNode(draft,{...node,precondition:'依据服务规程确认资料'});
    const requirements=(await platform.list('requirements')).filter(row=>row.fields.business===draft.id);
    expect(requirements).toHaveLength(1);
    expect(requirements[0].fields.source_revision).toBe(saved.revision);
    expect(requirements[0].fields.source_node).toBe(node.id);
    expect(requirements[0].status).toBe('Missing Dependency');
  });
  it('derives an independent draft with lineage without modifying the source Business', async () => {
    const { platform, business } = setup();
    const source = await platform.get('businesses', 'biz1');
    const draft = await business.derive(source, '独立的新业务');
    expect(draft.id).not.toBe(source.id);
    expect(draft.status).toBe('Draft');
    expect(draft.fields.derived_from).toBe(source.id);
    expect(draft.fields.readiness).toBe('Needs Confirmation');
    expect(await platform.get('businesses', 'biz1')).toEqual(source);
  });
  it('requires fresh role confirmation on a derived draft even when the source references enabled roles',async()=>{
    const {platform,business}=setup(),source=await platform.get('businesses','biz1');
    const prepared=business.blueprint(source);prepared.nodes=prepared.nodes.map(node=>({...node,roleRef:'br1'}));prepared.rules='已确认规则';prepared.permission='已确认范围';
    const draft=await business.derive({...source,fields:{...source.fields,blueprint:JSON.stringify(prepared)}},'新的独立业务');
    const readiness=await business.readiness(draft);
    expect(readiness.design).toBe(false);
    expect(readiness.facts.find(fact=>fact.label==='全局角色引用')?.state).toBe('Needs Confirmation');
  });
  it('does not let the legacy dependency confirmation command declare production readiness',async()=>{
    const draft=await interviewDraft('依赖确认边界','接收 → 确认');
    const withWorkflow=await saveBusiness({...draft,fields:{...draft.fields,workflow:'接收 → 确认'}},'定义流程');
    const confirmed=await confirmDependencies(withWorkflow,'br1','cap3','knowledge1');
    expect(confirmed.fields.readiness).not.toBe('Ready');
    expect(confirmed.fields.production_approved).not.toBe(true);
  });
  it('confirms only a node role without claiming missing dependencies are ready or assigning a user role', async () => {
    const { platform, business } = setup();
    const source = await platform.get('businesses', 'biz2');
    const before = await platform.list('business-roles');
    const node = business.blueprint(source).nodes[0];
    const saved = await business.confirmRole(source, node.id, 'br2');
    expect(business.blueprint(saved).nodes[0].roleRef).toBe('br2');
    expect(saved.fields.readiness).not.toBe('Ready');
    expect(await platform.list('business-roles')).toEqual(before);
  });
  it('accepts a reminder proposal as a new draft revision while retaining its missing notification dependency', async () => {
    const { platform, business } = setup();
    const source = await platform.get('businesses', 'biz2');
    const node = business.blueprint(source).nodes[0];
    const proposal = await business.proposeReminder(source, node.id, 24, '超时提醒处理人');
    const saved = await business.accept(source, proposal);
    expect(saved.revision).toBeGreaterThan(source.revision);
    expect(business.blueprint(saved).nodes.some(item => item.kind === 'reminder' && item.hours === 24)).toBe(true);
    expect(business.blueprint(saved).extraDependencies).toContain('notification');
    const before=structuredClone(saved),readiness=await business.readiness(saved);
    expect(readiness.facts.find(fact=>fact.label==='Enterprise Capability')).toEqual({label:'Enterprise Capability',state:'Missing Dependency',detail:'repair-provider、通知'});
    expect(saved).toEqual(before);
    expect((await platform.list('revisions')).find(row=>row.fields.target===source.id&&row.fields.revision===saved.revision)?.name).toBe('修订 '+saved.revision);
    expect(saved.fields.readiness).toBe('Missing Dependency');
    await expect(business.accept(source, proposal)).rejects.toThrow('修订');
  });
  it('rejects incompatible capability bindings without mutating the draft', async () => {
    const { platform, business } = setup();
    const source = await platform.get('businesses', 'biz2');
    const node = business.blueprint(source).nodes[0];
    const rejected=business.bindCapability(source,node.id,'cap2');
    await expect(rejected).rejects.toThrow('只能绑定已发布企业能力');
    await expect(rejected).rejects.toMatchObject({code:'validation'});
    expect(await platform.get('businesses', source.id)).toEqual(source);
  });
  it('saves structured field configuration only on the draft and rejects duplicate field codes', async () => {
    const { platform, business } = setup(); const source = await platform.get('businesses', 'biz2');
    const field = { id:'contact',name:'联系号码',code:'phone',type:'string',required:true,sensitive:true,nodes:['node-0'],validation:'手机号格式校验' };
    const saved = await business.saveField(source, field);
    expect(business.blueprint(saved).fields.find(item=>item.id==='contact')?.sensitive).toBe(true);
    await expect(business.saveField(saved, {...field,id:'other'})).rejects.toThrow('编码');
  });
  it('separates design facts from test and production readiness rather than treating a selected role as complete', async () => {
    const { platform, business } = setup(); const draft = await platform.get('businesses', 'biz2');
    const readiness = await business.readiness(draft);
    expect(readiness.production).toBe(false);
    expect(readiness.facts.some(fact=>fact.state==='Missing Dependency')).toBe(true);
    expect(readiness.confirmed).toBeLessThan(readiness.total);
  });
  it('keeps BPMN task edits and the blueprint projections on the same draft revision',async()=>{
    const {platform,business}=setup(),draft=await platform.get('businesses','biz2');
    const saved=await business.saveWorkflow(draft,workflowXml(['接收请求','核查条件','完成反馈']));
    expect(business.blueprint(saved).nodes.map(node=>node.name)).toEqual(['接收请求','核查条件','完成反馈']);
    expect(saved.fields.tests_passed).toBe(false);
    expect(saved.fields.readiness).toBe('Needs Confirmation');
  });
  it('keeps a configured node name consistent with the saved BPMN graph without changing its identity',async()=>{
    const {platform,business}=setup(),draft=await platform.get('businesses','biz2');
    const saved=await business.saveWorkflow(draft,workflowXml(['接收请求','完成反馈'],['receive','reply']));
    const node=business.blueprint(saved).nodes[0];
    const edited=await business.saveNode(saved,{...node,name:'接收 & 核查',precondition:'已确认'});
    expect(edited.fields.bpmn_xml).toContain('id="receive" name="接收 &amp; 核查"');
    expect(edited.fields.bpmn_xml).toContain('sourceRef="receive" targetRef="reply"');
  });
});
