import {describe,it,expect,vi} from 'vitest';
import {MemoryAccessToken} from './access';
import {HttpResponseError} from './contracts';
import {KnowledgeExecutionClient,type KnowledgeOffer} from './knowledge-execution';

const asset='11111111-1111-4111-8111-111111111111',actor='22222222-2222-4222-8222-222222222222',generation='33333333-3333-4333-8333-333333333333',budgetId='44444444-4444-4444-8444-444444444444',commandId='55555555-5555-4555-8555-555555555555',publicationId='66666666-6666-4666-8666-666666666666';
const human={subject_type:'human',subject_id:actor},hash='a'.repeat(64),date='2026-11-04T00:00:00Z';
const limits={max_requests:10,max_input_bytes:10000,max_tokens:10000,max_cost_minor:10,request_max_tokens:1000};
const offer:KnowledgeOffer={digest:hash,offer:{asset_id:asset,generation_id:generation,source_revision:2,source_digest:hash,configuration_digest:hash,execution_binding_digest:hash,kind:'process',model_name:'synthetic embedding',currency:'CNY',ceiling:limits,max_lifetime_seconds:2678400}};
const quote={file_id:asset,source_sha256:hash,text_sha256:hash,quote:'原文',start:0,end:6,original_bytes:true,extraction_profile:'platform-document-text/1;pypdf=6.21.4',mapping_profile:'whitespace-only/1',engine_text_sha256:hash,locations:[{kind:'original',number:1,start:0,end:6}]};
const report={command_id:commandId,generation_id:generation,source_digest:hash,configuration_digest:hash,dataset_id:'dataset',dataset_readback_sha256:hash,sources:[{file_id:asset,source_sha256:hash,text_sha256:hash,document_id:'document',chunk_ids:['chunk'],citations:[quote],readback_sha256:[hash]}]};
const command=(key:string,result:unknown=null,status='queued',kind='process')=>({command:{id:commandId,actor_id:actor,asset_id:asset,source_revision:2,generation_id:generation,source_digest:hash,configuration_digest:hash,budget_id:budgetId,kind,publication_id:kind==='retrieve'?publicationId:null,query:kind==='retrieve'?'谁处理？':null,limit:5,idempotency_key:key,created_at:date},state:{command_id:commandId,revision:1,status,diagnostic_code:null,result,created_at:date}});
const storage=()=>{const values=new Map<string,string>();return {getItem:(key:string)=>values.get(key)??null,setItem:(key:string,value:string)=>{values.set(key,value);},values};};

describe('normal knowledge receipts',()=>{
 it('preserves an unknown command through reload, GET-only recovery, and restores its accepted identity',async()=>{
  const saved=storage(),request=vi.fn().mockResolvedValueOnce(human).mockRejectedValueOnce(new TypeError('lost'));
  const client=new KnowledgeExecutionClient({request},new MemoryAccessToken(),saved);
  await expect(client.start(asset,generation,budgetId,'process')).rejects.toThrow('lost');
  const pending=client.pending()!;expect(pending.body.budget_id).toBe(budgetId);expect(pending.operation).toBe('command');
  await expect(client.start(asset,generation,budgetId,'process')).rejects.toThrow('核实');
  const reloaded=new KnowledgeExecutionClient({request},new MemoryAccessToken(),saved),retained=command(pending.key);
  request.mockResolvedValueOnce(human).mockResolvedValueOnce(retained);
  expect(await reloaded.recover()).toEqual({operation:'command',value:retained});expect(reloaded.pending()).toBeNull();
  request.mockResolvedValueOnce(human).mockResolvedValueOnce(retained);expect(await reloaded.restore(asset,generation,'process')).toEqual(retained);
  expect(request.mock.calls.filter(c=>c[1]==='POST')).toHaveLength(1);
 });
 it.each(['404','actor','generation','query','command-state'])('keeps unknown lock on %s recovery mismatch',async failure=>{
  const saved=storage(),request=vi.fn().mockResolvedValueOnce(human).mockRejectedValueOnce(new TypeError('lost')),client=new KnowledgeExecutionClient({request},new MemoryAccessToken(),saved);
  await expect(client.start(asset,generation,budgetId,'process')).rejects.toThrow();const pending=client.pending()!;
  request.mockResolvedValueOnce(failure==='actor'?{...human,subject_id:asset}:human);
  if(failure==='404')request.mockRejectedValueOnce(new HttpResponseError(404,'not_found','未找到'));
  else {const value=command(pending.key);if(failure==='generation')value.command.generation_id=asset;if(failure==='query')value.command.query='另一个问题';if(failure==='command-state')value.state.command_id=asset;request.mockResolvedValueOnce(value);}
  await expect(client.recover()).rejects.toThrow();expect(client.pending()?.key).toBe(pending.key);expect(request.mock.calls.filter(c=>c[1]==='POST')).toHaveLength(1);
 });
 it('confirms exact limits and restores an expired original budget without renewing expiry',async()=>{
  const saved=storage(),request=vi.fn().mockResolvedValueOnce(human).mockRejectedValueOnce(new Error('lost')),client=new KnowledgeExecutionClient({request},new MemoryAccessToken(),saved);
  await expect(client.confirm(offer,limits)).rejects.toThrow('lost');const p=client.pending()!;
  const budget={id:budgetId,asset_id:asset,generation_id:generation,kind:'process',audience:'owner',owned:true,idempotency_key:p.key,limit:limits,usage:{requests:0,input_bytes:0,tokens:0,cost_minor:0},currency:'CNY',expires_at:p.body.expires_at,expired:true};
  request.mockResolvedValueOnce(human).mockResolvedValueOnce(budget);expect(await client.recover()).toEqual({operation:'budget',value:budget});expect(request.mock.calls.filter(c=>c[1]==='POST')).toHaveLength(1);
 });
 it('rejects an increased budget without sending any request',async()=>{
  const request=vi.fn(),client=new KnowledgeExecutionClient({request},new MemoryAccessToken(),storage());
  await expect(client.confirm(offer,{...limits,max_requests:11})).rejects.toThrow('上限');expect(request).not.toHaveBeenCalled();
 });
 it('never posts without durable receipt storage',async()=>{
  const request=vi.fn().mockResolvedValueOnce(human),client=new KnowledgeExecutionClient({request});
  await expect(client.start(asset,generation,budgetId,'process')).rejects.toThrow('无法保存');expect(request.mock.calls.filter(c=>c[1]==='POST')).toHaveLength(0);
 });
 it('retains original publication and accepts recovery only for the same report',async()=>{
  const saved=storage(),request=vi.fn().mockResolvedValueOnce(human).mockRejectedValueOnce(new Error('lost')),client=new KnowledgeExecutionClient({request},new MemoryAccessToken(),saved);
  await expect(client.publish(asset,2,report as Parameters<typeof client.publish>[2],hash)).rejects.toThrow();const p=client.pending()!;
  const publication={id:publicationId,asset_id:asset,generation_id:generation,source_revision:2,command_id:commandId,report_digest:'b'.repeat(64),actor_id:actor,idempotency_key:p.key,created_at:date};
  request.mockResolvedValueOnce(human).mockResolvedValueOnce(publication);await expect(client.recover()).rejects.toThrow();expect(client.pending()).not.toBeNull();
  request.mockResolvedValueOnce(human).mockResolvedValueOnce({...publication,report_digest:hash});expect((await client.recover())?.operation).toBe('publication');expect(client.pending()).toBeNull();
 });
 it('reads a completed no-hit and attributed original quotes as separate successful results',async()=>{
  const empty={command_id:commandId,publication_id:publicationId,generation_id:generation,query:'谁处理？',response_sha256:hash,hits:[]};
  const request=vi.fn().mockResolvedValueOnce(command(commandId,report,'completed')).mockResolvedValueOnce(command(commandId,empty,'completed','retrieve')).mockResolvedValueOnce(command(commandId,{...empty,hits:[{chunk_id:'chunk',citation:{...quote,end:7}}]},'completed','retrieve'));
  const client=new KnowledgeExecutionClient({request});expect((await client.command(asset,commandId)).state.result).toEqual(report);expect((await client.command(asset,commandId)).state.result).toEqual(empty);await expect(client.command(asset,commandId)).rejects.toThrow('无法核实');
 });
 it('clears only a definite rejected initial write, while 404 recovery remains locked',async()=>{
  const request=vi.fn().mockResolvedValueOnce(human).mockRejectedValueOnce(new HttpResponseError(409,'conflict','版本已变化')),client=new KnowledgeExecutionClient({request},new MemoryAccessToken(),storage());await expect(client.start(asset,generation,budgetId,'process')).rejects.toThrow('版本');expect(client.pending()).toBeNull();
 });
 it('discards a changed session response and preserves its original pending request',async()=>{
  const token=new MemoryAccessToken(),saved=storage();let finish!:(value:unknown)=>void;
  const request=vi.fn().mockResolvedValueOnce(human).mockImplementationOnce(()=>new Promise(resolve=>{finish=resolve;}));const client=new KnowledgeExecutionClient({request},token,saved),started=client.start(asset,generation,budgetId,'process');await vi.waitFor(()=>expect(client.pending()).not.toBeNull());const key=client.pending()!.key;token.accept('next-session',60);finish(command(key));await expect(started).rejects.toThrow('会话');expect(client.pending()?.key).toBe(key);
 });
});

it('accepts the budget the platform assigns when the request names none', async () => {
  const assigned = '99999999-9999-4999-8999-999999999999', id = '55555555-5555-4555-8555-555555555555';
  const request = vi.fn(async (path: string, _method?: string, body?: Record<string, unknown>) => {
    if (!path.endsWith('/commands')) return human;
    return { command: { id, actor_id: actor, asset_id: asset, source_revision: 2, generation_id: generation, source_digest: hash, configuration_digest: hash, budget_id: assigned, kind: 'process', engine_id: '66666666-6666-4666-8666-666666666666', publication_id: null, query: null, limit: 5, idempotency_key: body?.idempotency_key, trace_id: '77777777-7777-4777-8777-777777777777', created_at: date }, state: { command_id: id, revision: 1, status: 'queued', diagnostic_code: null, result: null, created_at: date } };
  });
  const client = new KnowledgeExecutionClient({ request }, new MemoryAccessToken(), storage());
  const receipt = await client.start(asset, generation, undefined, 'process');
  expect(receipt.command.budget_id).toBe(assigned);
  expect(client.pending()).toBeNull();
});
