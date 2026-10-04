import {describe,it,expect,vi} from 'vitest';
import {ModelGovernanceClient,readMetadata,type ModelConfiguration} from './model-governance';
const id='a6600000-0000-4000-8000-000000000001';
const config:ModelConfiguration={name:'Draft',provider:'metadata',model_id:'example',endpoint:'https://model.example.test',type:'Chat',location:'cloud',environment:'TEST',credential_reference:null};
const record={id,revision:1,selected_revision:1,configuration:config,disabled:false,verification_status:'unverified',credential_status:'unresolved',verified_capabilities:[],runtime_eligible:false,effective:false,actor_id:id,trace_id:id,reason:'draft',created_at:'2026-10-04T00:00:00Z',updated_at:'2026-10-04T00:00:00Z'};
describe('authoritative metadata boundary',()=>{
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
