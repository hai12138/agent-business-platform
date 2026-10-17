import {describe,expect,it,vi} from 'vitest';
import type {AccessSession} from './access';
import {DataError,HttpResponseError} from './contracts';
import {PluginManifestClient,pluginReadMessage,type PluginManifest,type PublishedPluginManifest} from './real-plugin-manifests';

const id='a8800000-0000-4000-8000-000000000001',other='a8800000-0000-4000-8000-000000000002';
const human:AccessSession={subject_id:other,subject_type:'human',policy_version:1};
function manifest():PluginManifest{return {id,revision:3,selected_revision:3,configuration:{name:'真实 SLA',mechanism:'sla',environment:'TEST',parameters:[{name:'seconds',kind:'integer',required:true,minimum:1,maximum:100,max_length:null}],dependencies:[{kind:'calendar',reference:{resource_id:other,version:'rule-2'}}],timer_semantics:'working_time',pause_policy:'retain_absolute_due_date',interrupting:false},configuration_digest:'a'.repeat(64),disabled:false,owner_id:other,actor_id:other,trace_id:other,reason:'已保存配置',created_at:'2026-10-09T00:00:00Z'};}
function published():PublishedPluginManifest{const row=manifest();return {id,version:3,configuration:row.configuration,configuration_digest:row.configuration_digest,disabled:true,published_at:row.created_at,schema_validated:true,execution_state:'blocked',blocker:'calendar_and_runtime_qualification_required'};}
function fixture(value:unknown=manifest()){
 const generation={value:1},request=vi.fn().mockResolvedValue(value),session=vi.fn().mockResolvedValue(human);
 return {generation,request,session,client:new PluginManifestClient({request},{session,generation:()=>generation.value})};
}
function deferred<T>(){let resolve!:(value:T)=>void;const promise=new Promise<T>(done=>{resolve=done;});return {promise,resolve};}

describe('public Plugin Manifest reads',()=>{
 it('uses only exact public GET paths and distinguishes immutable revisions from publications',async()=>{
  const f=fixture();await f.client.get(id);f.request.mockResolvedValue({...manifest(),selected_revision:2});await f.client.get(id,2);
  f.request.mockResolvedValue({items:[manifest()],next_offset:null});await f.client.page(50);await f.client.history(id,100);
  f.request.mockResolvedValue(published());expect(await f.client.version(id,3)).toEqual(published());
  expect(f.request.mock.calls).toEqual([[`/plugin-manifests/${id}`],[`/plugin-manifests/${id}/revisions/2`],['/plugin-manifests?limit=50&offset=50'],[`/plugin-manifests/${id}/revisions?limit=50&offset=100`],[`/plugin-manifests/${id}/versions/3`]]);
 });
 it('waits for verified Human identity before transport',async()=>{
  const f=fixture(),pending=deferred<AccessSession>();f.session.mockReturnValue(pending.promise);const result=f.client.get(id);
  expect(f.request).not.toHaveBeenCalled();pending.resolve(human);await result;expect(f.request).toHaveBeenCalledOnce();
 });
 it.each(['service','missing','invalid subject','replaced'] as const)('denies %s identity before transport',async kind=>{
  const f=fixture();if(kind==='service')f.session.mockResolvedValue({...human,subject_type:'service'});
  if(kind==='missing')f.session.mockRejectedValue(new DataError('permission','private'));
  if(kind==='invalid subject')f.session.mockResolvedValue({...human,subject_id:'preview'});
  if(kind==='replaced')f.session.mockImplementation(async()=>{f.generation.value++;return human;});
  const result=f.client.get(id);await expect(result).rejects.toBeInstanceOf(DataError);
  if(kind==='service')await expect(result).rejects.toMatchObject({code:'permission',message:'插件管理需要已验证的人员会话。'});
  expect(f.request).not.toHaveBeenCalled();
 });
 it('discards a late response after a policy or identity generation change',async()=>{
  const f=fixture(),pending=deferred<PluginManifest>();f.request.mockReturnValue(pending.promise);const result=f.client.get(id);await Promise.resolve();
  expect(f.request).toHaveBeenCalledOnce();f.generation.value++;pending.resolve(manifest());await expect(result).rejects.toMatchObject({code:'permission'});
 });
 it.each([401,403,404,503])('propagates %i without preview data or a synthetic empty page',async status=>{
  const f=fixture();f.request.mockRejectedValue(new HttpResponseError(status,'permission','private'));
  await expect(f.client.page()).rejects.toMatchObject({status});expect(f.request).toHaveBeenCalledOnce();
 });
 it('keeps resource reads independent of directory refusal',async()=>{
  const f=fixture();f.request.mockRejectedValueOnce(new HttpResponseError(403,'permission','private'));
  await expect(f.client.page()).rejects.toMatchObject({status:403});expect(await f.client.get(id)).toEqual(manifest());
 });
 it.each(['preview','../agents','https://example.test','a8800000-0000-4000-8000-000000000001?x=1'])('rejects non-platform ID %s before requests',value=>{
  const f=fixture();expect(()=>f.client.get(value)).toThrow();expect(f.session).not.toHaveBeenCalled();expect(f.request).not.toHaveBeenCalled();
 });
 it.each([0,-1,1.1,1000000001,NaN,Infinity])('rejects invalid exact version %s before transport',value=>{
  const f=fixture();expect(()=>f.client.version(id,value)).toThrow();expect(f.request).not.toHaveBeenCalled();
 });
 it.each([-1,10001,0.1,NaN])('rejects invalid offset %s',value=>{const f=fixture();expect(()=>f.client.page(value)).toThrow();expect(f.request).not.toHaveBeenCalled();});
 it('retains server pagination, including a bounded last readable window',async()=>{
  const f=fixture({items:[],next_offset:10050});expect((await f.client.page(10000)).next_offset).toBe(10050);
  f.request.mockResolvedValue({items:[manifest()],next_offset:999});await expect(f.client.page()).rejects.toMatchObject({code:'validation'});
 });
 it.each(['wrong id','wrong selected revision','future revision','unknown field','invalid digest','duplicate parameter','duplicate dependency','mutable reference','interrupting','invalid bound','wrong environment'] as const)('rejects closed-contract violation: %s',async kind=>{
  const row=manifest();let value:unknown=row;
  if(kind==='wrong id')row.id=other;if(kind==='wrong selected revision')row.selected_revision=2;if(kind==='future revision')row.selected_revision=4;
  if(kind==='unknown field')value={...row,engine_url:'private'};if(kind==='invalid digest')row.configuration_digest='invalid';
  if(kind==='duplicate parameter')row.configuration.parameters.push(row.configuration.parameters[0]);if(kind==='duplicate dependency')row.configuration.dependencies.push(row.configuration.dependencies[0]);
  if(kind==='mutable reference')row.configuration.dependencies[0].reference.version='latest';
  if(kind==='interrupting')value={...row,configuration:{...row.configuration,interrupting:true}};
  if(kind==='invalid bound')row.configuration.parameters[0].maximum=0;
  if(kind==='wrong environment')value={...row,configuration:{...row.configuration,environment:'PROD'}};
  await expect(fixture(value).client.get(id)).rejects.toMatchObject({code:'validation'});
 });
 it('rejects cross-resource, duplicate and historical rows in directory/history responses',async()=>{
  for(const rows of [[manifest(),manifest()],[{...manifest(),selected_revision:2}]])await expect(fixture({items:rows,next_offset:null}).client.page()).rejects.toMatchObject({code:'validation'});
  await expect(fixture({items:[{...manifest(),id:other}],next_offset:null}).client.history(id)).rejects.toMatchObject({code:'validation'});
  await expect(fixture({items:[manifest(),manifest()],next_offset:null}).client.history(id)).rejects.toMatchObject({code:'validation'});
 });
 it.each([{id:other},{version:2},{execution_state:'active'},{schema_validated:false},{blocker:null}])('never accepts mismatched or fabricated runtime qualification %o',async change=>{
  await expect(fixture({...published(),...change}).client.version(id,3)).rejects.toMatchObject({code:'validation'});
 });
 it.each([new HttpResponseError(403,'permission','private'),new HttpResponseError(404,'not_found','private'),new Error('private'),new DataError('network','private')])('does not reflect raw server details %s',error=>{expect(pluginReadMessage(error)).not.toContain('private');});
 it('localizes denied scope while retaining the exact permission identifier and masking arbitrary error content',()=>{
  expect(pluginReadMessage(new HttpResponseError(403,'permission','private credentials'))).toBe('读取被拒绝（403）：需要当前测试环境范围的 plugin_manifest/read 权限。目录与精确资源分别授权。');
  expect(pluginReadMessage(new DataError('permission','private credentials'))).toBe('身份或权限已变化，请重新验证会话后读取。');
  expect(pluginReadMessage(new Error('private credentials'))).toBe('插件读取未完成或响应无效，请重试；未将失败结果计为零。');
 });
});
