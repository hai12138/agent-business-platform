import { expect,it,vi } from 'vitest';
import { HttpRepository } from './http';
import {DataError,HttpResponseError} from './contracts';
import { MemoryAccessToken } from './access';
function checkedFailure(error:unknown):asserts error is HttpResponseError {expect(error).toBeInstanceOf(HttpResponseError);if(!(error instanceof HttpResponseError))throw new Error('Expected HTTP refusal');}
it.each([{principal_kind:'service',status:'enabled'},{principal_kind:'human',status:'active'}])('rejects invalid personnel responses in Chinese without exposing raw fields: %j',async invalid=>{
  // Synthetic response data; the invalid row must never become an accepted user.
  const row={id:'a6a00000-0000-4000-8000-000000000001',...invalid,phone:'SYNTHETIC_PRIVATE_CONTACT',detail:'SYNTHETIC_PRIVATE_DETAIL'};
  const before=structuredClone(row),fetcher=vi.fn<typeof fetch>().mockImplementation(async()=>Response.json([row]));
  const error:unknown=await new HttpRepository('/api',fetcher).list('users').catch(reason=>reason);
  expect(error).toBeInstanceOf(DataError);
  expect(error).toMatchObject({code:'validation',message:'人员响应无效'});
  expect(JSON.stringify(error)).not.toContain('SYNTHETIC_PRIVATE');
  expect(String(error)).not.toContain('SYNTHETIC_PRIVATE');
  expect(fetcher).toHaveBeenCalledTimes(1);
  expect(fetcher.mock.calls[0][0]).toBe('/api/v1/platform-users');
  expect(fetcher.mock.calls[0][1]?.method).toBe('GET');
  expect(fetcher.mock.calls[0][1]?.body).toBeUndefined();
  expect(row).toEqual(before);
});
it('maps organization writes to only the exact S1 DTO fields',async()=>{
  const fetcher=vi.fn<typeof fetch>().mockImplementation(async()=>new Response(JSON.stringify({id:'uuid',name:'示例',status:'enabled'})));
  const http=new HttpRepository('/api',fetcher);
  await http.create('organizations',{name:'示例',description:'frontend-only',fields:{code:'DEMO',extra:'not sent'}});
  expect(fetcher.mock.calls[0][0]).toBe('/api/v1/organizations');
  expect(JSON.parse(String(fetcher.mock.calls[0][1]?.body))).toEqual({name:'示例',code:'DEMO'});
  await http.create('units',{name:'产品部',description:'',fields:{organization_id:'org',code:'PRODUCT',parent_id:'',sort_order:2}});
  expect(fetcher.mock.calls[1][0]).toBe('/api/v1/organizations/org/units');
  expect(JSON.parse(String(fetcher.mock.calls[1][1]?.body))).toEqual({name:'产品部',code:'PRODUCT',parent_id:null,sort_order:2});
  await http.moveUnit('unit','parent');
  expect(fetcher.mock.calls[2][0]).toBe('/api/v1/organization-units/unit/parent');
  await http.lifecycle('units','unit','disabled');
  expect(fetcher.mock.calls[3][0]).toBe('/api/v1/organization-units/unit/lifecycle');
});
it('keeps membership and unbind requests isolated from frontend profile data',async()=>{
  const fetcher=vi.fn<typeof fetch>().mockResolvedValue(new Response(JSON.stringify({id:'uuid',status:'active'})));
  const http=new HttpRepository('/api',fetcher);
  await http.create('memberships',{name:'not sent',description:'',fields:{platform_user_id:'user',organization_unit_id:'unit',membership_type:'employee',is_primary:true}});
  expect(JSON.parse(String(fetcher.mock.calls[0][1]?.body))).toEqual({platform_user_id:'user',organization_unit_id:'unit',membership_type:'employee',is_primary:true});
  fetcher.mockResolvedValueOnce(new Response(null,{status:204}));
  await http.removeById('bindings','binding/id');
  expect(fetcher.mock.calls[1][0]).toBe('/api/v1/identity-bindings/binding%2Fid');
  expect(fetcher.mock.calls[1][1]?.method).toBe('DELETE');
});


it.each(['replacement','same-session-policy-refresh'])('keeps HTTP 401 handling scoped to the issuing identity: %s',async change=>{
  const token=new MemoryAccessToken();token.accept('old-synthetic',60);
  let resolve!:(response:Response)=>void;
  const transport=vi.fn<typeof fetch>().mockReturnValue(new Promise(done=>{resolve=done;}));
  const http=new HttpRepository('/api',transport,token),pending=http.request('/businesses');
  if(change==='replacement')token.accept('new-synthetic',60);else token.recheck();
  resolve(new Response(null,{status:401}));
  await expect(pending).rejects.toMatchObject({status:401,code:'permission'});
  expect(token.read()).toBe(change==='replacement'?'new-synthetic':'');
});
it('keeps the knowledge-setup refusal code from a 409 body and ignores the old nested shape',async()=>{
 const flat=new HttpRepository('/api',async()=>Response.json({code:'model_no_dimensions'},{status:409}));
 await expect(flat.request('/knowledge-setup','POST',{})).rejects.toMatchObject({status:409,reasonCode:'model_no_dimensions'});
 const nested=new HttpRepository('/api',async()=>Response.json({detail:{code:'model_no_dimensions'}},{status:409}));
 expect(await nested.request('/knowledge-setup','POST',{}).catch(reason=>reason.reasonCode)).toBeUndefined();
});
it('keeps the super-administrator reason of an account route 403 and nothing else',async()=>{
 const id='11111111-1111-4111-8111-111111111111';
 for(const [path,method] of [['/platform-users/'+id,'DELETE'],['/platform-users/'+id+'/account/status','PUT'],['/platform-users/'+id+'/account-type','PUT']] as const){
  const http=new HttpRepository('/api',async()=>Response.json({code:'super_admin_required',detail:'PRIVATE'},{status:403}));
  await expect(http.request(path,method,{})).rejects.toMatchObject({status:403,reasonCode:'super_admin_required'});
 }
 const other=new HttpRepository('/api',async()=>Response.json({code:'super_admin_required'},{status:403}));
 expect(await other.request('/model-registry/x','POST',{}).catch(reason=>reason.reasonCode)).toBeUndefined();
});
it('retains only the finite scope-denial reason from an HTTP 403 response',async()=>{
 const http=new HttpRepository('/api',async()=>Response.json({code:'analyst_scope_denied',detail:'UNTRUSTED_PRIVATE_DETAIL'},{status:403}));
 await expect(http.request('/model-registry/synthetic/connection-tests/invoke','POST',{})).rejects.toMatchObject({status:403,reasonCode:'analyst_scope_denied',message:'服务请求失败（403）'});
});
it.each(['unknown code','malformed','oversized','wrong content type','not 403'])('does not propagate an unsafe denial reason: %s',async fault=>{
 const payload=fault==='malformed'?'{not json':JSON.stringify({code:fault==='unknown code'?'PRIVATE_PROVIDER_REASON':'analyst_scope_denied',detail:'UNTRUSTED_PRIVATE_DETAIL'+(fault==='oversized'?'x'.repeat(1100):'')});
 const http=new HttpRepository('/api',async()=>new Response(payload,{status:fault==='not 403'?503:403,headers:{'Content-Type':fault==='wrong content type'?'text/plain':'application/json'}}));
 const error=await http.request('/synthetic').catch(reason=>reason);
 checkedFailure(error);expect(error.reasonCode).toBeUndefined();expect(error.message).not.toContain('PRIVATE');expect(JSON.stringify(error)).not.toContain('PRIVATE');
});
it('retains the finite access-denied reason while dropping server detail',async()=>{
 const http=new HttpRepository('/api',async()=>Response.json({code:'access_denied',detail:'UNTRUSTED'},{status:403}));
 const error=await http.request('/synthetic').catch(reason=>reason);checkedFailure(error);expect(error.reasonCode).toBe('access_denied');expect(JSON.stringify(error)).not.toContain('UNTRUSTED');
});
it('does not wait indefinitely for a 403 response body',async()=>{
 vi.useFakeTimers();let cancelled=false;
 try{
  const http=new HttpRepository('/api',async()=>new Response(new ReadableStream({cancel(){cancelled=true;}}),{status:403,headers:{'Content-Type':'application/json'}}));
  const pending=http.request('/synthetic').catch(reason=>reason);await vi.advanceTimersByTimeAsync(201);
  const error=await pending;checkedFailure(error);expect(error.status).toBe(403);expect(error.reasonCode).toBeUndefined();expect(cancelled).toBe(true);
 }finally{vi.useRealTimers();}
});

it('maps a bounded identity-provider 503 to a retryable network failure without dropping the bearer',async()=>{
 const token=new MemoryAccessToken();token.accept('synthetic',60);
 const http=new HttpRepository('/api',async()=>Response.json({code:'identity_provider_unavailable',detail:'UNTRUSTED_PRIVATE'},{status:503}),token);
 const error=await http.request('/synthetic').catch(reason=>reason);
 expect(error).toBeInstanceOf(DataError);expect(error).not.toBeInstanceOf(HttpResponseError);
 expect(error).toMatchObject({code:'network',message:'平台暂时无法连接企业身份服务，请稍后重试或联系管理员'});
 expect(token.read()).toBe('synthetic');expect(JSON.stringify(error)).not.toContain('UNTRUSTED_PRIVATE');
});
it.each(['unknown code','oversized','wrong content type','wrong status'])('keeps the generic HTTP failure for unusable 503 evidence: %s',async fault=>{
 const body=JSON.stringify({code:fault==='unknown code'?'PRIVATE_PROVIDER_REASON':'identity_provider_unavailable',detail:'UNTRUSTED_PRIVATE'+(fault==='oversized'?'x'.repeat(1100):'')});
 const http=new HttpRepository('/api',async()=>new Response(body,{status:fault==='wrong status'?500:503,headers:{'Content-Type':fault==='wrong content type'?'text/plain':'application/json'}}));
 const error=await http.request('/synthetic').catch(reason=>reason);checkedFailure(error);
 expect(error.status).toBe(fault==='wrong status'?500:503);expect(error.reasonCode).toBeUndefined();expect(JSON.stringify(error)).not.toContain('UNTRUSTED_PRIVATE');
});
it('retains a release conflict code only on the release 409 boundary', async () => {
 const http = new HttpRepository('/api', async () => Response.json({code:'release_channel_not_declared',detail:'UNTRUSTED_PRIVATE_DETAIL'}, {status:409}));
 const error = await http.request('/release-center/channels/synthetic/bind','POST',{}).catch(reason=>reason);
 checkedFailure(error);expect(error.reasonCode).toBe('release_channel_not_declared');expect(JSON.stringify(error)).not.toContain('UNTRUSTED');
 const unrelated = await http.request('/other-resource').catch(reason=>reason);
 checkedFailure(unrelated);expect(unrelated.reasonCode).toBeUndefined();
});
it.each(['unknown code','oversized','wrong content type','wrong status'])('drops unsupported release error evidence: %s',async fault=>{
 const body=JSON.stringify({code:fault==='unknown code'?'release_PRIVATE':'release_channel_not_declared',detail:'PRIVATE'+(fault==='oversized'?'x'.repeat(1100):'')});
 const http=new HttpRepository('/api',async()=>new Response(body,{status:fault==='wrong status'?403:409,headers:{'Content-Type':fault==='wrong content type'?'text/html':'application/json'}}));
 const error=await http.request('/release-center/channels/synthetic/bind','POST',{}).catch(reason=>reason);
 checkedFailure(error);expect(error.reasonCode).toBeUndefined();expect(JSON.stringify(error)).not.toContain('PRIVATE');
});

it('reads a runtime reason code from detail only when code is present but not a reason code, and ignores unknown detail', async () => {
 const path = '/business-capability-publications/candidates/synthetic/action-tests';
 const fromDetail = new HttpRepository('/api', async () => Response.json({code:'validation_error',detail:'reason_required'}, {status:422}));
 const named = await fromDetail.request(path,'POST',{}).catch(reason=>reason);
 checkedFailure(named);expect(named.reasonCode).toBe('reason_required');
 const direct = new HttpRepository('/api', async () => Response.json({code:'action_target_mismatch',detail:'UNTRUSTED'}, {status:422}));
 const exact = await direct.request(path,'POST',{}).catch(reason=>reason);
 checkedFailure(exact);expect(exact.reasonCode).toBe('action_target_mismatch');expect(JSON.stringify(exact)).not.toContain('UNTRUSTED');
 const unknown = new HttpRepository('/api', async () => Response.json({code:'validation_error',detail:'PRIVATE_DETAIL'}, {status:422}));
 const ignored = await unknown.request(path,'POST',{}).catch(reason=>reason);
 checkedFailure(ignored);expect(ignored.reasonCode).toBeUndefined();expect(JSON.stringify(ignored)).not.toContain('PRIVATE_DETAIL');
 const noCode = new HttpRepository('/api', async () => Response.json({detail:'reason_required'}, {status:422}));
 const missing = await noCode.request(path,'POST',{}).catch(reason=>reason);
 checkedFailure(missing);expect(missing.reasonCode).toBeUndefined();
});
it('retains the model deletion refusal codes of the delete route only',async()=>{
 const refuse=(code:string)=>new HttpRepository('/api',async()=>Response.json({code,detail:'x'},{status:409}));
 await expect(refuse('model_delete_in_use_agent').request('/model-registry/synthetic/delete','POST',{})).rejects.toMatchObject({status:409,reasonCode:'model_delete_in_use_agent'});
 await expect(refuse('model_delete_purpose_default').request('/model-registry/synthetic/delete','POST',{})).rejects.toMatchObject({reasonCode:'model_delete_purpose_default'});
 const other=await refuse('model_delete_in_use_agent').request('/model-registry/synthetic/disable','POST',{}).catch(reason=>reason);
 expect((other as {reasonCode?:string}).reasonCode).toBeUndefined();
});
it('keeps the egress refusal code of a model invocation 403 and only there',async()=>{
 const refused=new HttpRepository('/api',async()=>Response.json({code:'provider_egress_denied'},{status:403}));
 await expect(refused.request('/model-registry/11111111-1111-4111-8111-111111111111/connection-tests/invoke','POST',{})).rejects.toMatchObject({status:403,reasonCode:'provider_egress_denied'});
 expect(await refused.request('/model-registry/x/other','POST',{}).catch(reason=>reason.reasonCode)).toBeUndefined();
});
it('keeps the fixed Chinese message of a 409 even though the refusal reason is read first', async () => {
  // 409 bodies are read once for tenant reasons; the message must come from an untouched copy.
  const fetcher = vi.fn<typeof fetch>().mockImplementation(async () => Response.json({ code: 'row_changed', message: '记录已被修改，请刷新后再试' }, { status: 409 }));
  const error: unknown = await new HttpRepository('/api', fetcher).request('/data-tables/a6a00000-0000-4000-8000-000000000001/rows/x', 'PUT', {}).catch(reason => reason);
  checkedFailure(error);
  expect(error.message).toBe('记录已被修改，请刷新后再试');
  const archived: unknown = await new HttpRepository('/api', vi.fn<typeof fetch>().mockImplementation(async () => Response.json({ code: 'dataset_in_use', message: '数据集正被问数模型引用，请先从问数模型中移除后再归档' }, { status: 409 }))).request('/datasets/a6a00000-0000-4000-8000-000000000001/archive', 'POST', {}).catch(reason => reason);
  checkedFailure(archived);
  expect(archived.message).toContain('正被问数模型引用');
});
