import {expect,it,vi} from 'vitest';
import {MemoryAccessToken} from './access';
import {HttpResponseError} from './contracts';
import {IntegrationRepository} from './integration-api';
import {IntegrationRecovery} from './integration-recovery';

const id=(n:number)=>'c4400000-0000-4000-8000-'+String(n).padStart(12,'0');
const capability=id(2)+'@3',source=id(2),requestId=id(3);
const binding={id:id(4),sourceId:source,revision:2,relation:'public.inventory',columns:['id'],enabled:true};
function setup(){
 const values=new Map<string,string>(),storage={getItem:(key:string)=>values.get(key)??null,setItem:(key:string,value:string)=>{values.set(key,value);}};
 const session=vi.fn(async()=>({subject_id:id(1),subject_type:'human' as const,policy_version:1})),token=new MemoryAccessToken();
 const request=vi.fn<(path:string,method?:string,body?:unknown)=>Promise<unknown>>();
 return {storage,values,session,token,request,api:new IntegrationRepository({request}),client:new IntegrationRecovery(storage,session,token)};
}
function testReceipt(){return {id:id(5),request_id:requestId,revision:3,capability:{capability_id:id(2),version:3},state:'passed',output:{id:'verified'},updated_at:'2026-11-05T08:00:00Z'};}
function discoveryReceipt(){return {id:id(5),request_id:requestId,binding:{source_id:source,binding_id:binding.id,revision:2},state:'completed',result_id:id(6)};}
it.each(['test','discovery'] as const)('keeps %s reference across close/reload, reads only, and requires explicit settlement',async kind=>{
 const f=setup(),p=kind==='test'?await f.client.remember(kind,capability,requestId):await f.client.remember(kind,source,requestId,binding);
 const reopened=new IntegrationRecovery(f.storage,f.session,f.token);
 expect(reopened.pending(kind,p.target)).toEqual(p);
 f.request.mockResolvedValueOnce(kind==='test'?testReceipt():discoveryReceipt());
 expect((await reopened.recover(p,f.api)).id).toBe(id(5));
 expect(f.request.mock.calls).toEqual([[kind==='test'?'/enterprise-capabilities/'+id(2)+'/versions/3/test-requests/'+requestId:'/data-sources/'+source+'/discovery/requests/'+requestId]]);
 expect(reopened.pending(kind,p.target)).toEqual(p);
 reopened.clear(p);expect(reopened.pending(kind,p.target)).toBeNull();
 expect([...f.values.values()].join('')).not.toContain('verified');
});
it.each(['404','actor','request','target','version','session'])('retains uncertain test lock on %s without posting',async mode=>{
 const f=setup(),p=await f.client.remember('test',capability,requestId);
 if(mode==='actor')f.session.mockResolvedValueOnce({subject_id:id(9),subject_type:'human',policy_version:2});
 else if(mode==='404')f.request.mockRejectedValueOnce(new HttpResponseError(404,'not_found','missing'));
 else f.request.mockImplementationOnce(async()=>{const r=testReceipt();if(mode==='request')r.request_id=id(9);if(mode==='target')r.capability.capability_id=id(9);if(mode==='version')r.capability.version=4;if(mode==='session')f.token.clear();return r;});
 await expect(f.client.recover(p,f.api)).rejects.toThrow();
 expect(f.client.pending('test',capability)).toEqual(p);
 expect(f.request.mock.calls.every(row=>!row[1])).toBe(true);
 if(mode==='actor')expect(f.request).not.toHaveBeenCalled();
});
it.each(['binding','source','revision','request'])('rejects mismatched discovery %s',async mode=>{
 const f=setup(),p=await f.client.remember('discovery',source,requestId,binding),r=discoveryReceipt();
 if(mode==='binding')r.binding.binding_id=id(9);if(mode==='source')r.binding.source_id=id(9);if(mode==='revision')r.binding.revision=3;if(mode==='request')r.request_id=id(9);
 f.request.mockResolvedValueOnce(r);await expect(f.client.recover(p,f.api)).rejects.toThrow();expect(f.client.pending('discovery',source)).toEqual(p);
});
it('refuses a second intent and does not persist test input or provider output',async()=>{
 const f=setup(),p=await f.client.remember('test',capability,requestId);
 await expect(f.client.remember('test',capability,id(7))).rejects.toMatchObject({code:'conflict'});
 expect(Object.keys(p).sort()).toEqual(['actor','kind','requestId','target']);
 expect(f.client.pending('test',capability)).toEqual(p);
});
it('refuses storage failure or a changed session before acceptance',async()=>{
 const f=setup();f.storage.setItem=()=>{throw new Error('storage failed');};
 await expect(f.client.remember('test',capability,requestId)).rejects.toThrow('storage failed');
 const g=setup();g.session.mockImplementationOnce(async()=>{g.token.clear();return {subject_id:id(1),subject_type:'human',policy_version:1};});
 await expect(g.client.remember('test',capability,requestId)).rejects.toThrow();expect(g.values.size).toBe(0);
});
