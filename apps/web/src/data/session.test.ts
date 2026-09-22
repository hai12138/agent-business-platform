import { expect,it,vi } from 'vitest';
import { PreviewSessionService } from './session';
import { PlatformService } from './service';
import { MockRepository } from './mock';
import { HttpRepository } from './http';
it('uses explicit preview username and stable user ID, persists no credentials and preserves drafts on exit',async()=>{
  const stored=new Map<string,string>();const storage={getItem:(key:string)=>stored.get(key)??null,setItem:(key:string,value:string)=>{stored.set(key,value);}};
  const service=new PlatformService(new MockRepository(storage),new HttpRepository());const session=new PreviewSessionService(service,storage);
  expect((await session.current()).id).toBe('u1');await session.signIn('lisi');expect(session.actorId()).toBe('u2');expect((await session.current()).name).toBe('李四');
  await service.create('agents',{name:'保留草稿',description:'',status:'Draft',fields:{}});session.signOut();expect(session.actorId()).toBe('');
  await expect(session.current()).rejects.toThrow('会话');expect((await service.list('agents')).some(row=>row.name==='保留草稿')).toBe(true);expect(stored.get('abp.preview.session.f9')).toBe('');
});
it('rejects disabled or nonhuman subjects without exposing account existence or using an API fallback',async()=>{
  const transport=vi.fn<typeof fetch>();const data=new PlatformService(new MockRepository(),new HttpRepository('/api',transport));const session=new PreviewSessionService(data);
  await expect(session.signIn('不存在')).rejects.toThrow('账号或会话校验失败');
  const actor=await data.get('users','u1');await data.setStatus(actor,'disabled');await expect(session.current()).rejects.toThrow();await expect(session.signIn('zhangsan')).rejects.toThrow('账号或会话校验失败');
  const api=new PreviewSessionService(new PlatformService(new MockRepository(),new HttpRepository('/api',transport),'api'));
  await expect(api.signIn('lisi')).rejects.toThrow('API');expect(transport).not.toHaveBeenCalled();
});
