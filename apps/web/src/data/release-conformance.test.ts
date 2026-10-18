import { expect, it } from 'vitest';
import { PlatformService } from './service';
import { MockRepository } from './mock';
import { HttpRepository } from './http';
import { deployAgent } from './operations';
import { releasePreflight,saveDeploymentPolicyDraft } from './release';
import { readReleaseSnapshot, compareReleaseSnapshots } from './release-snapshot';
import { deploymentPolicyView, saveDeploymentPolicyOverride } from './deployment-policy';
const setup=()=>new PlatformService(new MockRepository(),new HttpRepository('/api'));

it('captures blueprint-only knowledge dependencies and blocks missing fixed references',async()=>{
  const service=setup(),business=await service.get('businesses','biz1');
  const blueprint=JSON.parse(String(business.fields.blueprint));blueprint.requiredKnowledge.push('knowledge-blueprint-only');
  await service.mock.update({...business,fields:{...business.fields,blueprint:JSON.stringify(blueprint)}});
  const deployment=await deployAgent('agent1',service);
  expect(readReleaseSnapshot(deployment)?.dependencies.find(row=>row.id==='knowledge-blueprint-only')).toMatchObject({category:'Knowledge',status:'Missing',revision:0});
  expect((await releasePreflight(deployment,service)).find(row=>row.id==='knowledge')?.passed).toBe(false);
});

it('uses the explicit platform max_timeout and frozen Agent limits, not default timeout or an unrelated monetary budget',async()=>{
  const service=setup(),deployment=await service.get('deployments','deploy1');
  const view=await deploymentPolicyView(deployment,service);
  expect(view.limits).toEqual({concurrency:8,dailyTokens:3000000,timeout:45});
  expect(view.monetaryBudgetCeiling).toBeUndefined();
  await expect(saveDeploymentPolicyDraft(deployment,100,20,'不能把默认预算当最大值',service)).rejects.toThrow('上限未明确定义');
  expect(view.pools.some(row=>row.purpose==='fast'&&row.id==='model1'&&row.revision===1)).toBe(true);
  const draft=await saveDeploymentPolicyOverride(deployment,{concurrency:6,dailyTokens:2500000,timeout:40},'收紧固定Agent上限',service);
  expect(draft.fields).toMatchObject({kind:'deployment-policy',concurrency:6,dailyTokens:2500000,timeout:40,parent_revision:deployment.revision,requires_revalidation:true});
  expect(await service.get('deployments',deployment.id)).toEqual(deployment);
  await expect(saveDeploymentPolicyOverride(deployment,{concurrency:9,dailyTokens:2500000,timeout:40},'越界',service)).rejects.toThrow('并发');
  await expect(saveDeploymentPolicyOverride(deployment,{concurrency:6,dailyTokens:3000001,timeout:40},'越界',service)).rejects.toThrow('词元');
  await expect(saveDeploymentPolicyOverride(deployment,{concurrency:6,dailyTokens:2500000,timeout:46},'越界',service)).rejects.toThrow('超时');
});

it('fails closed for missing explicit ceilings, NaN, stale deployments and stale platform boundaries',async()=>{
  const service=setup(),deployment=await service.get('deployments','deploy1'),policy=await service.get('policies','policy1');
  await expect(saveDeploymentPolicyOverride(deployment,{concurrency:NaN,dailyTokens:100,timeout:20},'无效',service)).rejects.toThrow('并发');
  const fields={...policy.fields};delete fields.max_timeout;
  await service.save({...policy,fields});
  expect((await deploymentPolicyView(deployment,service)).limits.timeout).toBeUndefined();
  await expect(saveDeploymentPolicyOverride(deployment,{concurrency:1,dailyTokens:100,timeout:20},'没有明确上限',service)).rejects.toThrow('平台请求超时上限');
  const currentPolicy=await service.get('policies','policy1');
  await service.save({...currentPolicy,fields:{...currentPolicy.fields,max_timeout:10}});
  await expect(saveDeploymentPolicyOverride(deployment,{concurrency:1,dailyTokens:100,timeout:20},'旧值不能沿用',service)).rejects.toThrow('超时');
  await service.mock.update({...deployment,status:'已暂停'});
  await expect(saveDeploymentPolicyOverride(deployment,{concurrency:1,dailyTokens:100,timeout:5},'旧部署',service)).rejects.toThrow('部署已变化');
});

it('captures exact categorized dependencies once; later Agent or resource edits do not rewrite deployment evidence',async()=>{
  const service=setup(),deployment=await deployAgent('agent1',service);
  const snapshot=readReleaseSnapshot(deployment);
  expect(snapshot?.agent).toMatchObject({id:'agent1',version:'1.0.0',revision:1});
  expect(snapshot?.dependencies.find(row=>row.id==='cap1')).toMatchObject({category:'Business Capability',version:'1.0.0',revision:1});
  expect(snapshot?.dependencies.find(row=>row.id==='knowledge1')).toMatchObject({category:'Knowledge',version:'1.2.0',revision:1});
  expect(snapshot?.dependencies.some(row=>row.category==='Business Role')).toBe(true);
  const original=String(deployment.fields.snapshot),agent=await service.get('agents','agent1'),knowledge=await service.get('knowledge','knowledge1');
  const revised=await service.revise(agent);await service.save({...revised,description:'later draft metadata'});
  expect((await service.get('deployments',deployment.id)).fields.snapshot).toBe(original);
  await service.mock.update({...knowledge,status:'disabled'});
  expect((await service.get('deployments',deployment.id)).fields.snapshot).toBe(original);
  const checks=await releasePreflight(deployment,service);
  expect(checks.find(row=>row.id==='snapshot')?.passed).toBe(false);
  const comparison=compareReleaseSnapshots(deployment,{...deployment,fields:{...deployment.fields,snapshot:'opaque-old-id'}});
  expect(comparison.some(row=>row.category==='Knowledge'&&row.current.includes('1.2.0'))).toBe(true);
  expect(comparison.some(row=>row.candidate.includes('证据缺失'))).toBe(true);
});

it('fails closed on opaque historic snapshots instead of inferring frozen facts from the current Agent',async()=>{
  const service=setup(),deployment=await service.get('deployments','deploy1');
  const legacy={...deployment,fields:{...deployment.fields,snapshot:'snapshot-demo-legacy'}};
  expect(readReleaseSnapshot(legacy)).toBeNull();
  const checks=await releasePreflight(legacy,service);
  expect(checks.find(row=>row.id==='snapshot')?.passed).toBe(false);
  expect(checks.find(row=>row.id==='snapshot')?.detail).toContain('重新创建');
});

it('localizes comparison summaries without mutating captured dependencies, original names or model policy JSON',async()=>{
 const service=setup(),deployment=await deployAgent('agent1',service),before=structuredClone(deployment),snapshot=readReleaseSnapshot(deployment)!;
 const rows=compareReleaseSnapshots(undefined,deployment);expect(rows.some(row=>row.category==='Business Capability'&&row.candidate.includes('已发布'))).toBe(true);expect(rows.find(row=>row.key==='model-policy')).toMatchObject({name:'固定智能体模型策略',candidate:JSON.stringify(snapshot.modelPolicy)});
 expect(readReleaseSnapshot(deployment)).toEqual(snapshot);expect(deployment).toEqual(before);expect(snapshot.dependencies.some(row=>row.status==='Published')).toBe(true);
});
