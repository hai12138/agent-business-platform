import {describe,expect,it,vi} from 'vitest';
import {DataError,HttpResponseError} from './contracts';
import {HttpRepository} from './http';
import {MemoryAccessToken} from './access';
import {credentialError,credentialTargetAllows,ModelCredentialsClient,readConnectionTest,readCredentialState,type CredentialState,type CredentialTarget} from './model-credentials';

const id='a6600000-0000-4000-8000-000000000001',generation='a6600000-0000-4000-8000-000000000002',owner='a6600000-0000-4000-8000-000000000003',session='a6600000-0000-4000-8000-000000000004',key='a6600000-0000-4000-8000-000000000005',testId='a6600000-0000-4000-8000-000000000006';
const secret='synthetic-test-key-only',stamp='2026-10-08T01:00:00Z';
const target:CredentialTarget={id,revision:2,selected_revision:2,disabled:false,configuration:{environment:'TEST'}};
const state:CredentialState={registry_id:id,registry_revision:2,credential_reference:'credential://test-memory/'+session+'/'+generation,generation,owner_id:owner,status:'available',expires_at:stamp,storage:'process_memory',test_admission:'synthetic'};
const missing={...state,credential_reference:null,generation:null,owner_id:null,status:'missing',expires_at:null};
const passed={id:testId,registry_id:id,registry_revision:2,credential_generation:generation,status:'passed',evidence_kind:'synthetic_transport',code:null,attempt_count:1,created_at:stamp,completed_at:stamp};
function json(value:unknown,status=200){return new Response(JSON.stringify(value),{status,headers:{'Content-Type':'application/json'}});}

describe('TEST model credential closed response boundary',()=>{
  it('requires encrypted references and no expiry for persistent states',()=>{
    const persistent={...state,storage:'encrypted_postgres',expires_at:null,credential_reference:'credential://encrypted/'+session+'/'+generation};
    expect(readCredentialState(persistent,id,2).storage).toBe('encrypted_postgres');
    for(const patch of [{expires_at:stamp},{credential_reference:state.credential_reference},{storage:'process_memory'}])expect(()=>readCredentialState({...persistent,...patch},id,2)).toThrow();
    expect(readCredentialState({...missing,storage:'encrypted_postgres'},id,2).status).toBe('missing');
  });
  it('reads exact saved revision and every non-secret state, preserving synthetic evidence as synthetic',()=>{
    for(const status of ['available','expired','revoked','unavailable'])expect(readCredentialState({...state,status},id,2).status).toBe(status);
    expect(readCredentialState(missing,id,2).generation).toBeNull();
    expect(readConnectionTest(passed,id,2,generation).evidence_kind).toBe('synthetic_transport');
  });
  it.each([
    {secret},{api_key:secret},{hint:secret},{suffix:secret},{registry_id:owner},{registry_revision:3},{storage:'database'},{storage:['process_memory']},{test_admission:'real'},
    {status:'verified'},{status:['available']},{test_admission:['synthetic']},{generation:'bad-id'},{owner_id:'external-user'},{expires_at:'now'},
    {credential_reference:'credential://'+secret},{credential_reference:'credential://test-memory/'+secret+'/'+generation},
    {credential_reference:'credential://test-memory/'+session+'/'+owner},{status:'missing'},
  ])('rejects unknown, secret-bearing and wrong-target credential data %o',patch=>{
    expect(()=>readCredentialState({...state,...patch},id,2)).toThrow();
  });
  it('rejects missing fields and missing state mixed with another credential reference',()=>{
    const partial:Record<string,unknown>={...state};delete partial.owner_id;
    expect(()=>readCredentialState(partial,id,2)).toThrow();
    expect(()=>readCredentialState({...missing,credential_reference:state.credential_reference},id,2)).toThrow();
  });
  it('accepts the measured vector size on a passed test only, as a bounded integer',()=>{
    expect(readConnectionTest({...passed,measured_dimensions:1024},id,2,generation,testId).measured_dimensions).toBe(1024);
    for(const wrong of [0,65537,1.5,'1024',null])expect(()=>readConnectionTest({...passed,measured_dimensions:wrong},id,2,generation,testId)).toThrow();
    expect(()=>readConnectionTest({...passed,status:'failed',evidence_kind:null,code:'connection_test_failed',measured_dimensions:1024},id,2,generation,testId)).toThrow();
  });
  it('accepts a bounded vendor detail next to a failure code and nothing else',()=>{
    const failed={...passed,status:'failed',evidence_kind:null,completed_at:'2026-12-14T00:00:00Z',code:'connection_test_failed',failure_code:'provider_model_unsupported'};
    expect(readConnectionTest({...failed,failure_detail:'Unsupported model'},id,2,generation,testId).failure_detail).toBe('Unsupported model');
    expect(()=>readConnectionTest({...failed,failure_detail:'x'.repeat(301)},id,2,generation,testId)).toThrow();
    expect(()=>readConnectionTest({...failed,failure_detail:5},id,2,generation,testId)).toThrow();
    const {failure_code,...withoutCode}=failed;void failure_code;
    expect(()=>readConnectionTest({...withoutCode,failure_detail:'orphan'},id,2,generation,testId)).toThrow();
  });
  it.each([
    {id:owner},{registry_id:owner},{registry_revision:3},{credential_generation:owner},{secret},{raw_response:secret},
    {evidence_kind:'real_provider'},{status:'verified'},{attempt_count:2},{attempt_count:0},{created_at:'yesterday'},
    {completed_at:null},{status:'accepted'},{code:'upstream '+secret},{code:'synthetic_key_only'},{code:'connection_test_success'},{code:''},{code:['connection_test_unknown']},{status:['passed']},
  ])('rejects substituted or misleading test results %o',patch=>{
    expect(()=>readConnectionTest({...passed,...patch},id,2,generation,testId)).toThrow();
  });
  it('requires bounded terminal evidence and permits explicit unknown result',()=>{
    expect(readConnectionTest({...passed,status:'unknown',evidence_kind:null,code:'connection_test_unknown'},id,2,generation).status).toBe('unknown');
    expect(readConnectionTest({...passed,status:'unknown',evidence_kind:null,completed_at:null},id,2,generation).completed_at).toBeNull();
    expect(readConnectionTest({...passed,status:'blocked',evidence_kind:null,attempt_count:0},id,2,generation).status).toBe('blocked');
    expect(readConnectionTest({...passed,status:'blocked',evidence_kind:null,code:'connection_test_denied',attempt_count:1},id,2,generation).attempt_count).toBe(1);
    expect(readConnectionTest({...passed,status:'failed',code:'connection_test_failed'},id,2,generation).code).toBe('connection_test_failed');
    expect(readConnectionTest({...passed,status:'accepted',evidence_kind:null,attempt_count:0,completed_at:null},id,2,generation).status).toBe('accepted');
  });
});

describe('credential commands do not retry, cache or reflect secrets',()=>{
  it('sends exact revision and idempotency key once; discards outbound object secret after completion',async()=>{
    let snapshot:unknown;let retained:unknown;
    const request=vi.fn(async(_path:string,_method?:string,body?:unknown)=>{snapshot=structuredClone(body);retained=body;return {...state,registry_revision:3,status:'unavailable'};});
    const result=await new ModelCredentialsClient({request}).provision(target,secret,'user entry',key);
    expect(request).toHaveBeenCalledOnce();expect(request.mock.calls[0].slice(0,2)).toEqual(['/model-registry/'+id+'/credential','POST']);
    expect(snapshot).toEqual({expected_revision:2,secret,reason:'user entry',idempotency_key:key});
    expect(retained).toEqual({expected_revision:2,secret:'',reason:'user entry',idempotency_key:key});
    expect(result.status).toBe('unavailable');expect(JSON.stringify(result)).not.toContain(secret);
  });
  it('reads state independently after staged save and never dispatches a test implicitly',async()=>{
    const request=vi.fn().mockResolvedValueOnce({...state,registry_revision:3,status:'unavailable'}).mockResolvedValueOnce({...state,registry_revision:3});
    const client=new ModelCredentialsClient({request});await client.provision(target,secret,'user entry',key);
    expect(request).toHaveBeenCalledOnce();
    await client.state({...target,revision:3,selected_revision:3});
    expect(request.mock.calls[1]).toEqual(['/model-registry/'+id+'/credential']);
  });
  it.each(['', 'synthetic key', 'synthetic\nkey', 'synthetic\u0000key','合成密钥','x'.repeat(4097)])('rejects invalid secret before transport',async value=>{
    const request=vi.fn();await expect(new ModelCredentialsClient({request}).provision(target,value,'entry',key)).rejects.toThrow();expect(request).not.toHaveBeenCalled();
  });
  it('rejects a secret copied into an audit reason before transport',async()=>{
    const request=vi.fn();await expect(new ModelCredentialsClient({request}).provision(target,secret,'reason: '+secret,key)).rejects.toThrow();expect(request).not.toHaveBeenCalled();
  });
  it.each([{disabled:true},{selected_revision:1},{revision:0},{configuration:{environment:'PROD' as never}},{id:'../../unexpected'}])('rejects disabled, historical, invalid and PROD targets before transport',async patch=>{
    const request=vi.fn();await expect(new ModelCredentialsClient({request}).provision({...target,...patch},secret,'entry',key)).rejects.toThrow();expect(request).not.toHaveBeenCalled();
  });
  it('allows current disabled TEST read and owner revoke while denying provision and test',async()=>{
    const disabled={...target,disabled:true};const retained={...state,status:'unavailable' as const};
    const request=vi.fn().mockResolvedValueOnce(retained).mockResolvedValueOnce({...retained,registry_revision:3,status:'revoked'});
    const client=new ModelCredentialsClient({request});
    expect(credentialTargetAllows(disabled,'read')).toBe(true);expect(credentialTargetAllows(disabled,'revoke')).toBe(true);
    expect(credentialTargetAllows(disabled,'provision')).toBe(false);expect(credentialTargetAllows(disabled,'test')).toBe(false);
    expect((await client.state(disabled)).status).toBe('unavailable');
    const result=await client.revoke(disabled,retained,'revoke disabled credential',key);
    expect(result.registry_revision).toBe(3);expect(result.generation).toBe(generation);expect(result.owner_id).toBe(owner);expect(result.credential_reference).toBe(state.credential_reference);
    await expect(client.provision(disabled,secret,'entry',key)).rejects.toThrow();
    await expect(client.startTest(disabled,state,key)).rejects.toThrow();
    expect(request.mock.calls).toEqual([['/model-registry/'+id+'/credential'],['/model-registry/'+id+'/credential/revoke','POST',{expected_revision:2,generation,reason:'revoke disabled credential',idempotency_key:key}]]);
  });
  it.each([{selected_revision:1},{configuration:{environment:'PROD' as never}}])('keeps historical and PROD reads and revokes closed %o',async patch=>{
    const request=vi.fn();const client=new ModelCredentialsClient({request});const row={...target,disabled:true,...patch};
    for(const operation of ['read','revoke','provision','test'] as const)expect(credentialTargetAllows(row,operation)).toBe(false);
    await expect(client.state(row)).rejects.toThrow();await expect(client.revoke(row,state,'revocation',key)).rejects.toThrow();expect(request).not.toHaveBeenCalled();
  });
  it('rejects a disabled registry response claiming its credential is available',async()=>{
    const request=vi.fn().mockResolvedValue(state);
    await expect(new ModelCredentialsClient({request}).state({...target,disabled:true})).rejects.toThrow();expect(request).toHaveBeenCalledOnce();
  });
  it('rejects a stale revision or changed generation in disabled revoke responses',async()=>{
    for(const patch of [{registry_revision:2},{generation:owner},{credential_reference:'credential://test-memory/'+session+'/'+owner}]){
      const request=vi.fn().mockResolvedValue({...state,registry_revision:3,status:'revoked',...patch});
      await expect(new ModelCredentialsClient({request}).revoke({...target,disabled:true},{...state,status:'unavailable'},'revoke',key)).rejects.toThrow();expect(request).toHaveBeenCalledOnce();
    }
  });
  it('requires exact mutation response revision and never adopts another target',async()=>{
    for(const patch of [{registry_revision:2},{registry_revision:4},{registry_id:owner},{status:'revoked'}]){
      const request=vi.fn().mockResolvedValue({...state,registry_revision:3,...patch});
      await expect(new ModelCredentialsClient({request}).provision(target,secret,'entry',key)).rejects.toThrow();expect(request).toHaveBeenCalledOnce();
    }
  });
  it.each(['permission','conflict','network','not_found','validation'] as const)('redacts %s errors and clears the submitted object on rejection',async code=>{
    let retained:unknown;
    const request=vi.fn(async(_path:string,_method?:string,body?:unknown)=>{retained=body;throw new DataError(code,'provider echoed '+secret);});
    const result=await new ModelCredentialsClient({request}).provision(target,secret,'entry',key).catch(error=>error);
    expect(result).toBeInstanceOf(DataError);expect(result.message).not.toContain(secret);expect(request).toHaveBeenCalledOnce();expect(JSON.stringify(retained)).not.toContain(secret);
  });
  it('never exposes untrusted generic errors or parses secrets from malformed JSON',async()=>{
    expect(credentialError(new Error(secret)).message).not.toContain(secret);
    const transport=vi.fn<typeof fetch>().mockResolvedValue(new Response('{"secret":"'+secret+'"', {status:200}));
    const client=new ModelCredentialsClient(new HttpRepository('/api',transport,new MemoryAccessToken()));
    const result=await client.provision(target,secret,'entry',key).catch(error=>error);
    expect(result.message).not.toContain(secret);expect(transport).toHaveBeenCalledOnce();
  });
  it('uses authenticated transport and never puts a synthetic key in URL, header or response',async()=>{
    const token=new MemoryAccessToken();token.accept('synthetic-bearer',300);
    const transport=vi.fn<typeof fetch>().mockResolvedValue(json({...state,registry_revision:3,status:'unavailable'},201));
    await new ModelCredentialsClient(new HttpRepository('/api',transport,token)).provision(target,secret,'entry',key);
    const [url,init]=transport.mock.calls[0];expect(url).toBe('/api/v1/model-registry/'+id+'/credential');
    expect(JSON.stringify(init?.headers)).not.toContain(secret);expect(init?.redirect).toBe('error');expect(init?.credentials).toBe('omit');
    expect(JSON.parse(String(init?.body))).toEqual({expected_revision:2,secret,reason:'entry',idempotency_key:key});
  });
  it('distinguishes an unassembled or unavailable service without echoing its body',async()=>{
    const failure=new HttpResponseError(503,'validation',secret);
    const safe=credentialError(failure);expect(safe.message).toContain('尚未启用');expect(credentialError(safe).message).not.toContain(secret);
    const transport=vi.fn<typeof fetch>().mockResolvedValue(json({code:secret},503));
    await expect(new ModelCredentialsClient(new HttpRepository('/api',transport)).state(target)).rejects.toMatchObject({status:503,code:'unsupported'});
  });
  it('401 clears auth generation without retry or reflecting the response body',async()=>{
    const token=new MemoryAccessToken();token.accept('synthetic-bearer',300);// Authentication invalidation now advances availability, preserving ordinary draft identity.
    const generation=token.snapshot(),identity=token.sessionSnapshot(),availability=token.availabilitySnapshot(),credential=token.credentialSnapshot();
    const transport=vi.fn<typeof fetch>().mockResolvedValue(json({code:secret},401));
    const result=await new ModelCredentialsClient(new HttpRepository('/api',transport,token)).provision(target,secret,'entry',key).catch(error=>error);
    expect(token.snapshot()).toBe(generation);expect(token.sessionSnapshot()).toBe(identity);
    expect(token.availabilitySnapshot()).toBeGreaterThan(availability);expect(token.credentialSnapshot()).toBeGreaterThan(credential);
    expect(token.read()).toBe('');expect(token.unavailableSnapshot()).toBe(true);expect(token.checkAvailability()).toBe(false);
    expect(result.code).toBe('permission');expect(result.message).not.toContain(secret);expect(transport).toHaveBeenCalledOnce();
  });
  it('revoke pins generation and expects a new revision with retained reference',async()=>{
    const request=vi.fn().mockResolvedValue({...state,registry_revision:3,status:'revoked'});
    await new ModelCredentialsClient({request}).revoke(target,state,'revoke',key);
    expect(request).toHaveBeenCalledExactlyOnceWith('/model-registry/'+id+'/credential/revoke','POST',{expected_revision:2,generation,reason:'revoke',idempotency_key:key});
  });
  it('requires synthetic admission and an available matching generation before test dispatch',async()=>{
    const request=vi.fn();const client=new ModelCredentialsClient({request});
    for(const patch of [{test_admission:'unconfigured' as const},{status:'unavailable' as const},{status:'expired' as const},{status:'revoked' as const},{registry_revision:1}])await expect(client.startTest(target,{...state,...patch},key)).rejects.toThrow();
    expect(request).not.toHaveBeenCalled();
  });
  it('dispatches one explicit test and uses GET only for every status refresh',async()=>{
    const request=vi.fn().mockResolvedValueOnce({...passed,status:'accepted',evidence_kind:null,attempt_count:0,completed_at:null}).mockResolvedValue(passed);
    const client=new ModelCredentialsClient({request});await client.startTest(target,state,key);
    await client.test(target,state,testId);await client.test(target,state,testId);
    expect(request.mock.calls).toEqual([
      ['/model-registry/'+id+'/connection-tests','POST',{expected_revision:2,credential_generation:generation,idempotency_key:key}],
      ['/model-registry/'+id+'/connection-tests/'+testId],['/model-registry/'+id+'/connection-tests/'+testId],
    ]);
  });
  it('does not retry an unknown start or generate a replacement idempotency key',async()=>{
    const request=vi.fn().mockRejectedValue(new DataError('network',secret));
    await expect(new ModelCredentialsClient({request}).startTest(target,state,key)).rejects.toMatchObject({code:'network'});expect(request).toHaveBeenCalledOnce();
  });
  it('blocks invalid idempotency keys and stale credentials before any command',async()=>{
    const request=vi.fn();const client=new ModelCredentialsClient({request});
    await expect(client.provision(target,secret,'entry','')).rejects.toThrow();
    await expect(client.revoke(target,{...state,registry_revision:1},'revoke',key)).rejects.toThrow();
    await expect(client.test(target,state,'../../test')).rejects.toThrow();expect(request).not.toHaveBeenCalled();
  });
});

describe('Provider receipt bridge preserves old wire shape',()=>{
  it('decodes only an exact successful completion for both actual evidence kinds',()=>{
    for(const kind of ['real_provider','synthetic_transport'])expect(readConnectionTest({...passed,evidence_kind:kind,provider_completion_id:testId},id,2,generation).provider_completion_id).toBe(testId);
    expect(Object.hasOwn(readConnectionTest(passed,id,2,generation),'provider_completion_id')).toBe(false);
    expect(readCredentialState({...state,test_admission:'provider'},id,2).test_admission).toBe('provider');
  });
  it.each([{provider_completion_id:null},{provider_completion_id:owner},{provider_completion_id:testId,status:'unknown'},{provider_completion_id:testId,code:'connection_test_failed'},{provider_completion_id:testId,attempt_count:0}])('rejects forged completion association %o',patch=>{
    expect(()=>readConnectionTest({...passed,evidence_kind:'real_provider',...patch},id,2,generation)).toThrow();
  });
  it('provider admission sends only the unchanged test request whitelist',async()=>{
    const request=vi.fn().mockResolvedValue({...passed,status:'accepted',attempt_count:0,evidence_kind:null,completed_at:null});
    await new ModelCredentialsClient({request}).startTest(target,{...state,test_admission:'provider'},key);
    expect(request.mock.calls).toEqual([['/model-registry/'+id+'/connection-tests','POST',{expected_revision:2,credential_generation:generation,idempotency_key:key}]]);
  });
});

describe('connection test failure_code',()=>{
  const blocked={...passed,status:'blocked',evidence_kind:null,code:'connection_test_denied',attempt_count:0};
  it('is accepted only for a blocked, failed or unknown test and only as a finite code',()=>{
    expect(readConnectionTest({...blocked,failure_code:'provider_destination_denied'},id,2,generation).failure_code).toBe('provider_destination_denied');
    expect(readConnectionTest(blocked,id,2,generation).failure_code).toBeUndefined();
    for(const bad of [{failure_code:7},{failure_code:'Bad Code'},{failure_code:'x'.repeat(90)}])expect(()=>readConnectionTest({...blocked,...bad},id,2,generation)).toThrow();
    expect(()=>readConnectionTest({...passed,failure_code:'provider_connect_failed'},id,2,generation)).toThrow();
  });
});
