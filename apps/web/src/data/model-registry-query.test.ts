import { expect,it } from 'vitest';
import { PlatformService } from './service';
import { MockRepository } from './mock';
import { HttpRepository } from './http';
import { modelUsage } from './system-admin';
it('lists the exact model references in an Agent Model Policy, including Vision, without matching arbitrary text',async()=>{
 const service=new PlatformService(new MockRepository(),new HttpRepository());
 const referenced=await service.create('agents',{name:'Vision policy owner',description:'Public read-model query',fields:{model_policy:JSON.stringify({vision:'model-vision'})}});
 const mentionOnly=await service.create('agents',{name:'model-vision',description:'Not a model reference',fields:{notes:'model-vision',model_policy:JSON.stringify({instructions:'model-vision'})}});
 const model=await service.get('models','model-vision'),usage=await modelUsage(model,service);
 expect(usage.map(row=>row.id)).toContain(referenced.id);expect(usage.map(row=>row.id)).not.toContain(mentionOnly.id);
});
