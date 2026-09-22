import {describe,it,expect} from 'vitest';
import {PlatformService} from './service';
import {MockRepository} from './mock';
import {HttpRepository} from './http';
describe('Business-analysis requirement generation',()=>{
  it('generates linked stable requirements without creating global resources or changing bindings',async()=>{
    const s=new PlatformService(new MockRepository(),new HttpRepository());
    const draft=await s.get('businesses','biz1-draft');
    const items=[{name:'有效制度依据',sourceNode:'department',required:true}];
    const resources=(await s.list('knowledge')).length;
    const first=await s.detectRequirements(draft.id,draft.revision,items);
    const second=await s.detectRequirements(draft.id,draft.revision,items);
    expect(first[0].id).toBe(second[0].id);
    expect(first[0].fields).toMatchObject({business:draft.id,source_node:'department',origin:'business-analysis',required:true,knowledge:'',version:''});
    expect(first[0].links).toContain(draft.id);
    expect((await s.list('knowledge')).length).toBe(resources);
  });
  it('rejects stale analysis, published Business and API-only without writing preview data',async()=>{
    const mock=new MockRepository();const s=new PlatformService(mock,new HttpRepository());
    const draft=await s.get('businesses','biz1-draft');const count=(await s.list('requirements')).length;
    await expect(s.detectRequirements(draft.id,draft.revision-1,[{name:'依据',sourceNode:'department',required:true}])).rejects.toThrow('修订');
    await expect(s.detectRequirements('biz1',1,[{name:'依据',sourceNode:'department',required:true}])).rejects.toThrow('草稿');
    await expect(new PlatformService(mock,new HttpRepository(),'api').detectRequirements(draft.id,draft.revision,[{name:'依据',sourceNode:'department',required:true}])).rejects.toThrow('API');
    expect((await s.list('requirements')).length).toBe(count);
  });
});
