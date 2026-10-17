import { describe, expect, it } from 'vitest';
import { MockRepository } from './mock';
import { HttpRepository } from './http';
import { PlatformService } from './service';
import { initialRecords } from './fixtures';
import { enrichBusinessAgentFixtures } from './business-agent-fixtures';
import { AgentWorkspaceService } from './agent-workspace';
import { DataError } from './contracts';
import { captureReleaseSnapshot } from './release-snapshot';
const setup=()=>{const platform=new PlatformService(new MockRepository(undefined,enrichBusinessAgentFixtures(initialRecords())),new HttpRepository());return {platform,agent:new AgentWorkspaceService(platform)};};
describe('Agent workspace public commands',()=>{
  it('projects a compact frozen source summary instead of rendering structured Deployment snapshot JSON',async()=>{
    const {platform,agent}=setup(),published=await platform.get('agents','agent1'),upper=await platform.get('policies','policy1'),deployment=await platform.get('deployments','deploy1');
    const projected=agent.effectiveModelPolicy(published,upper,deployment);
    expect(projected.sourceSummary).toBe('智能体 agent1 / v1.0.0 / 修订 1');
    expect(agent.effectiveModelPolicy(published,upper,{...deployment,fields:{...deployment.fields,snapshot:'legacy-evidence'}}).sourceSummary).toBe('部署来源快照待验证');
    expect(await platform.get('deployments',deployment.id)).toEqual(deployment);
  });
  it('projects a frozen deployment policy and rejects overrides that loosen its Agent boundary',async()=>{
    const {platform,agent}=setup(),published=await platform.get('agents','agent1'),upper=await platform.get('policies','policy1'),deployment=await platform.get('deployments','deploy1');
    const snapshot={...agent.modelPolicy(published),concurrency:8,timeout:45,dailyTokens:3000000};
    const fixed={...deployment,fields:{...deployment.fields,model_policy_snapshot:JSON.stringify(snapshot),model_policy_override:JSON.stringify({concurrency:4,timeout:20})}};
    const projected=agent.effectiveModelPolicy(published,upper,fixed);
    expect(projected.effective).toMatchObject({concurrency:4,timeout:20,dailyTokens:3000000});
    expect(projected.source).toBe('deployment-snapshot');
    expect(projected.errors).toEqual({});
    const invalid=agent.effectiveModelPolicy(published,upper,{...fixed,fields:{...fixed.fields,model_policy_override:JSON.stringify({concurrency:16})}});
    expect(invalid.effective).toBeUndefined();
    expect(invalid.errors.concurrency).toBe('部署覆盖只能收紧智能体约束');
    expect(await platform.get('deployments',deployment.id)).toEqual(deployment);
  });
  it('applies an exact published Business selection without mutating Business or granting roles',async()=>{
    const {platform,agent}=setup(),draft=await platform.get('agents','agent2'),source=await platform.get('businesses','biz1'),roles=await platform.list('business-roles');
    const saved=await agent.selectBusinesses(draft,['biz1']);
    expect(saved.links).toContain('cap1');
    expect(saved.fields.business_ids).toBe(JSON.stringify(['biz1']));
    expect(await platform.get('businesses','biz1')).toEqual(source);
    expect(await platform.list('business-roles')).toEqual(roles);
    await expect(agent.selectBusinesses(saved,['biz2'])).rejects.toThrow('只能选择已发布业务与明确版本');
  });
  it('preserves Business Required Knowledge when Extra Knowledge is cleared',async()=>{
    const {platform,agent}=setup(),draft=await platform.get('agents','agent1-draft');
    const saved=await agent.saveKnowledge(draft,[]);
    expect(saved.links).toContain('knowledge1');
    expect(saved.fields.required_knowledge).toBe(JSON.stringify(['knowledge1']));
    await expect(agent.saveKnowledge(saved,['knowledge2'])).rejects.toThrow('已发布');
  });
  it('does not assemble a Capability whose publication revision differs from the selected Business version',async()=>{
    const records=enrichBusinessAgentFixtures(initialRecords());
    for(const cap of records.filter(row=>row.module==='capabilities'&&row.fields.business==='biz1'))cap.fields.source_revision=99;
    const platform=new PlatformService(new MockRepository(undefined,records),new HttpRepository()),agent=new AgentWorkspaceService(platform),draft=await platform.get('agents','agent2');
    await expect(agent.selectBusinesses(draft,['biz1'])).rejects.toThrow('业务尚无具备发布来源的已发布业务能力');
    expect(await platform.get('agents',draft.id)).toEqual(draft);
  });
  it('rejects invalid model limits without changing the effective Agent revision',async()=>{
    const {platform,agent}=setup(),draft=await platform.get('agents','agent1-draft');
    const policy=agent.modelPolicy(draft);
    await expect(agent.saveModelPolicy(draft,{...policy,concurrency:0,timeout:300})).rejects.toThrow('并发');
    expect(await platform.get('agents',draft.id)).toEqual(draft);
  });
  it('uses the configured platform timeout ceiling instead of a hardcoded Agent allowance',async()=>{
    const {platform,agent}=setup(),draft=await platform.get('agents','agent1-draft'),upper=await platform.get('policies','policy1');
    await platform.save({...upper,fields:{...upper.fields,max_timeout:10,data_location:'local',cloud_fallback:false}});
    await expect(agent.saveModelPolicy(draft,{...agent.modelPolicy(draft),timeout:20})).rejects.toThrow('10');
    expect(await platform.get('agents',draft.id)).toEqual(draft);
  });
  it('confirms only Router clarification while leaving integration and test blockers in place',async()=>{
    const {platform,agent}=setup(),draft=await platform.get('agents','agent1-draft');
    const saved=await agent.confirmRouter(draft,'先按上下文过滤，仍有歧义则澄清');
    expect(saved.fields.router_confirmed).toBe(true);
    expect(saved.status).toBe('Draft');
    expect(saved.fields.tests_passed).toBe(false);
    expect(saved.links).toEqual(draft.links);
  });
  it.each([
    ['rpm','每分钟请求数'],['tpm','每分钟词元数'],['output','最大输出词元数'],['dailyTokens','每日词元数'],
  ] as const)('rejects invalid %s with a localized message while preserving its raw policy key',async(key,label)=>{
    const {platform,agent}=setup(),draft=await platform.get('agents','agent1-draft');
    const policy={...agent.modelPolicy(draft),[key]:0},before=structuredClone(policy);
    const failure:unknown=await agent.saveModelPolicy(draft,policy).catch((error:unknown)=>error);
    expect(failure).toBeInstanceOf(DataError);
    expect(failure).toMatchObject({code:'validation',message:label+'必须为正整数'});
    expect(agent.policyErrors(policy,await platform.get('policies','policy1'))).toEqual({[key]:label+'必须为正整数'});
    expect(policy).toEqual(before);
    expect(await platform.get('agents',draft.id)).toEqual(draft);
  });
  it('keeps stale and published revisions immutable when their errors are localized',async()=>{
    const {platform,agent}=setup(),draft=await platform.get('agents','agent1-draft'),published=await platform.get('agents','agent1');
    const latest=await platform.save({...draft,description:'独立并发修订示例（虚构）'});
    for(const [record,message] of [[draft,'智能体基础修订已变化，请保留输入并重新确认'],[published,'智能体版本已发布且不可修改，请创建新修订']] as const){
      const failure:unknown=await agent.confirmRouter(record,'保留用户输入 Agent / Channel（虚构）').catch((error:unknown)=>error);
      expect(failure).toBeInstanceOf(DataError);
      expect(failure).toMatchObject({code:'conflict',message});
    }
    expect(await platform.get('agents',draft.id)).toEqual(latest);
    expect(await platform.get('agents',published.id)).toEqual(published);
  });
  it('localizes fixture display names without changing fixed references or release snapshots',()=>{
    const records=initialRecords(),agent=records.find(row=>row.id==='agent1')!,legacy=structuredClone(records);
    const names=[['agent1','企业服务智能体'],['agent1-draft','企业服务智能体'],['agent-queued','企业服务智能体 · 排队超时示例'],['deploy1','企业服务 · 测试环境'],['deploy2','企业服务 · 生产环境']];
    for(const [id,name] of names)expect(records.find(row=>row.id===id)?.name).toBe(name);
    for(const row of legacy){
      if(['agent1','agent1-draft'].includes(row.id))row.name='企业服务 Agent';
      if(row.id==='agent-queued')row.name='企业服务 Agent · 排队超时示例';
      if(row.id==='deploy1'){row.name='企业服务 · TEST';row.description='已验证的不可变 Agent Version';}
      if(row.id==='deploy2')row.name='企业服务 · PROD';
    }
    const snapshot=captureReleaseSnapshot(agent,records);
    expect(snapshot).toEqual(captureReleaseSnapshot(legacy.find(row=>row.id==='agent1')!,legacy));
    expect(snapshot.agent).toEqual({id:'agent1',version:'1.0.0',revision:1});
    expect(agent).toMatchObject({status:'Published',fields:{channel:'Web / H5',code:'enterprise-service',version:'1.0.0'}});
    expect(records.find(row=>row.id==='agent1-draft')).toMatchObject({status:'Draft',fields:{version:'1.3.0-draft',derived_from:'agent1'}});
    for(const [id,environment] of [['deploy1','TEST'],['deploy2','PROD']]){
      const deployment=records.find(row=>row.id===id)!;
      expect(deployment.fields).toMatchObject({agent:'agent1',version:'1.0.0',environment});
      expect(JSON.parse(String(deployment.fields.snapshot))).toEqual(snapshot);
    }
    expect(records.find(row=>row.id==='deploy1')?.description).toBe('已验证的不可变智能体版本');
  });
});
