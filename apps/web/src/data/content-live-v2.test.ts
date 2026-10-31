import {describe,it,expect,vi} from 'vitest';
import {MemoryAccessToken} from './access';
import {ContentLiveClient} from './content-live';
import {ContentLiveV2Client,LIVE_V2_PENDING_KEY,readCapabilitiesV2,readCoverageReport,readReceiptV2,readBudgetOffer,validateTightening,type PendingV2} from './content-live-v2';
import {actor,asset,generation,key,id,report,caps,pending,receipt,prepare,budgetOffer,processBudgetOffer} from '../../tests/fixtures/content-v2';
function storage(initial:Record<string,string>={}){const values=new Map(Object.entries(initial));return {getItem:(key:string)=>values.get(key)??null,setItem:(key:string,value:string)=>{values.set(key,value);},values};}
function deferred(){let resolve!:(value:unknown)=>void;const promise=new Promise(done=>{resolve=done;});return {promise,resolve};}
const human={subject_id:actor,subject_type:'human'};
describe('source report and exact coverage',()=>{
 it('accepts exact UTF-8 ranges and keeps source text literal',()=>expect(readCoverageReport(report,asset,generation)).toEqual(report));
 it.each([
  {...report,quotes:[{...report.quotes[0],end_byte:1}]}, {...report,quotes:[{...report.quotes[0],start_byte:-1}]},
  {...report,quotes:[report.quotes[0],report.quotes[0]]}, {...report,requirements:[report.requirements[0],report.requirements[0]]},
  {...report,source_revision:0}, {...report,generation_id:id(99)}, {...report,created_at:'not a date'}, {...report,extra:true},
 ])('rejects forged or malformed report %#',value=>expect(()=>readCoverageReport(value,asset,generation)).toThrow());
 it('keeps report preparation distinct from publication and rejects a completion with no evidence',()=>{
  expect(readReceiptV2(receipt(pending,'completed',{report}),pending).result).toEqual({report});
  expect(()=>readReceiptV2(receipt(pending,'completed'),pending)).toThrow();
  expect(()=>readReceiptV2(receipt({...pending,operation:'publish'},'completed',{report}),{...pending,operation:'publish'})).toThrow();
 });
 it.each([{...caps,prepare_publication_allowed:true,generation_id:null},{...caps,processing_state:['complete']},{...caps,blockers:['invented']},{...caps,current_publication:{id:key,asset_id:asset,source_revision:2,generation_id:generation,source_digest:'a'.repeat(64),report_id:key,report_digest:null}}])('rejects invalid v2 capabilities %#',value=>expect(()=>readCapabilitiesV2(value,asset)).toThrow());
});
describe('retained commands and report recovery',()=>{
 it('commits only lookup metadata before one POST, retains a lost-response lock and restores the report using GET after reload',async()=>{
  const saved=storage(),request=vi.fn().mockResolvedValueOnce(human).mockImplementationOnce(async()=>{expect(JSON.parse(saved.getItem(LIVE_V2_PENDING_KEY)!)).toEqual([pending]);throw new TypeError('lost');});
  const first=new ContentLiveV2Client({request},new MemoryAccessToken(),saved);
  await expect(first.submit(asset,generation,prepare,key)).rejects.toThrow('lost');expect(first.pending()).toEqual(pending);
  expect(saved.getItem(LIVE_V2_PENDING_KEY)).not.toContain(report.quotes[0].text);
  request.mockResolvedValueOnce(human).mockResolvedValueOnce(receipt(pending,'completed',{report}));
  const reload=new ContentLiveV2Client({request},new MemoryAccessToken(),saved);expect((await reload.recover())?.result).toEqual({report});expect(reload.pending()).toBe(null);
  request.mockResolvedValueOnce(human).mockResolvedValueOnce(receipt(pending,'completed',{report}));expect(await reload.restoreReport(asset)).toEqual(report);
  expect(request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(1);
  for(const value of saved.values.values())expect(value).not.toContain(report.quotes[0].text);
 });
 it('404 and malformed receipts never unlock the original command',async()=>{
  const saved=storage({[LIVE_V2_PENDING_KEY]:JSON.stringify([pending])}),request=vi.fn().mockResolvedValueOnce(human).mockRejectedValueOnce(new Error('404'));
  const client=new ContentLiveV2Client({request},new MemoryAccessToken(),saved);await expect(client.recover()).rejects.toThrow();expect(client.pending()).toEqual(pending);
  request.mockResolvedValueOnce(human).mockResolvedValueOnce({...receipt(),status:'blocked',diagnostic_code:null});await expect(client.recover()).rejects.toThrow();expect(client.pending()).toEqual(pending);
 });
 it('blocks old and new protocol writes when the other has an unresolved command',async()=>{
  const saved=storage({'abp.content.live.receipts.v1':JSON.stringify([{...pending,operation:'retrieve'}])}),request=vi.fn().mockResolvedValue(human);
  await expect(new ContentLiveV2Client({request},new MemoryAccessToken(),saved).submit(asset,generation,prepare,key)).rejects.toThrow('待核实');
  saved.setItem('abp.content.live.receipts.v1','[]');saved.setItem(LIVE_V2_PENDING_KEY,JSON.stringify([pending]));
  await expect(new ContentLiveClient({request},new MemoryAccessToken(),saved).submit(asset,generation,{operation:'retrieve',query:'query',limit:1},key)).rejects.toThrow('待核实');
  expect(request.mock.calls.some(call=>call[1]==='POST')).toBe(false);
 });
 it('rejects duplicate synchronous writes before actor lookup completes',async()=>{
  const lookup=deferred(),request=vi.fn().mockReturnValueOnce(lookup.promise).mockResolvedValueOnce(receipt());
  const client=new ContentLiveV2Client({request},new MemoryAccessToken(),storage()),first=client.submit(asset,generation,prepare,key);
  await expect(client.submit(asset,generation,prepare,id(50))).rejects.toThrow('仍在提交');lookup.resolve(human);await first;expect(request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(1);
 });
 it('a replacement Human neither reads nor unlocks the first Human report',async()=>{
  const saved=storage({'abp.content.live.report-receipts.v2':JSON.stringify(pending)}),request=vi.fn().mockResolvedValue({subject_id:id(80),subject_type:'human'});
  expect(await new ContentLiveV2Client({request},new MemoryAccessToken(),saved).restoreReport(asset)).toBe(null);expect(request).toHaveBeenCalledOnce();
 });
 it('requires true per-requirement confirmation and unique source references before POST',async()=>{
  const request=vi.fn(),client=new ContentLiveV2Client({request},new MemoryAccessToken(),storage());
  for(const confirmations of [[],[{requirement_id:report.requirements[0].id,quote_ids:[],confirmed:true}],[{requirement_id:report.requirements[0].id,quote_ids:[report.quotes[0].id],confirmed:false}]])await expect(client.submit(asset,generation,{operation:'publish',expected_revision:3,report_id:report.id,report_digest:report.digest,confirmations} as Parameters<typeof client.submit>[2],key)).rejects.toThrow();
  expect(request).not.toHaveBeenCalled();
 });
});
describe('exact owner budget consent',()=>{
 it('reads a budget offer without executing a command and requires a separate explicit invocation',async()=>{
  const offered=budgetOffer(),p:PendingV2={...pending,operation:'retrieve'},request=vi.fn().mockResolvedValueOnce(human).mockResolvedValueOnce(offered).mockResolvedValueOnce(human).mockResolvedValueOnce(receipt(p));
  const client=new ContentLiveV2Client({request},new MemoryAccessToken(),storage());await client.budgetOffer(asset,generation,offered.offer.query,5,key);
  expect(request.mock.calls.some(call=>String(call[0]).endsWith('/commands'))).toBe(false);
  await client.retrieve(offered.offer_digest,{...offered.offer.bounds,max_tokens:300,request_max_tokens:300});
  expect(request.mock.calls.filter(call=>String(call[0]).endsWith('/commands'))).toHaveLength(1);
 });
 it('rejects actor, query, destination, currency and generation substitution in budget evidence',()=>{
  const offered=budgetOffer(),context={actor,asset,generation,key,query:offered.offer.query};
  for(const change of [{actor_id:id(22)},{query:'other'},{generation_id:id(23)},{currency:['CNY']},{destinations:[offered.offer.destinations[0],offered.offer.destinations[0]]}])expect(()=>readBudgetOffer({...offered,offer:{...offered.offer,...change}},context)).toThrow();
 });
 it('forbids every ceiling increase, expired consent, and same-Human stale-credential confirmation',async()=>{
  const offered=budgetOffer();for(const name of ['max_requests','max_input_bytes','max_tokens','max_cost_minor','request_max_tokens'] as const)expect(()=>validateTightening({...offered.offer.bounds,[name]:offered.offer.bounds[name]+1},offered.offer.bounds)).toThrow();
  expect(()=>validateTightening({...offered.offer.bounds,expires_at:'2000-01-01T00:00:00Z'},offered.offer.bounds)).toThrow();
  const token=new MemoryAccessToken(),request=vi.fn().mockResolvedValueOnce(human).mockResolvedValueOnce(offered),client=new ContentLiveV2Client({request},token,storage());await client.budgetOffer(asset,generation,offered.offer.query,5,key);token.accept('different-session',600);await expect(client.retrieve(offered.offer_digest,offered.offer.bounds)).rejects.toThrow('会话');expect(request.mock.calls.filter(call=>String(call[0]).endsWith('/commands'))).toHaveLength(0);
 });
});

describe('explicit source processing and verification',()=>{
 it('requires document-specific consent and preserves a known parse ACK separately from completion',async()=>{
  const offered=processBudgetOffer(),p:PendingV2={...pending,operation:'process'},result={processing:{generation_id:generation,processing_state:'pending_verification' as const,completion_id:null}},request=vi.fn().mockResolvedValueOnce(human).mockResolvedValueOnce(offered).mockResolvedValueOnce(human).mockResolvedValueOnce(receipt(p,'completed',result));
  const client=new ContentLiveV2Client({request},new MemoryAccessToken(),storage());await client.processBudgetOffer(asset,generation,3,key);
  expect(request.mock.calls.some(call=>String(call[0]).endsWith('/commands'))).toBe(false);
  await expect(client.retrieve(offered.offer_digest,offered.offer.bounds)).rejects.toThrow();
  expect((await client.process(offered.offer_digest,offered.offer.bounds)).result).toEqual(result);expect(client.pending()).toBe(null);
  expect(request.mock.calls.filter(call=>String(call[0]).endsWith('/commands'))).toEqual([['/knowledge-assets/'+asset+'/live-v2/commands','POST',{operation:'process',expected_revision:3,budget:{...offered.offer.bounds,offer_digest:offered.offer_digest},generation_id:generation,idempotency_key:key}]]);
 });
 it('rejects query consent for processing and requires a null query on the document offer',async()=>{
  const offered=budgetOffer(),request=vi.fn().mockResolvedValueOnce(human).mockResolvedValueOnce(offered),client=new ContentLiveV2Client({request},new MemoryAccessToken(),storage());await client.budgetOffer(asset,generation,offered.offer.query,5,key);
  await expect(client.process(offered.offer_digest,offered.offer.bounds)).rejects.toThrow();expect(()=>readBudgetOffer(offered,{actor,asset,generation,key,query:null})).toThrow();
 });
 it('requires verification completion evidence and never promotes a parse acknowledgement',()=>{
  const p:PendingV2={...pending,operation:'verify_process'};
  expect(()=>readReceiptV2(receipt(p,'completed',{processing:{generation_id:generation,processing_state:'pending_verification',completion_id:null}}),p)).toThrow();
  expect(()=>readReceiptV2(receipt(p,'completed',{processing:{generation_id:generation,processing_state:'complete',completion_id:null}}),p)).toThrow();
  expect(readReceiptV2(receipt(p,'completed',{processing:{generation_id:generation,processing_state:'complete',completion_id:id(50)}}),p).status).toBe('completed');
  expect(()=>readReceiptV2(receipt({...p,operation:'process'},'completed',{processing:{generation_id:generation,processing_state:'complete',completion_id:id(50)}}),{...p,operation:'process'})).toThrow();
 });
 it('a lost process command survives reload and blocks verification and legacy writes until its original receipt resolves',async()=>{
  const p:PendingV2={...pending,operation:'process'},saved=storage({[LIVE_V2_PENDING_KEY]:JSON.stringify([p])}),request=vi.fn().mockResolvedValue(human),client=new ContentLiveV2Client({request},new MemoryAccessToken(),saved);
  await expect(client.submit(asset,generation,{operation:'verify_process',expected_revision:3},id(51))).rejects.toThrow('待核实');
  await expect(new ContentLiveClient({request},new MemoryAccessToken(),saved).submit(asset,generation,{operation:'retrieve',query:'query',limit:1},id(52))).rejects.toThrow('待核实');
  request.mockResolvedValueOnce(human).mockResolvedValueOnce(receipt(p,'completed',{processing:{generation_id:generation,processing_state:'pending_verification',completion_id:null}}));await client.recover();expect(client.pending()).toBe(null);expect(request.mock.calls.some(call=>call[1]==='POST')).toBe(false);
 });
});
