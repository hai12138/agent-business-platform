import {beforeEach,describe,expect,it,vi} from 'vitest';
import {MemoryAccessToken} from '../data/access';
import {DataError,HttpResponseError} from '../data/contracts';
import type {HumanUser,IdentityProvider,HumanIdentityBinding} from '../data/security-directory';
import {ManualIdentityBindingController} from './manual-identity-binding';
const actor='a9000000-0000-4000-8000-000000000001',userId='a9000000-0000-4000-8000-000000000002',providerId='a9000000-0000-4000-8000-000000000003',bindingId='a9000000-0000-4000-8000-000000000004',time='2026-11-01T00:00:00Z';
const user:HumanUser={id:userId,status:'enabled',principal_kind:'human',created_at:time,updated_at:time};
const source:IdentityProvider={id:providerId,name:'Synthetic provider',issuer:'https://identity.invalid/realm',status:'enabled',created_at:time,updated_at:time};
const binding:HumanIdentityBinding={id:bindingId,platform_user_id:userId,identity_provider_id:providerId,subject:'verified-sub',status:'enabled',created_at:time,unbound_at:null};
function deferred<T>(){let resolve!:(value:T)=>void,reject!:(reason:unknown)=>void;const promise=new Promise<T>((done,fail)=>{resolve=done;reject=fail;});return {promise,resolve,reject};}
function setup(){
 const token=new MemoryAccessToken();token.accept('synthetic-bearer',600);
 const values=new Map<string,string>(),storage={getItem:vi.fn((key:string)=>values.get(key)??null),setItem:vi.fn((key:string,value:string)=>{values.set(key,value);}),removeItem:vi.fn((key:string)=>{values.delete(key);})};
 const directory={user:vi.fn().mockResolvedValue(user),providers:vi.fn().mockResolvedValue({items:[source],next_offset:null}),bindings:vi.fn().mockResolvedValue({items:[binding],next_offset:null}),bindIdentity:vi.fn().mockResolvedValue(binding)};
 const auth={session:vi.fn().mockResolvedValue({subject_id:actor,subject_type:'human',policy_version:1}),require:vi.fn().mockResolvedValue({})};
 const create=()=>new ManualIdentityBindingController(user,directory,token,auth,storage);return {token,values,storage,directory,auth,create};
}
let f:ReturnType<typeof setup>;
beforeEach(()=>{f=setup();});
async function ready(){const controller=f.create();await controller.load();controller.select(source);controller.subject('verified-sub');controller.confirm(true);return controller;}
async function unknown(){const controller=await ready();f.directory.bindIdentity.mockRejectedValueOnce(new DataError('network','not evidence'));await controller.submit();expect(controller.snapshot().phase).toBe('unknown');return controller;}
describe('operator-verified binding controller',()=>{
 it('requires separate confirmation and exact enabled current selections, with one POST on double click',async()=>{
  const c=await ready(),pending=deferred<HumanIdentityBinding>();f.directory.bindIdentity.mockReturnValueOnce(pending.promise);
  c.confirm(false);await c.submit();expect(f.directory.bindIdentity).not.toHaveBeenCalled();c.confirm(true);
  const first=c.submit(),second=c.submit();await second;for(let i=0;i<8;i++)await Promise.resolve();
  expect(f.directory.bindIdentity).toHaveBeenCalledExactlyOnceWith(user,source,'verified-sub');expect(f.values.size).toBe(1);
  expect([...f.values.values()].join()).not.toContain('synthetic-bearer');pending.resolve(binding);await first;
  expect(c.snapshot()).toMatchObject({phase:'succeeded',binding});expect(f.values.size).toBe(0);
 });
 it('rechecks authority and both current directories before a write',async()=>{
  const c=await ready();f.auth.require.mockRejectedValue(new HttpResponseError(403,'permission','deny'));await c.submit();expect(f.directory.bindIdentity).not.toHaveBeenCalled();expect(c.snapshot().phase).toBe('editing');
  f.auth.require.mockResolvedValue({});f.directory.user.mockResolvedValue({...user,status:'disabled'});c.confirm(true);await c.submit();expect(f.directory.bindIdentity).not.toHaveBeenCalled();
  f.directory.user.mockResolvedValue({...user,principal_kind:'service'});c.confirm(true);await c.submit();expect(f.directory.bindIdentity).not.toHaveBeenCalled();
  f.directory.user.mockResolvedValue(user);f.directory.providers.mockResolvedValue({items:[{...source,status:'disabled'}],next_offset:null});c.confirm(true);await c.submit();expect(f.directory.bindIdentity).not.toHaveBeenCalled();
  f.directory.providers.mockResolvedValue({items:[{...source,issuer:'https://other.invalid'}],next_offset:null});c.confirm(true);await c.submit();expect(f.directory.bindIdentity).not.toHaveBeenCalled();
 });
 it('retains the original tuple before POST and recovers after a new controller or same-Human login using only reads',async()=>{
  await unknown();f.token.accept('same-human-new-login',600);const reopened=f.create();await reopened.load();expect(reopened.snapshot()).toMatchObject({phase:'unknown',subject:'verified-sub',provider:{id:providerId,issuer:source.issuer}});
  reopened.subject('different');reopened.select({...source,id:actor});reopened.confirm(true);await reopened.submit();expect(f.directory.bindIdentity).toHaveBeenCalledTimes(1);
  await reopened.verify();expect(f.directory.bindings).toHaveBeenCalledExactlyOnceWith(userId,{limit:100,offset:0});expect(reopened.snapshot().phase).toBe('verified');expect(reopened.snapshot().message).toContain('不证明原提交');expect(f.values.size).toBe(0);
 });
 it.each(['empty','filtered','403','404','network','unbound','duplicate','horizon'])('never unlocks unknown on %s',async mode=>{
  const c=await unknown();
  if(mode==='empty')f.directory.bindings.mockResolvedValue({items:[],next_offset:null});
  else if(mode==='filtered')f.directory.bindings.mockResolvedValue({items:[{...binding,subject:'other'}],next_offset:null});
  else if(mode==='unbound')f.directory.bindings.mockResolvedValue({items:[{...binding,status:'unbound',unbound_at:time}],next_offset:null});
  else if(mode==='duplicate')f.directory.bindings.mockResolvedValue({items:[binding,{...binding,id:actor}],next_offset:null});
  else if(mode==='horizon')f.directory.bindings.mockResolvedValue({items:[binding],next_offset:10100});
  else f.directory.bindings.mockRejectedValue(mode==='network'?new DataError('network','failed'):new HttpResponseError(Number(mode),'permission','denied'));
  await c.verify();expect(c.snapshot().phase).toBe('unknown');expect(f.values.size).toBe(1);c.confirm(true);await c.submit();expect(f.directory.bindIdentity).toHaveBeenCalledTimes(1);
 });
 it('requires the complete bounded authorized result and one exact match',async()=>{
  const c=await unknown();f.directory.bindings.mockResolvedValueOnce({items:[{...binding,id:actor,subject:'old'}],next_offset:100}).mockResolvedValueOnce({items:[binding],next_offset:null});
  await c.verify();expect(f.directory.bindings.mock.calls).toEqual([[userId,{limit:100,offset:0}],[userId,{limit:100,offset:100}]]);expect(c.snapshot().phase).toBe('verified');
 });
 it('keeps ordinary unsent inputs and an in-flight receipt through verified same-Human renewal',async()=>{
  const c=await ready(),credential=f.token.credentialSnapshot();f.token.rotate('renewed',600,credential);expect(c.snapshot()).toMatchObject({subject:'verified-sub',confirmed:true,provider:source});await c.submit();expect(c.snapshot().phase).toBe('succeeded');
 });
 it('ignores late replaced-actor replies while retaining the original actor pending record',async()=>{
  const c=await ready(),pending=deferred<HumanIdentityBinding>();f.directory.bindIdentity.mockReturnValueOnce(pending.promise);const run=c.submit();for(let i=0;i<8;i++)await Promise.resolve();
  f.token.accept('different-human',600);f.auth.session.mockResolvedValue({subject_id:providerId,subject_type:'human',policy_version:1});const replacement=f.create();await replacement.load();expect(replacement.snapshot()).toMatchObject({phase:'editing',subject:''});
  pending.resolve(binding);await run;expect(c.snapshot().phase).not.toBe('succeeded');expect(f.values.size).toBe(1);expect(replacement.snapshot().binding).toBeUndefined();
 });
 it('keeps target changes separate and does not reuse the previous confirmation',async()=>{
  await unknown();const other=new ManualIdentityBindingController({...user,id:actor},f.directory,f.token,f.auth,f.storage);await other.load();expect(other.snapshot()).toMatchObject({phase:'editing',subject:'',confirmed:false});
  const back=f.create();await back.load();expect(back.snapshot().phase).toBe('unknown');
 });
 it.each([400,401,403,404,409,422])('keeps explicit rejection %i isolated with no automatic retry',async status=>{
  const c=await ready();f.directory.bindIdentity.mockRejectedValue(new HttpResponseError(status,status===409?'conflict':'permission','not exposed'));await c.submit();
  expect(c.snapshot()).toMatchObject({phase:'editing',confirmed:false});expect(f.values.size).toBe(0);await c.submit();expect(f.directory.bindIdentity).toHaveBeenCalledTimes(1);if(status===409)expect(c.snapshot().message).toContain('不会覆盖');
 });
 it.each([500,503])('treats HTTP %i as unknown despite its validation error code',async status=>{
  const c=await ready();f.directory.bindIdentity.mockRejectedValue(new HttpResponseError(status,'validation','not exposed'));await c.submit();expect(c.snapshot().phase).toBe('unknown');expect(f.values.size).toBe(1);
 });
 it('does not send when durable pending storage fails or is corrupt',async()=>{
  const c=await ready();f.storage.setItem.mockImplementation(()=>{throw new Error('blocked');});await c.submit();expect(f.directory.bindIdentity).not.toHaveBeenCalled();
  f.values.set('abp.identity-binding.pending.v1:'+actor+':'+userId,'bad');const reopened=f.create();await reopened.load();expect(reopened.snapshot().phase).toBe('unavailable');await reopened.submit();expect(f.directory.bindIdentity).not.toHaveBeenCalled();
 });
 it('does not accept a Service actor',async()=>{
  f.auth.session.mockResolvedValue({subject_id:actor,subject_type:'service',policy_version:1});const c=f.create();await c.load();expect(c.snapshot().phase).toBe('unavailable');expect(f.directory.bindIdentity).not.toHaveBeenCalled();
 });
});

it.each(['extra','foreign-actor','foreign-user','bad-id'])('rejects closed pending corruption %s before any write',async mode=>{
 const pending={actor,user:userId,provider:providerId,issuer:source.issuer,subject:'verified-sub'};
 const corrupt=mode==='extra'?{...pending,password:'do-not-accept'}:mode==='foreign-actor'?{...pending,actor:providerId}:mode==='foreign-user'?{...pending,user:actor}:{...pending,provider:'not-an-id'};
 f.values.set('abp.identity-binding.pending.v1:'+actor+':'+userId,JSON.stringify(corrupt));
 const c=f.create();await c.load();expect(c.snapshot().phase).toBe('unavailable');expect(c.snapshot().subject).toBe('');await c.submit();expect(f.directory.bindIdentity).not.toHaveBeenCalled();
});
it('requires an exact durable readback before POST and does not hide a write that became pending',async()=>{
 const c=await ready(),get=f.storage.getItem.getMockImplementation()!;let saved=false;
 f.storage.setItem.mockImplementation((key,value)=>{f.values.set(key,value);saved=true;});f.storage.getItem.mockImplementation(key=>saved?'invalid-readback':get(key));
 await c.submit();expect(f.directory.bindIdentity).not.toHaveBeenCalled();expect(c.snapshot().phase).toBe('unavailable');expect(f.values.size).toBe(1);
});
it('actor replacement during current checks cannot send or publish a previous selection',async()=>{
 const c=await ready(),wait=deferred<unknown>();f.auth.require.mockReturnValue(wait.promise);const run=c.submit();f.token.accept('new-actor',600);wait.resolve({});await run;expect(f.directory.bindIdentity).not.toHaveBeenCalled();expect(f.values.size).toBe(0);
});
it('same-Human renewal during a sent request accepts its exact receipt without another POST',async()=>{
 const c=await ready(),wait=deferred<HumanIdentityBinding>();f.directory.bindIdentity.mockReturnValue(wait.promise);const run=c.submit();for(let i=0;i<8;i++)await Promise.resolve();
 f.token.rotate('renewed',600,f.token.credentialSnapshot());wait.resolve(binding);await run;expect(c.snapshot().phase).toBe('succeeded');expect(f.directory.bindIdentity).toHaveBeenCalledOnce();
});

it('rechecks an enabled current Human even when the cached selection was formerly disabled',async()=>{
 const c=new ManualIdentityBindingController({...user,status:'disabled'},f.directory,f.token,f.auth,f.storage);await c.load();
 c.select(source);c.subject('verified-sub');c.confirm(true);await c.submit();
 expect(f.directory.user).toHaveBeenCalledExactlyOnceWith(userId);expect(f.directory.bindIdentity).toHaveBeenCalledExactlyOnceWith(user,source,'verified-sub');expect(c.snapshot().phase).toBe('succeeded');
});
