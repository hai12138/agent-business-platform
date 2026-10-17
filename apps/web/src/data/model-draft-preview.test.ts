import { expect,it } from 'vitest';
import { PlatformService } from './service';
import { MockRepository } from './mock';
import { HttpRepository } from './http';
import { previewModelConnection,saveModelDraft } from './system-admin';
const setup=()=>new PlatformService(new MockRepository(),new HttpRepository());
it('tests the current unsaved model draft without changing registry or referenced production revision',async()=>{
 const service=setup(),original=await service.get('models','model1'),before=await service.list('models');
 const input={name:'未保存模型修订',fields:{...original.fields,endpoint:'https://changed.example.test/v1',claimed_capabilities:'["Vision"]'}};
 const result=await previewModelConnection(input,original,service);
 expect(result).toMatchObject({health:'healthy',evidenceKind:'synthetic-preview',sourceRevision:original.revision});
 expect(result.input.fields.endpoint).toBe('https://changed.example.test/v1');
 expect(result.capabilities).toContain('Chat');expect(result.capabilities).not.toContain('Vision');
 expect(result.evidence[0]).toEqual({stage:'连接握手',status:'passed',detail:'合成适配器连接示例通过；不是实际网关连通证明'});
 expect(result.evidence[2]).toEqual({stage:'能力探测',status:'passed',detail:'仅验证合成适配器明确返回的能力，不采用声明能力'});
 expect(result.input).toEqual(input);expect(input.fields.claimed_capabilities).toBe('["Vision"]');
 expect(await service.list('models')).toEqual(before);
 const saved=await saveModelDraft(input,original,service);expect(saved.status).toBe('Draft');expect(saved.fields.health).toBe('unverified');expect(saved.fields.verified_capabilities).toBe('[]');
 expect(await service.get('models',original.id)).toEqual(original);
});
it('does not infer Chat capability for an unsupported model type',async()=>{
 const service=setup(),original=await service.get('models','model1');
 await expect(previewModelConnection({name:original.name,fields:{...original.fields,type:'Unknown',endpoint:'https://adapter.example.test/v1'}},undefined,service)).rejects.toThrow('模型类型');
});
it('keeps failed preview read-only and rejects stale revisions, raw secrets and API-only requests',async()=>{
 const service=setup(),original=await service.get('models','model1'),before=await service.list('models');
 const input={name:original.name,fields:{...original.fields,endpoint:'https://not-accessed.invalid/v1'}};
 const result=await previewModelConnection(input,undefined,service);expect(result.health).toBe('failed');expect(result.capabilities).toEqual([]);expect(await service.list('models')).toEqual(before);
 expect(result.evidence[0]).toEqual({stage:'连接握手',status:'failed',detail:'预览适配器不访问该端点；没有真实联网结果'});
 await expect(previewModelConnection({...input,fields:{...input.fields,api_key:'not-a-real-secret'}},undefined,service)).rejects.toThrow('真实密钥');
 await service.save({...original,description:'已由其他编辑者保存'});await expect(previewModelConnection(input,original,service)).rejects.toThrow('已变化');
 const api=new PlatformService(new MockRepository(),new HttpRepository(),'api');await expect(previewModelConnection(input,undefined,api)).rejects.toMatchObject({code:'unsupported'});
});
