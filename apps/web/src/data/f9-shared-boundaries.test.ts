import { describe,expect,it } from 'vitest';
import { PlatformService } from './service';
import { MockRepository } from './mock';
import { HttpRepository } from './http';
const service=()=>new PlatformService(new MockRepository(),new HttpRepository());
describe('F9 generated requirements and verified knowledge public boundary',()=>{
  it('rejects manually creating a Knowledge Requirement while allowing Knowledge Assets',async()=>{
    const s=service();const count=(await s.list('requirements')).length;
    await expect(s.create('requirements',{name:'手工需求',description:'',fields:{business:'biz2'}})).rejects.toThrow('业务分析');
    expect((await s.list('requirements')).length).toBe(count);
    expect((await s.create('knowledge',{name:'独立资料库',description:'',fields:{version:'0.1.0'}})).module).toBe('knowledge');
  });
  it('does not publish knowledge merely because documents are marked verified',async()=>{
    const s=service();const library=await s.create('knowledge',{name:'显式验证门禁',description:'',fields:{version:'0.1.0',index_id:'new-index'}});
    await s.create('documents',{name:'资料',description:'',status:'已验证',fields:{knowledge:library.id}});
    await expect(s.publish(library)).rejects.toThrow('索引验证');
    expect((await s.get('knowledge',library.id)).status).toBe('Draft');
  });
});
