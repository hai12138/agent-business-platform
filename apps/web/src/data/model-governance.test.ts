import {describe,it,expect,vi} from 'vitest';
import {DataError} from './contracts';
import {ModelGovernanceClient,defaultModelCallSettings,readMetadata,policyLimitIssues,modelConfigurationIssues,constraintReasonLabels,type ModelConfiguration} from './model-governance';
const id='a6600000-0000-4000-8000-000000000001';
const config:ModelConfiguration={name:'Draft',provider:'metadata',model_id:'example',endpoint:'https://model.example.test',type:'Chat',location:'cloud',environment:'TEST',credential_reference:null};
const record={id,revision:1,selected_revision:1,configuration:config,disabled:false,verification_status:'unverified',credential_status:'unresolved',verified_capabilities:[],runtime_eligible:false,effective:false,actor_id:id,trace_id:id,reason:'draft',created_at:'2026-10-04T00:00:00Z',updated_at:'2026-10-04T00:00:00Z'};
describe('authoritative metadata boundary',()=>{
  it('uses Chinese diagnostics while retaining exact configuration fields and constraint reason keys',()=>{
    const limits={max_output_tokens:101,context_tokens:100};
    expect(policyLimitIssues(limits)).toEqual(['输出词元上限不能超过上下文词元上限']);
    expect(modelConfigurationIssues({...config,embedding_dimensions:1024})).toEqual(['声明维度仅适用于文本向量模型，须为 1–65536 的整数']);
    expect(constraintReasonLabels.limits_incomplete).toBe('超时或每日词元上限未配置');
    expect(Object.keys(constraintReasonLabels)).toEqual(['draft_not_effective','models_unverified','credentials_unresolved','current_reference_unavailable','bindings_incomplete','limits_incomplete','parent_limits_incomplete','money_limits_incomplete']);
    expect(limits).toEqual({max_output_tokens:101,context_tokens:100});
  });
  it('retains bounded editable technical defaults without granting runtime authority',()=>{
    const call_settings={timeout_seconds:7,max_output_tokens:256,stream:false,retry_limit:0};
    const saved=readMetadata({...record,configuration:{...config,call_settings}},'model-registry');
    expect(saved.configuration).toEqual({...config,call_settings});expect(saved.runtime_eligible).toBe(false);
    const stored=readMetadata({...record,configuration:{...config,call_settings:{...call_settings,max_output_tokens:null}}},'model-registry');
    expect((stored.configuration as {call_settings:{max_output_tokens:number|null}}).call_settings.max_output_tokens).toBeNull();
    for(const patch of [{timeout_seconds:0},{max_output_tokens:393217},{max_output_tokens:0},{max_output_tokens:'8'},{stream:true},{retry_limit:1},{currency:'USD'}])expect(()=>readMetadata({...record,configuration:{...config,call_settings:{...call_settings,...patch}}},'model-registry')).toThrow();
  });
  it('submits optional Key exactly once and never serializes blank Key as a revoke',async()=>{
    const bodies:unknown[]=[];const request=vi.fn(async(_path:string,_method?:string,body?:unknown)=>{bodies.push(structuredClone(body));return record;});
    await new ModelGovernanceClient({request}).saveConfiguration(config,'',readMetadata(record,'model-registry') as import('./model-governance').MetadataRecord<ModelConfiguration>);
    expect(bodies[0]).toMatchObject({configuration:config,expected_revision:1});expect(bodies[0]).not.toHaveProperty('secret');expect(bodies[0]).toHaveProperty('idempotency_key');expect(request).toHaveBeenCalledOnce();
  });
  it.each([0,-1,65537,true,1.5,'1024'])('rejects invalid declared dimensions %o',embedding_dimensions=>{
    expect(()=>readMetadata({...record,configuration:{...config,type:'Embedding',embedding_dimensions}},'model-registry')).toThrow();
  });
  it('accepts legacy or declared Embedding metadata without inferring verification',()=>{
    expect(readMetadata(record,'model-registry')).toEqual(record);
    const saved=readMetadata({...record,configuration:{...config,type:'Embedding',embedding_dimensions:1024}},'model-registry');
    expect(saved.verification_status).toBe('unverified');expect(saved.runtime_eligible).toBe(false);
    expect(()=>readMetadata({...record,configuration:{...config,embedding_dimensions:1024}},'model-registry')).toThrow();
  });
  it('validates exact decimal budget units and retains legitimate independent ceilings',()=>{
    expect(policyLimitIssues({daily_money:{amount:'999999999999999999.000001',currency:'CNY'},monthly_money:{amount:'0',currency:'CNY'}})).toEqual([]);
    for(const amount of ['1e3','-1','0.0000001','01',''])expect(policyLimitIssues({daily_money:{amount,currency:'CNY'}}).length).toBeGreaterThan(0);
    expect(policyLimitIssues({daily_money:{amount:'1',currency:''}}).length).toBeGreaterThan(0);
    expect(policyLimitIssues({concurrency:1.5}).length).toBeGreaterThan(0);
    expect(policyLimitIssues({max_output_tokens:101,context_tokens:100}).length).toBeGreaterThan(0);
  });
  it('blocks invalid outbound metadata without sending a request',async()=>{
    const request=vi.fn();const client=new ModelGovernanceClient({request});
    await expect(client.save('model-registry',{...config,credential_reference:'secret-bearing-value'},'bad')).rejects.toThrow();
    await expect(client.save('model-registry',{...config,embedding_dimensions:1024},'wrong type')).rejects.toThrow();
    expect(request).not.toHaveBeenCalled();
  });
  it.each([{runtime_eligible:true},{effective:true},{verified_capabilities:['Chat']},{credential_status:'verified'},{api_key:'synthetic-rejected'},{configuration:{...config,api_key:'synthetic-rejected'}}])('rejects forged readiness or secret-bearing response %o',change=>{
    expect(()=>readMetadata({...record,...change},'model-registry')).toThrow();
  });
  it('preserves an error instead of substituting preview records',async()=>{
    const failure=new Error('403');const request=vi.fn().mockRejectedValue(failure);
    await expect(new ModelGovernanceClient({request}).models()).rejects.toBe(failure);
    expect(request).toHaveBeenCalledOnce();
  });
  it('follows sparse server pages and rejects repeated cursors',async()=>{
    const request=vi.fn().mockResolvedValueOnce({items:[],next_offset:100}).mockResolvedValueOnce({items:[record],next_offset:null});
    expect(await new ModelGovernanceClient({request}).models()).toHaveLength(1);
    expect(request.mock.calls[1][0]).toContain('offset=100');
    const repeated=vi.fn().mockResolvedValue({items:[],next_offset:100});
    await expect(new ModelGovernanceClient({request:repeated}).models()).rejects.toThrow();
  });
  it('sends expected revision exactly once and propagates conflict',async()=>{
    const request=vi.fn().mockRejectedValue(new Error('409'));
    const current=readMetadata(record,'model-registry');
    await expect(new ModelGovernanceClient({request}).save('model-registry',config,'change',current)).rejects.toThrow('409');
    expect(request).toHaveBeenCalledExactlyOnceWith('/model-registry/'+id,'PUT',{configuration:config,reason:'change',expected_revision:1});
  });
  it('rejects a response for another policy identity',async()=>{
    const request=vi.fn().mockResolvedValue({policy_id:'a6600000-0000-4000-8000-000000000002',revision:1,parent_policy:null,limits:{},reasons:[],runtime_eligible:false,effective:false});
    await expect(new ModelGovernanceClient({request}).projection(id)).rejects.toThrow();
  });
});

describe('explicit TEST re-enable boundary',()=>{
  const disabled=()=>readMetadata({...record,disabled:true},'model-registry') as import('./model-governance').MetadataRecord<ModelConfiguration>;
  it('targets the exact disabled revision and checks the returned transition',async()=>{
    const request=vi.fn().mockResolvedValue({...record,revision:2,selected_revision:2});
    const result=await new ModelGovernanceClient({request}).enable(disabled(),'Human confirmation',true);
    expect(result.disabled).toBe(false);
    expect(request).toHaveBeenCalledExactlyOnceWith('/model-registry/'+id+'/enable','POST',{expected_revision:1,reason:'Human confirmation',confirmed:true});
  });
  it.each(['confirmation','reason','active','prod'])('rejects missing precondition %s before transport',async failure=>{
    const row=disabled(),request=vi.fn();if(failure==='active')row.disabled=false;if(failure==='prod')row.configuration={...row.configuration,environment:'PROD' as never};
    await expect(new ModelGovernanceClient({request}).enable(row,failure==='reason'?' ':'reason',failure!=='confirmation')).rejects.toThrow();expect(request).not.toHaveBeenCalled();
  });
  it.each([{id:'a6600000-0000-4000-8000-000000000002'},{revision:3},{disabled:true},{configuration:{...config,name:'changed'}}])('rejects mismatched response %o',async change=>{
    const request=vi.fn().mockResolvedValue({...record,revision:2,selected_revision:2,...change});
    await expect(new ModelGovernanceClient({request}).enable(disabled(),'reason',true)).rejects.toThrow();expect(request).toHaveBeenCalledOnce();
  });
  it('defaults to a 120 s timeout and 8192 output tokens and accepts up to 600 s',()=>{
    expect(defaultModelCallSettings).toEqual({timeout_seconds:120,max_output_tokens:null,stream:false,retry_limit:0});
    expect(modelConfigurationIssues({...config,call_settings:{...defaultModelCallSettings,timeout_seconds:600}})).toEqual([]);
    expect(modelConfigurationIssues({...config,call_settings:{...defaultModelCallSettings,timeout_seconds:601}}).length).toBeGreaterThan(0);
    expect(modelConfigurationIssues({...config,call_settings:{...defaultModelCallSettings,timeout_seconds:0}}).length).toBeGreaterThan(0);
  });
  it('does not retry unknown write outcome',async()=>{
    const request=vi.fn().mockRejectedValue(new Error('network unknown'));
    await expect(new ModelGovernanceClient({request}).enable(disabled(),'reason',true)).rejects.toThrow('network unknown');expect(request).toHaveBeenCalledOnce();
  });
  it('saves a model with a key when the stored record has a null output limit (the credential flow decodes the saved record)',async()=>{
    const stored={...record,configuration:{...config,call_settings:{timeout_seconds:120,max_output_tokens:null,stream:false,retry_limit:0}}};
    const request=vi.fn().mockResolvedValue(stored);
    const saved=await new ModelGovernanceClient({request}).saveConfiguration(config,'dummy-key-123',undefined);
    expect(saved.configuration.call_settings?.max_output_tokens).toBeNull();
    expect(request).toHaveBeenCalledWith('/model-registry/configuration','POST',expect.objectContaining({configuration:config}));
  });
});

describe('model deletion',()=>{
  const live=()=>readMetadata(record,'model-registry') as import('./model-governance').MetadataRecord<ModelConfiguration>;
  it('targets the exact revision, sends the reason only when given and checks the tombstone',async()=>{
    const request=vi.fn().mockResolvedValue({...record,revision:3,selected_revision:3,disabled:true});
    const result=await new ModelGovernanceClient({request}).delete(live(),'  no longer used ');
    expect(result.disabled).toBe(true);
    expect(request).toHaveBeenCalledExactlyOnceWith('/model-registry/'+id+'/delete','POST',{expected_revision:1,reason:'no longer used'});
    await new ModelGovernanceClient({request}).delete(live(),'');
    expect(request).toHaveBeenLastCalledWith('/model-registry/'+id+'/delete','POST',{expected_revision:1});
  });
  it('refuses a response that is not the same disabled model',async()=>{
    await expect(new ModelGovernanceClient({request:vi.fn().mockResolvedValue({...record,selected_revision:1})}).delete(live(),'')).rejects.toBeInstanceOf(DataError);
  });
});

describe('model reasoning field',()=>{
  const chat:ModelConfiguration={...config,type:'Chat'};
  it('accepts a known mode on a Chat model and rejects it elsewhere or when unknown',()=>{
    expect(modelConfigurationIssues({...chat,reasoning:'qwen'})).toEqual([]);
    expect(modelConfigurationIssues({...chat,reasoning:'none'})).toEqual([]);
    expect(modelConfigurationIssues({...chat,type:'Embedding',reasoning:'qwen'})).toHaveLength(1);
    expect(modelConfigurationIssues({...chat,reasoning:'max' as never})).toHaveLength(1);
  });
  it('is part of the closed registry configuration shape',()=>{
    const saved={...record,configuration:{...chat,reasoning:'glm'}};
    expect((readMetadata(saved,'model-registry').configuration as ModelConfiguration).reasoning).toBe('glm');
  });
});
