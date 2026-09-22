import { describe, expect, it, vi } from 'vitest';
import { MockRepository } from './mock';
import { HttpRepository } from './http';
import { PlatformService } from './service';
const service=()=>new PlatformService(new MockRepository(),new HttpRepository());
describe('frontend preview invariants',()=>{
  it('rejects changing a published version through the lifecycle shortcut',async()=>{
    const s=service();const published=await s.get('agents','agent1');
    await expect(s.setStatus({...published,status:'Draft'},'disabled')).rejects.toThrow('已发布');
    expect((await s.get('agents','agent1')).status).toBe('Published');
  });
  it('never mutates a preview record after switching its module into API-only mode',async()=>{
    const mock=new MockRepository();const transport=vi.fn<typeof fetch>().mockRejectedValue(new Error('offline'));
    const s=new PlatformService(mock,new HttpRepository('/api',transport),'api');
    const user=await mock.get('users','u1');
    await expect(s.setStatus(user,'disabled')).rejects.toThrow();
    expect((await mock.get('users','u1')).status).toBe('enabled');
    await expect(s.remove(user)).rejects.toThrow();
    expect((await mock.get('users','u1')).id).toBe('u1');
    expect(transport).not.toHaveBeenCalled();
  });
  it('persists edits and rejects stale revision without losing the first edit',async()=>{const s=service();const user=await s.get('users','u1');await s.save({...user,name:'编辑后的用户'});await expect(s.save({...user,name:'旧窗口'})).rejects.toThrow('记录已被修改');expect((await s.get('users','u1')).name).toBe('编辑后的用户');});
  it('rejects organization cycles and preserves disabled memberships',async()=>{const s=service();const root=await s.get('units','unit1');await expect(s.save({...root,fields:{...root.fields,parent_id:'unit2'}})).rejects.toThrow('循环');const unit=await s.get('units','unit2');await s.setStatus(unit,'disabled');expect((await s.list('memberships')).length).toBe(2);await expect(s.create('memberships',{name:'加入',description:'',status:'active',fields:{platform_user_id:'u3',organization_unit_id:'unit2',is_primary:false}})).rejects.toThrow('停用');});
  it('rejects second primary membership and referenced deletion',async()=>{const s=service();await expect(s.create('memberships',{name:'加入',description:'',status:'active',fields:{platform_user_id:'u1',organization_unit_id:'unit3',is_primary:true}})).rejects.toThrow('主归属');await expect(s.remove(await s.get('units','unit1'))).rejects.toThrow('引用');});
  it('preserves immutable publications and blocks missing dependency publishing',async()=>{const s=service();await expect(s.save(await s.get('agents','agent1'))).rejects.toThrow('已发布');await expect(s.publish(await s.get('businesses','biz2'))).rejects.toThrow('Ready');const draft=await s.revise(await s.get('agents','agent1'));expect(draft.id).not.toBe('agent1');expect((await s.get('agents','agent1')).status).toBe('Published');});
  it('does not call guessed API endpoints or silently fall back after failures',async()=>{const transport=vi.fn<typeof fetch>();const http=new HttpRepository('/api',transport);const s=new PlatformService(new MockRepository(),http,'api');await expect(s.list('providers')).rejects.toThrow('API Contract');expect(transport).not.toHaveBeenCalled();transport.mockRejectedValue(new Error('offline'));await expect(s.apiResolve('issuer','subject')).rejects.toThrow('连接失败');});
  it('sends minimal S1 claims without profile fields',async()=>{const transport=vi.fn<typeof fetch>().mockResolvedValue(new Response(JSON.stringify({platform_user_id:'id',principal_kind:'human'}),{status:200}));await new HttpRepository('/api',transport).resolve('https://issuer.example.test','subject');expect(JSON.parse(String(transport.mock.calls[0][1]?.body))).toEqual({iss:'https://issuer.example.test',sub:'subject'});});
});
