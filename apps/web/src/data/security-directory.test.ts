import {afterEach,beforeEach,describe,expect,it,vi} from 'vitest';
import {MemoryAccessToken} from './access';
import {HttpRepository} from './http';
import {directoryCanContinue,directoryQuery,SecurityDirectoryClient,type OrganizationUnit} from './security-directory';

const id='a9000000-0000-4000-8000-000000000001',other='a9000000-0000-4000-8000-000000000002',third='a9000000-0000-4000-8000-000000000003';
const time='2026-10-10T10:00:00Z';
const org=()=>({id,name:'Synthetic Org',code:'SYNTH',status:'enabled' as const,created_at:time,updated_at:time});
const unit=():OrganizationUnit=>({...org(),id:other,organization_id:id,parent_id:null,sort_order:0});
const human=()=>({id,status:'enabled',principal_kind:'human',created_at:time,updated_at:time});
const provider=()=>({id,name:'Synthetic provider',issuer:'https://identity.invalid/realm',status:'enabled',created_at:time,updated_at:time});
const binding=()=>({id:other,platform_user_id:id,identity_provider_id:third,subject:'synthetic-subject',status:'enabled',created_at:time,unbound_at:null});
const membership=()=>({id:other,platform_user_id:id,organization_unit_id:third,membership_type:'employee',status:'active',is_primary:true,effective_from:time,effective_to:null,created_at:time,updated_at:time});
function deferred<T>(){let resolve!:(value:T)=>void;const promise=new Promise<T>(done=>{resolve=done;});return {promise,resolve};}
let token:MemoryAccessToken;
beforeEach(()=>{token=new MemoryAccessToken();token.accept('synthetic-only',600);});
afterEach(()=>vi.restoreAllMocks());
function client(value:unknown){const request=vi.fn().mockResolvedValue(value);return {request,client:new SecurityDirectoryClient({request},token)};}
describe('closed directory contracts',()=>{
 it('uses all four bounded routes and existing DTOs without a global binding index',async()=>{
  const {client:service,request}=client({items:[provider()],next_offset:null});
  expect((await service.providers()).items[0]).toEqual(provider());expect(request).toHaveBeenLastCalledWith('/identity-providers?limit=50&offset=0','GET',undefined);
  request.mockResolvedValue({items:[binding()],next_offset:51});expect((await service.bindings(id,{limit:1,offset:50})).items[0]).toEqual(binding());expect(request).toHaveBeenLastCalledWith('/platform-users/'+id+'/identity-bindings?limit=1&offset=50','GET',undefined);
  request.mockResolvedValue({items:[org()],next_offset:null});expect((await service.organizations()).items[0]).toEqual(org());
  request.mockResolvedValue({items:[unit()],next_offset:null});expect((await service.roots(id)).items[0]).toEqual(unit());expect(request).toHaveBeenLastCalledWith('/organizations/'+id+'/units?limit=50&offset=0','GET',undefined);
  expect(request.mock.calls.every(call=>call[1]==='GET')).toBe(true);
 });
 it('paginates authorized rows only and preserves the explicit authorized-result horizon',async()=>{
  const {client:service,request}=client({items:[provider()],next_offset:1});expect(directoryCanContinue(await service.providers({limit:1,offset:0}))).toBe(true);
  request.mockResolvedValue({items:[provider()],next_offset:10001});const page=await service.providers({limit:1,offset:10000});expect(page.next_offset).toBe(10001);expect(directoryCanContinue(page)).toBe(false);
  expect(()=>directoryQuery({limit:50,offset:page.next_offset!})).toThrow('目录窗口');
  request.mockResolvedValue({items:[],next_offset:null});expect(directoryCanContinue(await service.providers())).toBe(false);
  request.mockResolvedValue({items:[provider()],next_offset:null});expect(directoryCanContinue(await service.providers({limit:1,offset:0}))).toBe(false);
 });
 it.each([{limit:0,offset:0},{limit:101,offset:0},{limit:1.5,offset:0},{limit:1,offset:-1},{limit:1,offset:10001},{limit:1,offset:NaN}])('rejects invalid request bounds %j before transport',async window=>{const {client:service,request}=client({});await expect(service.providers(window)).rejects.toThrow();expect(request).not.toHaveBeenCalled();});
 it.each([{items:[],next_offset:0},{items:[],next_offset:1},{items:[],next_offset:50},{items:[provider()],next_offset:50},{items:[],next_offset:51},{items:[],next_offset:-1},{items:[],next_offset:'50'},{items:[],next_offset:null,total:100},{items:[]},{items:[provider(),provider()],next_offset:null}])('rejects malformed, source-sparse or unclosed page %j',async value=>{await expect(client(value).client.providers()).rejects.toThrow();});
 it('rejects extra private fields and unknown statuses without surfacing values',async()=>{const {client:service,request}=client({items:[{...provider(),private_value:'must-not-leak'}],next_offset:null});await expect(service.providers()).rejects.not.toThrow('must-not-leak');request.mockResolvedValue({items:[{...provider(),status:'active'}],next_offset:null});await expect(service.providers()).rejects.toThrow();});
 it('rejects mismatched Human parents and cross-organization/root rows',async()=>{const {client:service,request}=client({items:[{...binding(),platform_user_id:other}],next_offset:null});await expect(service.bindings(id)).rejects.toThrow();request.mockResolvedValue({items:[{...unit(),organization_id:third}],next_offset:null});await expect(service.roots(id)).rejects.toThrow();request.mockResolvedValue({items:[{...unit(),parent_id:third}],next_offset:null});await expect(service.roots(id)).rejects.toThrow();});
 it('preserves unbound and disabled typed states and does not invent issuer/profile fields',async()=>{const {client:service,request}=client({items:[{...binding(),status:'unbound',unbound_at:time}],next_offset:null});const value=(await service.bindings(id)).items[0];expect(value.status).toBe('unbound');expect(value).not.toHaveProperty('issuer');request.mockResolvedValue([{...human(),status:'disabled'}]);expect(await service.users()).toEqual([{...human(),status:'disabled'}]);});
 it('uses existing Human detail/membership and hierarchy reads with typed parent checks',async()=>{const {client:service,request}=client(human());expect(await service.user(id)).toEqual(human());request.mockResolvedValue([membership()]);expect(await service.memberships(id)).toEqual([membership()]);request.mockResolvedValue([{...membership(),platform_user_id:other}]);await expect(service.memberships(id)).rejects.toThrow();request.mockResolvedValue([{...unit(),id:third,parent_id:other}]);expect(await service.descendants(id,other)).toEqual([{...unit(),id:third,parent_id:other}]);request.mockResolvedValue([unit()]);await expect(service.descendants(id,other)).rejects.toThrow();});
 it('rejects Service identities, fake IDs and mismatched detail identity',async()=>{const {client:service,request}=client([{...human(),principal_kind:'service'}]);await expect(service.users()).rejects.toThrow();request.mockResolvedValue({...human(),id:other});await expect(service.user(id)).rejects.toThrow();request.mockClear();await expect(service.bindings('u1')).rejects.toThrow();expect(request).not.toHaveBeenCalled();});
});
describe('current-session public transport',()=>{
 it('never falls back to fixtures on 403 and hides raw response bodies',async()=>{const fetcher=vi.fn().mockResolvedValue(new Response(JSON.stringify({detail:'private denial'}),{status:403}));const service=new SecurityDirectoryClient(new HttpRepository('/synthetic',fetcher,token),token);await expect(service.organizations()).rejects.toMatchObject({code:'permission',status:403});expect(fetcher).toHaveBeenCalledExactlyOnceWith('/synthetic/v1/organizations?limit=50&offset=0',expect.objectContaining({method:'GET',credentials:'omit',redirect:'error',headers:expect.objectContaining({Authorization:'Bearer synthetic-only'})}));});
 it('blocks anonymous reads locally',async()=>{const {client:service,request}=client({});token.clear();await expect(service.providers()).rejects.toMatchObject({code:'permission'});expect(request).not.toHaveBeenCalled();});
 it('ignores a late success from a replaced session',async()=>{const pending=deferred<unknown>(),request=vi.fn().mockReturnValue(pending.promise),service=new SecurityDirectoryClient({request},token);const result=service.organizations();token.accept('replacement',600);pending.resolve({items:[org()],next_offset:null});await expect(result).rejects.toMatchObject({code:'permission'});});
 it('an old 401 cannot clear a replacement session',async()=>{const pending=deferred<Response>(),fetcher=vi.fn().mockReturnValue(pending.promise),service=new SecurityDirectoryClient(new HttpRepository('/synthetic',fetcher,token),token);const result=service.providers();token.accept('replacement',600);pending.resolve(new Response(null,{status:401}));await expect(result).rejects.toMatchObject({status:401});expect(token.read()).toBe('replacement');});
});
describe('existing organization commands only',()=>{
 it('requires returned creation fields to match the actual trimmed request',async()=>{const {client:service,request}=client({...org(),name:'wrong'});await expect(service.createOrganization('Synthetic Org','SYNTH')).rejects.toThrow();request.mockResolvedValue({...org(),code:'wrong'});await expect(service.createOrganization('Synthetic Org','SYNTH')).rejects.toThrow();for(const extra of [{name:'wrong'},{code:'wrong'},{sort_order:1},{status:'disabled'}]){request.mockResolvedValue({...unit(),...extra});await expect(service.createUnit(id,'Synthetic Org','SYNTH',null,0)).rejects.toThrow();}});
 it('serializes bounded create/status/unit/move payloads and verifies returned targets',async()=>{const {client:service,request}=client(org());expect(await service.createOrganization(' Synthetic Org ',' SYNTH ')).toEqual(org());expect(request).toHaveBeenLastCalledWith('/organizations','POST',{name:'Synthetic Org',code:'SYNTH'});request.mockResolvedValue({...org(),status:'archived'});await service.setOrganizationStatus(id,'archived');expect(request).toHaveBeenLastCalledWith('/organizations/'+id,'PATCH',{status:'archived'});request.mockResolvedValue(unit());await service.createUnit(id,'Synthetic Org','SYNTH',null,0);expect(request).toHaveBeenLastCalledWith('/organizations/'+id+'/units','POST',{name:'Synthetic Org',code:'SYNTH',parent_id:null,sort_order:0});request.mockResolvedValue({...unit(),status:'disabled'});await service.setUnitStatus(unit(),'disabled');expect(request).toHaveBeenLastCalledWith('/organization-units/'+other+'/lifecycle','PATCH',{status:'disabled'});request.mockResolvedValue({...unit(),parent_id:third});await service.moveUnit(unit(),third);expect(request).toHaveBeenLastCalledWith('/organization-units/'+other+'/parent','PATCH',{parent_id:third});});
 it('rejects bad inputs and self-parent before mutation',async()=>{const {client:service,request}=client({});await expect(service.createOrganization('','x')).rejects.toThrow();await expect(service.createUnit(id,'Unit','UNIT',null,1.5)).rejects.toThrow();await expect(service.moveUnit(unit(),other)).rejects.toThrow();expect(request).not.toHaveBeenCalled();});
 it('does not claim success for a different returned object/status/parent',async()=>{const {client:service,request}=client({...org(),id:other,status:'disabled'});await expect(service.setOrganizationStatus(id,'disabled')).rejects.toThrow();request.mockResolvedValue(org());await expect(service.setOrganizationStatus(id,'disabled')).rejects.toThrow();request.mockResolvedValue(unit());await expect(service.moveUnit(unit(),third)).rejects.toThrow();request.mockResolvedValue({...unit(),organization_id:third});await expect(service.setUnitStatus(unit(),'enabled')).rejects.toThrow();});
 it('does not accept a late mutation receipt under another session',async()=>{const pending=deferred<unknown>(),request=vi.fn().mockReturnValue(pending.promise),service=new SecurityDirectoryClient({request},token);const result=service.setUnitStatus(unit(),'disabled');token.clear();pending.resolve({...unit(),status:'disabled'});await expect(result).rejects.toMatchObject({code:'permission'});expect(request).toHaveBeenCalledTimes(1);});
});
describe('existing Human creation and lifecycle',()=>{
 it('invalidates current access/read hints only after a verified mutation',async()=>{const recheck=vi.spyOn(token,'recheck'),{client:service,request}=client(human());await service.createUser();expect(recheck).toHaveBeenCalledTimes(1);request.mockResolvedValue({...human(),status:'disabled'});await service.setUserStatus(id,'disabled');expect(recheck).toHaveBeenCalledTimes(2);request.mockResolvedValue({...human(),id:other});await expect(service.setUserStatus(id,'enabled')).rejects.toThrow();expect(recheck).toHaveBeenCalledTimes(2);});
 it('creates an empty-body Human and sends only the existing typed lifecycle field',async()=>{const {client:service,request}=client(human());await expect(service.createUser()).resolves.toEqual(human());expect(request).toHaveBeenLastCalledWith('/platform-users','POST',undefined);request.mockResolvedValue({...human(),status:'disabled'});await service.setUserStatus(id,'disabled');expect(request).toHaveBeenLastCalledWith('/platform-users/'+id,'PATCH',{status:'disabled'});});
 it('rejects mismatched identity or status and unexpected profile fields in the receipt',async()=>{const {client:service,request}=client({...human(),id:other,status:'disabled'});await expect(service.setUserStatus(id,'disabled')).rejects.toThrow();request.mockResolvedValue(human());await expect(service.setUserStatus(id,'disabled')).rejects.toThrow();request.mockResolvedValue({...human(),name:'unsupported'});await expect(service.createUser()).rejects.toThrow();request.mockResolvedValue({...human(),principal_kind:'service'});await expect(service.createUser()).rejects.toThrow();});
 it('last-admin/permission failure propagates once and never retries or changes fields',async()=>{const {client:service,request}=client({});request.mockRejectedValue(new Error('last_admin'));await expect(service.setUserStatus(id,'disabled')).rejects.toThrow('last_admin');expect(request).toHaveBeenCalledTimes(1);});
});

describe('manual identity binding uses the existing closed command',()=>{
 const target=()=>({...human(),status:'enabled' as const,principal_kind:'human' as const});
 const source=()=>({...provider(),id:third,status:'enabled' as const});
 it('sends exact issuer and unmodified subject, then checks the selected tuple',async()=>{
  const subject=' exact subject ',{client:service,request}=client({...binding(),subject});
  expect(await service.bindIdentity(target(),source(),subject)).toEqual({...binding(),subject});
  expect(request).toHaveBeenCalledExactlyOnceWith('/platform-users/'+id+'/identity-bindings','POST',{issuer:source().issuer,subject});
 });
 it.each([{platform_user_id:other},{identity_provider_id:id},{subject:'other'},{status:'unbound'},{unbound_at:time},{private:'never display'}])('rejects unmatched or unclosed write response %j',async delta=>{
  await expect(client({...binding(),...delta}).client.bindIdentity(target(),source(),'synthetic-subject')).rejects.toThrow();
 });
 it('refuses disabled/Service/invalid selections before transport',async()=>{
  const {client:service,request}=client(binding());
  await expect(service.bindIdentity({...target(),status:'disabled'},source(),'s')).rejects.toThrow();
  await expect(service.bindIdentity({...target(),principal_kind:'service'} as unknown as ReturnType<typeof target>,source(),'s')).rejects.toThrow();
  await expect(service.bindIdentity(target(),{...source(),status:'disabled'},'s')).rejects.toThrow();
  await expect(service.bindIdentity(target(),source(),'  ')).rejects.toThrow();expect(request).not.toHaveBeenCalled();
 });
 it('preserves definite permission/conflict errors and rejects a late replaced-actor result',async()=>{
  const {client:service,request}=client(binding()),pending=deferred<unknown>();request.mockReturnValue(pending.promise);
  const result=service.bindIdentity(target(),source(),'synthetic-subject');token.accept('replacement',600);pending.resolve(binding());await expect(result).rejects.toThrow('会话已变化');
 });
});
describe('platform account commands',()=>{
 const account=()=>({platform_user_id:id,username:'synthetic-login',enabled:true,binding_id:other,managed:true,available:true});
 const person={name:' Synthetic Person ',username:' synthetic-login ',phone:'+8613800138000',email:'person@example.invalid',password:'synthetic-pass-1'};
 it('creates a person with the exact bounded payload and validates the receipt',async()=>{
  const {client:service,request}=client({platform_user_id:id,username:'synthetic-login',binding_id:other});
  expect(await service.createPerson(person)).toEqual({platform_user_id:id,username:'synthetic-login',binding_id:other});
  expect(request).toHaveBeenLastCalledWith('/people','POST',{name:'Synthetic Person',username:'synthetic-login',phone:'+8613800138000',email:'person@example.invalid',password:'synthetic-pass-1'});
 });
 it.each([{username:'admin'},{username:'Bad_Name'},{username:'a'.repeat(256)},{password:'short'},{password:'x'.repeat(129)},{password:'has\ncontrol'},{phone:'123'},{phone:'+1234567890123456'},{name:'   '}])('rejects invalid person fields before transport %j',async override=>{
  const {client:service,request}=client({});await expect(service.createPerson({...person,...override})).rejects.toThrow();expect(request).not.toHaveBeenCalled();
 });
 it('links an existing login with a single bounded payload and no password',async()=>{
  const {client:service,request}=client({platform_user_id:id,username:'existing-login',binding_id:other});
  const input={name:'Synthetic Person',username:'existing-login',phone:'+8613800138000',email:null,existing_username:'existing-login'};
  expect(await service.createPerson(input)).toEqual({platform_user_id:id,username:'existing-login',binding_id:other});
  expect(request).toHaveBeenLastCalledWith('/people','POST',{name:'Synthetic Person',username:'existing-login',phone:'+8613800138000',email:null,existing_username:'existing-login'});
 });
 it.each([[{}],[{password:'synthetic-pass-1',existing_username:'existing-login'}],[{password:'',existing_username:'existing-login'}],[{existing_username:''}]])('rejects ambiguous or empty person modes before transport %j',async extra=>{
  const {client:service,request}=client({});
  const base={name:'Synthetic Person',username:'synthetic-login',phone:'+8613800138000',email:null};
  await expect(service.createPerson({...base,...extra})).rejects.toThrow();expect(request).not.toHaveBeenCalled();
 });
 it('sends the department filter parameters and rejects conflicting ones',async()=>{
  const {client:service,request}=client({items:[],total:0,limit:20,offset:0});
  await service.people({limit:20,offset:0,unit_id:third,include_descendants:true});
  expect(request).toHaveBeenLastCalledWith('/people?limit=20&offset=0&unit_id='+third+'&include_descendants=true','GET',undefined);
  await service.people({limit:20,offset:0,unit_id:third,include_descendants:false});
  expect(request).toHaveBeenLastCalledWith('/people?limit=20&offset=0&unit_id='+third+'&include_descendants=false','GET',undefined);
  await service.people({limit:20,offset:0,unassigned:true});
  expect(request).toHaveBeenLastCalledWith('/people?limit=20&offset=0&unassigned=true','GET',undefined);
  await service.people({limit:20,offset:0,organization_id:third});
  expect(request).toHaveBeenLastCalledWith('/people?limit=20&offset=0&organization_id='+third,'GET',undefined);
  await expect(service.people({limit:20,offset:0,unit_id:third,unassigned:true})).rejects.toThrow('部门筛选无效');
  await expect(service.people({limit:20,offset:0,unit_id:third,organization_id:third})).rejects.toThrow('部门筛选无效');
  await expect(service.people({limit:20,offset:0,unassigned:true,organization_id:third})).rejects.toThrow('部门筛选无效');
 });
 it('reads the paged people directory with bounded query parameters',async()=>{
  const orgEntry={organization_unit_id:third,unit_name:'Synthetic Unit',organization_name:'Synthetic Org',is_primary:true};
  const item={platform_user_id:id,name:'Synthetic Person',username:'synthetic-login',phone:'+8613800138000',email:null,status:'enabled' as const,created_at:time,organizations:[orgEntry]};
  const {client:service,request}=client({items:[item],total:21,limit:20,offset:20});
  expect(await service.people({query:'Synthetic',status:'enabled',limit:20,offset:20})).toEqual({items:[item],total:21,limit:20,offset:20});
  expect(request).toHaveBeenLastCalledWith('/people?limit=20&offset=20&query=Synthetic&status=enabled','GET',undefined);
  request.mockResolvedValue({items:[],total:0,limit:20,offset:40});
  expect(await service.people({limit:20,offset:40})).toEqual({items:[],total:0,limit:20,offset:40});
  expect(request).toHaveBeenLastCalledWith('/people?limit=20&offset=40','GET',undefined);
 });
 it.each([{limit:0},{limit:101},{limit:1.5},{offset:-1},{offset:10001},{offset:0.5},{status:'active' as never},{query:'x'.repeat(257)}])('rejects out-of-window people queries before transport %j',async override=>{
  const {client:service,request}=client({});await expect(service.people({limit:20,offset:0,...override})).rejects.toThrow();expect(request).not.toHaveBeenCalled();
 });
 it('rejects malformed people pages without leaking values',async()=>{
  const orgEntry={organization_unit_id:third,unit_name:'Synthetic Unit',organization_name:'Synthetic Org',is_primary:true};
  const item={platform_user_id:id,name:'Synthetic Person',username:'synthetic-login',phone:'+8613800138000',email:null,status:'enabled' as const,created_at:time,organizations:[orgEntry]};
  const {client:service,request}=client({items:[item],total:1,limit:20,offset:0});
  for(const bad of [
   {items:[{...item,extra:1}],total:1,limit:20,offset:0},
   {items:[{...item,organizations:'none'}],total:1,limit:20,offset:0},
   {items:[{...item,organizations:[{...orgEntry,extra:1}]}],total:1,limit:20,offset:0},
   {items:[{...item,organizations:[{...orgEntry,is_primary:'yes'}]}],total:1,limit:20,offset:0},
   {items:[{...item,status:'active'}],total:1,limit:20,offset:0},
   {items:[item,item],total:2,limit:20,offset:0},
   {items:[item],total:0,limit:20,offset:0},
   {items:[],total:1,limit:20,offset:0},
   {items:[item],total:1,limit:10,offset:0},
   {items:[item],total:1,limit:20,offset:1},
  ]){request.mockResolvedValue(bad);await expect(service.people({limit:20,offset:0})).rejects.toThrow();}
 });
 it('reads account state and rejects inconsistent availability shapes',async()=>{
  const {client:service,request}=client(account());expect(await service.account(id)).toEqual(account());expect(request).toHaveBeenLastCalledWith('/platform-users/'+id+'/account','GET',undefined);
  for(const bad of [{...account(),available:false},{...account(),username:null,enabled:null,binding_id:null,managed:false,available:false,extra:1},{...account(),platform_user_id:other},{...account(),enabled:'yes'}]){request.mockResolvedValue(bad);await expect(service.account(id)).rejects.toThrow();}
  request.mockResolvedValue({platform_user_id:id,username:null,enabled:null,binding_id:null,managed:false,available:false});expect(await service.account(id)).toEqual({platform_user_id:id,username:null,enabled:null,binding_id:null,managed:false,available:false});
 });
 it('resets passwords, toggles status and links accounts with exact payloads',async()=>{
  const {client:service,request}=client(undefined);
  await service.resetPassword(id,'new-pass-123');expect(request).toHaveBeenLastCalledWith('/platform-users/'+id+'/account/password','PUT',{password:'new-pass-123'});
  request.mockResolvedValue({status:'disabled',keycloak_synced:false});expect(await service.setAccountStatus(id,false)).toEqual({status:'disabled',keycloak_synced:false});expect(request).toHaveBeenLastCalledWith('/platform-users/'+id+'/account/status','PUT',{enabled:false});
  request.mockResolvedValue(binding());expect(await service.linkAccount(id,'existing-login')).toEqual(binding());expect(request).toHaveBeenLastCalledWith('/platform-users/'+id+'/account/link','POST',{username:'existing-login'});
  request.mockClear();await expect(service.resetPassword(id,'bad')).rejects.toThrow();await expect(service.linkAccount(id,'Admin Name')).rejects.toThrow();await expect(service.setAccountStatus(id,'yes' as never)).rejects.toThrow();expect(request).not.toHaveBeenCalled();
 });
 it('surfaces only bounded account reason codes and ignores unknown ones',async()=>{
  const fetcher=vi.fn();const service=new SecurityDirectoryClient(new HttpRepository('/synthetic',fetcher,token),token);
  const respond=(status:number,code:string)=>fetcher.mockImplementation(()=>Promise.resolve(new Response(JSON.stringify({code}),{status,headers:{'Content-Type':'application/json'}})));
  respond(409,'account_username_exists');
  await expect(service.createPerson({...person,email:null})).rejects.toMatchObject({status:409,reasonCode:'account_username_exists'});
  respond(409,'unlisted_provider_code');
  await expect(service.createPerson({...person,email:null})).rejects.toMatchObject({status:409,reasonCode:undefined});
  respond(409,'account_role_unavailable');
  await expect(service.createPerson({...person,email:null})).rejects.toMatchObject({status:409,reasonCode:'account_role_unavailable'});
  respond(503,'identity_admin_unavailable');
  await expect(service.account(id)).rejects.toMatchObject({status:503,reasonCode:'identity_admin_unavailable'});
  await expect(service.organizations()).rejects.toMatchObject({status:503,reasonCode:undefined});
 });
});
