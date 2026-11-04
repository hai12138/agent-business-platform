import {expect,it,vi} from 'vitest';
import {observationPage,OperationsClient} from './operations-observation';
const id='00000000-0000-4000-8000-000000000001';
const page={items:[{id,source:'command',occurred_at:'2026-11-04T00:00:00Z',actor_id:null,action:'submit',resource_type:'human_task',resource_id:id,outcome:'failed',trace_id:id,business_id:id,instance_id:id,command_id:id,agent_id:null,task_id:id,error_code:'target_human_not_eligible'}],total:10,as_of:'2026-11-04T00:00:01Z',next_cursor:'next',digest:'a'.repeat(64)};
it('retains exact correlation metadata, cursor and server counts',()=>{expect(observationPage(page)).toEqual(page);});
it.each([{total:-1},{as_of:'bad'},{digest:'bad'},{items:[{...page.items[0],task_id:'bad'}]},{items:[{...page.items[0],source:'invented'}]}])('rejects invalid server evidence %j',change=>{expect(()=>observationPage({...page,...change})).toThrow();});
it('encodes filters and exports only the exact displayed query and digest',async()=>{
 const request=vi.fn().mockResolvedValueOnce(page).mockResolvedValueOnce(new Blob(['csv']));const client=new OperationsClient({request});const query={query:'x & y',limit:25};const read=await client.list('runtime',query);
 expect(request.mock.calls[0][0]).toBe('/operations/runtime?query=x+%26+y&limit=25');await client.export('runtime',query,read);
 expect(request.mock.calls[1]).toEqual(['/operations/runtime/export','POST',{query:{...query,as_of:page.as_of},expected_digest:page.digest},'blob']);
});
it('propagates unavailable reads rather than presenting empty records',async()=>{const client=new OperationsClient({request:vi.fn().mockRejectedValue(new Error('503'))});await expect(client.list('audit',{})).rejects.toThrow('503');});
