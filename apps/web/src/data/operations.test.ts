import { describe,it,expect } from 'vitest';
import { PlatformService } from './service';
import { MockRepository } from './mock';
import { HttpRepository } from './http';
import { bindChannel, decideWork, deployAgent, promoteDeployment, runTest } from './operations';
const setup=()=>new PlatformService(new MockRepository(),new HttpRepository('/api'));
describe('preview operations contracts',()=>{
  it('compares actual output and blocks promotion until all regression cases pass',async()=>{
    const s=setup();const deployment=await deployAgent('agent1',s);
    const confirmation={actorId:'u1',reason:'已核对同版本候选和影响',confirmed:true};
    await expect(promoteDeployment(deployment,s,confirmation)).rejects.toThrow('回归');
    for(const test of await s.list('tests'))expect((await runTest(test,false,s)).status).toBe('通过');
    const prod=await promoteDeployment(deployment,s,confirmation);
    expect(prod.fields.version).toBe(deployment.fields.version);expect(prod.fields.snapshot).toBe(deployment.fields.snapshot);
    const channel=await s.get('channels','channel1');const changed=await bindChannel(channel,prod,s);expect(changed.fields.deployment).toBe(prod.id);
    const rollback=await bindChannel(changed,deployment,s);expect(rollback.fields.deployment).toBe(deployment.id);
  });
  it('records failures and rejects draft deployments',async()=>{
    const s=setup();expect((await runTest(await s.get('tests','test1'),true,s)).status).toBe('失败');
    await expect(deployAgent('agent2',s)).rejects.toThrow('不可变');
  });
  it('requires an approval comment and cannot process completed work twice',async()=>{
    const s=setup();const work=await s.get('work','work1');
    await expect(decideWork(work,'approved','',s)).rejects.toThrow('意见');
    const done=await decideWork(work,'approved','已核对',s,'u2');
    await expect(decideWork(done,'rejected','重复',s)).rejects.toThrow('已处理');
    expect((await s.get('instances','instance1')).id).toBe('instance1');
  });
});
