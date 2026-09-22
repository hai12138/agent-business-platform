import { expect,it } from 'vitest';
import { MockRepository } from './mock';
it('rejects a stale second workspace against the shared stored revision, preserving both committed facts and the attempted draft',async()=>{
  const stored=new Map<string,string>();const storage={getItem:(key:string)=>stored.get(key)??null,setItem:(key:string,value:string)=>{stored.set(key,value);}};
  const first=new MockRepository(storage),second=new MockRepository(storage);const a=await first.get('users','u1'),b=await second.get('users','u1');
  await first.update({...a,name:'第一窗口已保存'});
  await expect(second.update({...b,name:'第二窗口未保存'})).rejects.toThrow('修订');
  expect((await new MockRepository(storage).get('users','u1')).name).toBe('第一窗口已保存');expect(b.name).toBe('张三');
});
it('allows only one command to consume the same revision when a delete and update race',async()=>{
 const repository=new MockRepository();const current=await repository.get('users','u4');
 const outcomes=await Promise.allSettled([repository.remove(current),repository.update({...current,name:'并发更新'})]);
 expect(outcomes.filter(outcome=>outcome.status==='fulfilled')).toHaveLength(1);
 if(outcomes[1].status==='fulfilled')expect((await repository.get('users','u4')).name).toBe('并发更新');
 else await expect(repository.get('users','u4')).rejects.toThrow('不存在');
});
