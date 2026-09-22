import {describe,it,expect} from 'vitest';
import {MockRepository} from './mock';
describe('Mock publication storage boundary',()=>{
  it('commits a consistent multi-record revision and rejects stale batches without partial writes',async()=>{
    const r=new MockRepository();const a=await r.get('businesses','biz1-draft'),b=await r.get('agents','agent2');
    const result=await r.updateMany([{...a,name:'第一项'},{...b,name:'第二项'}]);
    expect(result.map(x=>x.revision)).toEqual([a.revision+1,b.revision+1]);
    await expect(r.updateMany([{...result[0],name:'不能部分保存'},{...b,name:'旧修订'}])).rejects.toThrow('修订');
    expect((await r.get('businesses',a.id)).name).toBe('第一项');
  });
  it('retains old preview storage and does not leave changed memory after a failed persistence',async()=>{
    const values=new Map([['abp.preview.v1','legacy-preserved']]);let fail=false;
    const r=new MockRepository({getItem:key=>values.get(key)??null,setItem:(key,value)=>{if(fail)throw new Error('storage unavailable');values.set(key,value);}});
    const a=await r.get('businesses','biz1-draft');
    await r.updateMany([{...a,name:'已保存'}]);expect(values.get('abp.preview.v1')).toBe('legacy-preserved');
    fail=true;const saved=await r.get('businesses',a.id);await expect(r.updateMany([{...saved,name:'失败修改'}])).rejects.toThrow('storage unavailable');
    expect((await r.get('businesses',a.id)).name).toBe('已保存');
  });
});
