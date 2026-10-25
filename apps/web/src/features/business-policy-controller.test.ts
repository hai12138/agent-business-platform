import {describe,expect,it,vi} from 'vitest';
import {MemoryAccessToken,type AccessService,type AccessRequest} from '../data/access';
import {BusinessPolicyRepository} from '../data/business-policy-api';
import {HttpResponseError} from '../data/contracts';
import type {BusinessModelingRepository} from '../data/business-api';
import {BusinessPolicyController} from './business-policy-controller';
const business='11111111-1111-4111-8111-111111111111',policy='22222222-2222-4222-8222-222222222222',actor='33333333-3333-4333-8333-333333333333';
const definition={name:'我的申请',resource_type:'business_capability' as const,action:'query' as const,scope:'self_owned' as const,resource_ids:[],any_of_roles:[{resource_id:actor,version:'1'}]};
const head={id:policy,business_id:business,current_version:1,enabled:false,etag:1},selected={policy_id:policy,business_id:business,version:1,definition,created_by:actor,created_at:'2026-10-25T00:00:00Z'};
function setup(){
 const token=new MemoryAccessToken();token.accept('synthetic',300);let mode='success',last:Record<string,unknown>|undefined,posts=0,denied=false,service=false;
 const request=vi.fn(async(path:string,method='GET',body?:unknown)=>{if(method==='POST'){posts++;const b=body as {idempotency_key:string};last={idempotency_key:b.idempotency_key,business_id:business,policy_id:policy,operation:'create',definition_version:1,head_etag:1,enabled:false,actor_id:actor,applied_at:selected.created_at};if(mode==='conflict')throw new HttpResponseError(409,'conflict','conflict');if(mode==='unknown')throw new Error('lost reply');return last;}if(path.includes('/commands/')){if(mode==='missing')throw new HttpResponseError(404,'not_found','missing');if(mode==='revoked')throw new HttpResponseError(403,'permission','denied');return last;}if(path.endsWith('/'+policy)||path.endsWith('/versions/1')){if(mode==='read-denied')throw new HttpResponseError(403,'permission','denied');return {head,selected};}return {items:[],limit:20,offset:0,next_offset:null};});
 const access={decide:vi.fn(async({action,resource_type,resource_id}:AccessRequest)=>({subject_id:actor,subject_type:service?'service':'human',decision:denied?'deny':'allow',action,resource_type,resource_id}))} as unknown as AccessService;
 const model={proposals:vi.fn(async()=>[]),get:vi.fn(async()=>({revision:1}))} as unknown as BusinessModelingRepository;
 const controller=new BusinessPolicyController(new BusinessPolicyRepository({request},business),model,access,token);
 return {controller,token,request,access,model,setMode:(s:string)=>{mode=s;},deny:()=>{denied=true;},service:()=>{service=true;},posts:()=>posts};
}
describe('business policy request ownership',()=>{
 it('StrictMode effect replay restores the original unknown command without another POST',async()=>{
  const f=setup();f.setMode('unknown');await f.controller.mutate({operation:'create',definition});const pending=f.controller.snapshot().pending;
  f.controller.dispose();const restored=new BusinessPolicyController(f.controller.repository,f.model,f.access,f.token);
  restored.activate();restored.dispose();restored.activate();expect(restored.snapshot().pending).toEqual(pending);
  await restored.mutate({operation:'create',definition});expect(f.posts()).toBe(1);restored.dispose();
 });
 it('StrictMode effect replay preserves an unresolved modeling operation and known proposal',async()=>{
  const f=setup(),write=vi.fn(async()=>{throw new Error('unknown');});
  const proposal={id:policy,status:'Proposed'} as import('../data/contracts').RecordModel;
  await f.controller.modeling('confirm',write,proposal);f.controller.dispose();
  const restored=new BusinessPolicyController(f.controller.repository,f.model,f.access,f.token);
  restored.activate();restored.dispose();restored.activate();expect(restored.snapshot().pending).toBe('model');expect(restored.snapshot().modelProposal).toEqual(proposal);
  await restored.modeling('confirm',write,proposal);expect(write).toHaveBeenCalledTimes(1);restored.dispose();
 });
 it.each(['management','modeling'] as const)('current read revocation in %s preflight clears old server data and permissions',async(kind)=>{
  const f=setup();await f.controller.open();await f.controller.select(policy);expect(f.controller.snapshot().rights?.create).toBe(true);f.deny();
  const write=vi.fn(async()=>({revision:2} as import('../data/contracts').RecordModel));
  if(kind==='management')await f.controller.mutate({operation:'create',definition});else await f.controller.modeling('propose',write);
  expect(f.posts()).toBe(0);expect(write).not.toHaveBeenCalled();expect(f.controller.snapshot()).toMatchObject({rights:undefined,detail:undefined,items:[],history:[],roles:[],candidates:[]});
 });
 it('explicit denied receipt clears old details but preserves the original unknown key',async()=>{
  const f=setup();await f.controller.open();await f.controller.select(policy);f.setMode('unknown');await f.controller.mutate({operation:'create',definition});const pending=f.controller.snapshot().pending;
  f.setMode('revoked');await f.controller.readReceipt();expect(f.controller.snapshot().pending).toEqual(pending);expect(f.controller.snapshot().rights).toBeUndefined();expect(f.controller.snapshot().detail).toBeUndefined();expect(f.posts()).toBe(1);
 });
 it('same-owner panel remount keeps the pending key; a different business clears it',async()=>{const f=setup();f.setMode('unknown');await f.controller.mutate({operation:'create',definition});const pending=f.controller.snapshot().pending;const restored=new BusinessPolicyController(f.controller.repository,f.model,f.access,f.token);f.controller.dispose();expect(restored.snapshot().pending).toEqual(pending);await restored.mutate({operation:'create',definition});expect(f.posts()).toBe(1);const other=new BusinessPolicyController(new BusinessPolicyRepository({request:f.request},policy),f.model,f.access,f.token);expect(other.snapshot().pending).toBeUndefined();other.dispose();restored.dispose();});
 it('a committed write with denied refresh remains locked until receipt readback',async()=>{const f=setup();f.setMode('read-denied');await f.controller.mutate({operation:'create',definition});expect(f.controller.snapshot().pending).toMatchObject({operation:'create'});await f.controller.mutate({operation:'create',definition});expect(f.posts()).toBe(1);f.setMode('success');await f.controller.readReceipt();expect(f.controller.snapshot().pending).toBeUndefined();expect(f.posts()).toBe(1);});
 it('a current read denial removes previous server-owned names and details',async()=>{const f=setup();await f.controller.select(policy);expect(f.controller.snapshot().detail?.head.id).toBe(policy);f.deny();await f.controller.open();expect(f.controller.snapshot().detail).toBeUndefined();expect(f.controller.snapshot().items).toEqual([]);expect(f.controller.snapshot().rights).toBeUndefined();});
 it('double click has one effect and current authorization',async()=>{const f=setup();await f.controller.open();f.access.decide=vi.fn(f.access.decide);await Promise.all([f.controller.mutate({operation:'create',definition}),f.controller.mutate({operation:'create',definition})]);expect(f.posts()).toBe(1);expect(f.access.decide).toHaveBeenCalled();expect(f.controller.snapshot().pending).toBeUndefined();});
 it('keeps unknown key and lock through missing/revoked receipt; never reposts',async()=>{const f=setup();f.setMode('unknown');await f.controller.mutate({operation:'create',definition});const pending=f.controller.snapshot().pending;expect(pending).toMatchObject({operation:'create',definition});await f.controller.mutate({operation:'create',definition});expect(f.posts()).toBe(1);for(const mode of ['missing','revoked']){f.setMode(mode);await f.controller.readReceipt();expect(f.controller.snapshot().pending).toEqual(pending);}f.setMode('success');await f.controller.readReceipt();expect(f.posts()).toBe(1);expect(f.controller.snapshot().pending).toBeUndefined();});
 it('409 preserves draft and prevents implicit retry',async()=>{const f=setup();f.setMode('conflict');await f.controller.mutate({operation:'create',definition});expect(f.controller.snapshot().conflict).toBe(true);await f.controller.mutate({operation:'create',definition});expect(f.posts()).toBe(1);expect(definition.name).toBe('我的申请');});
 it('denied and Service identity cannot write',async()=>{for(const mode of ['deny','service'] as const){const f=setup();f[mode]();await f.controller.mutate({operation:'create',definition});expect(f.posts()).toBe(0);}});
 it('same Human rotation preserves unknown; changed identity makes controller inert',async()=>{const f=setup();f.setMode('unknown');await f.controller.mutate({operation:'create',definition});const pending=f.controller.snapshot().pending;f.token.rotate('new-synthetic',300,f.token.credentialSnapshot());expect(f.controller.snapshot().pending).toEqual(pending);await f.controller.readReceipt();expect(f.controller.snapshot().pending).toBeUndefined();f.token.accept('other-human',300);await f.controller.mutate({operation:'create',definition});expect(f.posts()).toBe(1);});
 it('late read after disposal is ignored',async()=>{const f=setup();let release!:()=>void;const done=new Promise<void>(resolve=>{release=resolve;});const read=f.controller.read(async()=>{await done;return {items:[{head,name:'late'}]};});f.controller.dispose();release();await read;expect(f.controller.snapshot().items).toEqual([]);});
 it('modeling unknown only reads, without fabricated management receipt',async()=>{const f=setup(),write=vi.fn(async()=>{throw new Error('unknown');});await f.controller.modeling('propose',write);expect(f.controller.snapshot().pending).toBe('model');await f.controller.modeling('propose',write);await f.controller.readModel();expect(write).toHaveBeenCalledTimes(1);expect(f.controller.snapshot().pending).toBe('model');expect(f.model.get).toHaveBeenCalledWith(business);});
});
