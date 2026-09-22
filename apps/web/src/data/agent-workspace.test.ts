import { describe, expect, it } from 'vitest';
import { MockRepository } from './mock';
import { HttpRepository } from './http';
import { PlatformService } from './service';
import { initialRecords } from './fixtures';
import { enrichBusinessAgentFixtures } from './business-agent-fixtures';
import { AgentWorkspaceService } from './agent-workspace';
const setup=()=>{const platform=new PlatformService(new MockRepository(undefined,enrichBusinessAgentFixtures(initialRecords())),new HttpRepository());return {platform,agent:new AgentWorkspaceService(platform)};};
describe('Agent workspace public commands',()=>{
  it('projects a compact frozen source summary instead of rendering structured Deployment snapshot JSON',async()=>{
    const {platform,agent}=setup(),published=await platform.get('agents','agent1'),upper=await platform.get('policies','policy1'),deployment=await platform.get('deployments','deploy1');
    const projected=agent.effectiveModelPolicy(published,upper,deployment);
    expect(projected.sourceSummary).toBe('Agent agent1 / v1.0.0 / Revision 1');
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
    expect(invalid.errors.concurrency).toContain('收紧');
    expect(await platform.get('deployments',deployment.id)).toEqual(deployment);
  });
  it('applies an exact published Business selection without mutating Business or granting roles',async()=>{
    const {platform,agent}=setup(),draft=await platform.get('agents','agent2'),source=await platform.get('businesses','biz1'),roles=await platform.list('business-roles');
    const saved=await agent.selectBusinesses(draft,['biz1']);
    expect(saved.links).toContain('cap1');
    expect(saved.fields.business_ids).toBe(JSON.stringify(['biz1']));
    expect(await platform.get('businesses','biz1')).toEqual(source);
    expect(await platform.list('business-roles')).toEqual(roles);
    await expect(agent.selectBusinesses(saved,['biz2'])).rejects.toThrow('已发布');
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
    await expect(agent.selectBusinesses(draft,['biz1'])).rejects.toThrow('发布来源');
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
});
