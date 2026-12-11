import {describe,expect,it,vi} from 'vitest';
import {DataError} from './contracts';
import {ModelApprovalsClient,approvalPurposeLabels,approvalStatusLabels,readModelApproval,readResolvedAddresses,type ModelApproval} from './model-approvals';

const id='25ed537d-1f09-479d-8f40-b37b31d99bab';
const row={
  registry_id:id,registry_revision:10,revision:3,status:'active',protocol:'deepseek-chat/1',
  endpoint:'https://api.deepseek.com/chat/completions',allowed_addresses:['3.173.21.63'],
  resolved_addresses:['3.173.21.63'],currency:'CNY',input_minor_units_per_million:200,
  output_minor_units_per_million:800,
  price_reference:{resource_id:'1e0199d3-976b-46bf-a914-22826062235d',version:'2026-10-16-official'},
  valid_until:'2099-12-31T23:59:59+00:00',purposes:['connection_test','business_analysis'],
  destination_id:'43daed2e-2454-41ee-8611-868e052e9bb4',approved_by:null,approved_at:null,
  reason:'导入原运维批准',revoked:false,
};

describe('readModelApproval',()=>{
  it('parses a full active approval',()=>{
    const approval:ModelApproval=readModelApproval(row);
    expect(approval.status).toBe('active');
    expect(approval.purposes).toEqual(['connection_test','business_analysis']);
    expect(approval.price_reference?.version).toBe('2026-10-16-official');
    expect(approval.allowed_addresses).toEqual(['3.173.21.63']);
  });
  it('reads the blocked reason, treats it as absent otherwise and rejects malformed values',()=>{
    expect(readModelApproval(row).blocked_reason).toBeNull();
    const blocked=readModelApproval({...row,status:'none',blocked_reason:'approval_address_unresolved',blocked_detail:'api.deepseek.com'});
    expect([blocked.blocked_reason,blocked.blocked_detail]).toEqual(['approval_address_unresolved','api.deepseek.com']);
    for(const bad of [{blocked_reason:5},{blocked_reason:'Bad Code!'},{blocked_detail:'x'.repeat(121)},{blocked_detail:7}])expect(()=>readModelApproval({...row,...bad})).toThrow();
  });
  it.each(['none','active','expired','revoked','stale','reapproval_required'])('accepts status %s',(status)=>{
    expect(readModelApproval({...row,status,revision:0,purposes:[]}).status).toBe(status);
  });
  it.each([
    ['missing registry_id',{...row,registry_id:undefined}],
    ['bad status',{...row,status:'pending'}],
    ['non-integer revision',{...row,revision:1.5}],
    ['revoked non-boolean',{...row,revoked:'yes'}],
    ['bad purpose',{...row,purposes:['connection_test','root']}],
    ['bad price_reference',{...row,price_reference:{resource_id:1,version:'x'}}],
    ['bad addresses',{...row,allowed_addresses:'3.173.21.63'}],
  ])('rejects %s',(name,value)=>{
    expect(()=>readModelApproval(value)).toThrow(DataError);
    void name;
  });
  it('rejects non-object payloads',()=>{
    for(const value of [null,[],'x',42])expect(()=>readModelApproval(value)).toThrow(DataError);
  });
});

describe('readResolvedAddresses',()=>{
  it('parses the resolve response',()=>{
    expect(readResolvedAddresses({resolved_addresses:['1.2.3.4','5.6.7.8']})).toEqual(['1.2.3.4','5.6.7.8']);
  });
  it('rejects extra keys and non-string entries',()=>{
    expect(()=>readResolvedAddresses({resolved_addresses:[],extra:1})).toThrow(DataError);
    expect(()=>readResolvedAddresses({resolved_addresses:[1]})).toThrow(DataError);
  });
});

describe('ModelApprovalsClient',()=>{
  const request=vi.fn();
  const client=new ModelApprovalsClient({request});
  it('gets the approval',async()=>{
    request.mockResolvedValueOnce(row);
    const approval=await client.get(id);
    expect(request).toHaveBeenLastCalledWith('/model-registry/'+id+'/approval');
    expect(approval.registry_id).toBe(id);
  });
  it('posts resolve',async()=>{
    request.mockResolvedValueOnce({resolved_addresses:['3.173.21.63']});
    expect(await client.resolve(id)).toEqual(['3.173.21.63']);
    expect(request).toHaveBeenLastCalledWith('/model-registry/'+id+'/approval/resolve','POST',{});
  });
  it('puts the approval input',async()=>{
    request.mockResolvedValueOnce(row);
    const input={expected_revision:3,allowed_addresses:['3.173.21.63'],currency:'CNY',
      input_minor_units_per_million:200,output_minor_units_per_million:800,
      price_reference:{resource_id:'1e0199d3-976b-46bf-a914-22826062235d',version:'v1'},
      valid_until:'2027-01-01T00:00:00Z',purposes:['connection_test','business_analysis'] as const,reason:'r'};
    await client.save(id,{...input,purposes:[...input.purposes]});
    expect(request).toHaveBeenLastCalledWith('/model-registry/'+id+'/approval','PUT',expect.objectContaining({expected_revision:3}));
  });
  it('posts revoke with expected revision and reason',async()=>{
    request.mockResolvedValueOnce({...row,status:'revoked',revoked:true});
    await client.revoke(id,3,'operator request');
    expect(request).toHaveBeenLastCalledWith('/model-registry/'+id+'/approval/revoke','POST',{expected_revision:3,reason:'operator request'});
  });
});

describe('labels',()=>{
  it('covers every status and purpose',()=>{
    for(const status of ['none','active','expired','revoked','stale','reapproval_required'] as const)expect(approvalStatusLabels[status]).toBeTruthy();
    for(const purpose of ['connection_test','business_analysis','agent'] as const)expect(approvalPurposeLabels[purpose]).toBeTruthy();
    expect(approvalStatusLabels.stale).toContain('重新批准');
  });
});
