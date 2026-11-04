import {describe,it,expect,vi} from 'vitest';
import {MemoryAccessToken} from './access';
import {HttpResponseError} from './contracts';
import {ContentLiveClient} from './content-live';
import {ContentLiveV2Client,LIVE_V2_PENDING_KEY,storedV2,readCapabilitiesV2,readCoverageReport,readReceiptV2,readBudgetOffer,validateTightening,type PendingV2} from './content-live-v2';
import {actor,asset,generation,key,id,report,mappedReport,mappedHeading,mappedSource,caps,pending,receipt,prepare,budgetOffer,processBudgetOffer} from '../../tests/fixtures/content-v2';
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


describe('per-source exact and mapped fidelity',()=>{
 it('keeps mapped original quotations literal and distinguishes the named mapping policy',()=>{
  const value=readCoverageReport(mappedReport,asset,generation);
  expect(value).toEqual(mappedReport);expect(value.fidelity[0].kind).toBe('mapped_markdown');
  expect(value.quotes).toHaveLength(1);expect(value.quotes[0].text).toBe(mappedSource);
  expect(value.quotes[0].start_byte).toBe(0);expect(value.quotes[0].end_byte).toBe(116);
  expect(new TextEncoder().encode(value.quotes[0].text)).toHaveLength(116);
 });
 it('accepts a mixed-source report only when each quoted source has its own fidelity entry',()=>{
  const second={...report.quotes[0],id:'6'.repeat(64),source_id:id(61),file_id:id(62)};
  const value={...mappedReport,quotes:[...mappedReport.quotes,second],fidelity:[...mappedReport.fidelity,{source_id:second.source_id,kind:'exact_bytes'}]};
  expect(readCoverageReport(value,asset,generation).fidelity).toHaveLength(2);
  expect(()=>readCoverageReport({...value,fidelity:mappedReport.fidelity},asset,generation)).toThrow();
 });
 it.each([
  undefined,[],[report.fidelity[0],report.fidelity[0]],
  [{source_id:id(99),kind:'exact_bytes'}],[{...report.fidelity[0],policy:'rc2-md-heading-paragraph-map/1'}],
  [{...report.fidelity[0],kind:['exact_bytes']}],[{...report.fidelity[0],kind:'normalized'}],
  [{...mappedReport.fidelity[0],policy:'other'}],[{...mappedReport.fidelity[0],mapping_digest:'broken'}],
  [{...mappedReport.fidelity[0],original_bytes:514,extracted_bytes:512}],
  [{...mappedReport.fidelity[0],original_bytes:116,extracted_bytes:116}],
  [{...mappedReport.fidelity[0],original_bytes:116,extracted_bytes:112}],
  [{...mappedReport.fidelity[0],original_bytes:1,extracted_bytes:0}],
  [{...mappedReport.fidelity[0],original_bytes:NaN}],
  [{...mappedReport.fidelity[0],original_bytes:115.5}],
  [{...mappedReport.fidelity[0],extra:true}],
 ])('rejects absent, ambiguous or malformed fidelity %#',fidelity=>expect(()=>readCoverageReport({...mappedReport,fidelity},asset,generation)).toThrow());
 it('rejects an original quote extending beyond the mapped original byte count',()=>{
  expect(()=>readCoverageReport({...mappedReport,fidelity:[{...mappedReport.fidelity[0],original_bytes:10,extracted_bytes:8}]},asset,generation)).toThrow();
 });
 it('retains the pending receipt lock when a report omits one source fidelity',async()=>{
  const saved=storage({[LIVE_V2_PENDING_KEY]:JSON.stringify([pending])});
  const request=vi.fn().mockResolvedValueOnce(human).mockResolvedValueOnce(receipt(pending,'completed',{report:{...report,fidelity:[]}}));
  const client=new ContentLiveV2Client({request},new MemoryAccessToken(),saved);
  await expect(client.recover()).rejects.toThrow();expect(client.pending()).toEqual(pending);
  expect(request.mock.calls.some(call=>call[1]==='POST')).toBe(false);
 });
});


describe('source identity stays exact across multiple quotations',()=>{
 it.each([{file_id:id(65)},{sha256:'5'.repeat(64)}])('rejects inconsistent identity in one source %#',change=>{
  const valid=partitionedMappedReport();expect(readCoverageReport(valid,asset,generation)).toEqual(valid);
  const quotes=[valid.quotes[0],{...valid.quotes[1],...change}];
  expect(()=>readCoverageReport({...valid,quotes},asset,generation)).toThrow();
 });
 it.each([{file_id:id(65)},{sha256:'5'.repeat(64)}])('keeps the original pending command locked on inconsistent source identity %#',async change=>{
  const saved=storage({[LIVE_V2_PENDING_KEY]:JSON.stringify([pending])});
  const valid=partitionedMappedReport();expect(readCoverageReport(valid,asset,generation)).toEqual(valid);
  const malformed={...valid,quotes:[valid.quotes[0],{...valid.quotes[1],...change}]};
  const request=vi.fn().mockResolvedValueOnce(human).mockResolvedValueOnce(receipt(pending,'completed',{report:malformed}));
  const client=new ContentLiveV2Client({request},new MemoryAccessToken(),saved);
  await expect(client.recover()).rejects.toThrow();expect(client.pending()).toEqual(pending);
  expect(request.mock.calls.some(call=>call[1]==='POST')).toBe(false);
 });
});


function partitionedMappedReport(){
 const heading=mappedHeading+'\n\n',boundary=new TextEncoder().encode(heading).byteLength;
 return {...mappedReport,quotes:[
  {...mappedReport.quotes[0],text:heading,end_byte:boundary},
  {...mappedReport.quotes[0],id:'6'.repeat(64),text:mappedSource.slice(heading.length),start_byte:boundary},
 ]};
}
const partitionDefects=['gap','reordered','truncated','overlap','nonzero_start'] as const;
function malformedPartition(change:typeof partitionDefects[number]){
 const value=partitionedMappedReport(),[heading,paragraph]=value.quotes;
 if(change==='gap'){heading.text=heading.text.slice(0,-1);heading.end_byte-=1;}
 else if(change==='reordered')value.quotes.reverse();
 else if(change==='truncated'){paragraph.text=paragraph.text.slice(0,-1);paragraph.end_byte-=1;}
 else if(change==='overlap'){paragraph.start_byte-=1;paragraph.end_byte-=1;}
 else{heading.start_byte+=1;heading.end_byte+=1;}
 return value;
}
describe('complete ordered original-byte quote partitions',()=>{
 it('accepts a complete multibyte partition without dropping structural separators',()=>{
  const value=partitionedMappedReport();expect(readCoverageReport(value,asset,generation)).toEqual(value);
  expect(value.quotes.map(quote=>quote.text).join('')).toBe(mappedSource);
  expect(value.quotes[0].end_byte).toBe(value.quotes[1].start_byte);expect(value.quotes[1].end_byte).toBe(116);
 });
 it('tracks offsets independently when valid quotes from distinct sources are interleaved',()=>{
  const value=partitionedMappedReport(),second={...report.quotes[0],id:'5'.repeat(64),source_id:id(61),file_id:id(62)};
  const mixed={...value,quotes:[value.quotes[0],second,value.quotes[1]],fidelity:[...value.fidelity,{source_id:second.source_id,kind:'exact_bytes' as const}]};
  expect(readCoverageReport(mixed,asset,generation)).toEqual(mixed);
 });
 it.each(partitionDefects)('rejects a %s original-byte partition',change=>{
  const valid=partitionedMappedReport();expect(readCoverageReport(valid,asset,generation)).toEqual(valid);
  const value=malformedPartition(change);expect(()=>readCoverageReport(value,asset,generation)).toThrow();
  if(change!=='truncated')expect(()=>readCoverageReport({...value,fidelity:[{source_id:value.quotes[0].source_id,kind:'exact_bytes'}]},asset,generation)).toThrow();
 });
 it.each(partitionDefects)('keeps the original pending command locked after a %s report receipt',async change=>{
  const saved=storage({[LIVE_V2_PENDING_KEY]:JSON.stringify([pending])});
  const request=vi.fn().mockResolvedValueOnce(human).mockResolvedValueOnce(receipt(pending,'completed',{report:malformedPartition(change)}));
  const client=new ContentLiveV2Client({request},new MemoryAccessToken(),saved);
  await expect(client.recover()).rejects.toThrow();expect(client.pending()).toEqual(pending);
  expect(JSON.parse(saved.getItem(LIVE_V2_PENDING_KEY)!)).toEqual([pending]);
  request.mockResolvedValue(human);await expect(client.submit(asset,generation,prepare,id(79))).rejects.toThrow();
  expect(client.pending()).toEqual(pending);expect(request.mock.calls.some(call=>call[1]==='POST')).toBe(false);
 });
});


describe('explicit TEST security acceptance display projection',()=>{
 const acceptance={environment:'TEST',disposition:'accepted_test_only',finding_status:'OPEN',open_findings:68,decision_digest:'a'.repeat(64),scan_digest:'b'.repeat(64),waived_checks:['no_unresolved_security_gate','engine_only_broker']};
 it('keeps old capabilities identical and strips the new field before legacy validation',()=>{
  expect(readCapabilitiesV2(caps,asset)).toEqual(caps);expect(Object.hasOwn(readCapabilitiesV2(caps,asset),'security_acceptance')).toBe(false);
  expect(readCapabilitiesV2({...caps,security_acceptance:acceptance},asset)).toEqual({...caps,security_acceptance:acceptance});
 });
 it.each([null,{...acceptance,extra:true},{...acceptance,environment:'PROD'},{...acceptance,finding_status:'CLOSED'},{...acceptance,disposition:'admitted'},{...acceptance,open_findings:0},{...acceptance,open_findings:true},{...acceptance,open_findings:1.5},{...acceptance,open_findings:10001},{...acceptance,decision_digest:'invalid'},{...acceptance,scan_digest:acceptance.decision_digest},{...acceptance,waived_checks:[]},{...acceptance,waived_checks:['unknown']},{...acceptance,waived_checks:['no_unresolved_security_gate','no_unresolved_security_gate']},{...acceptance,waived_checks:['engine_only_broker']}])('rejects an unverified acceptance projection %#',value=>expect(()=>readCapabilitiesV2({...caps,security_acceptance:value},asset)).toThrow());
});

describe('same-key retained verification continuation',()=>{
 const original:PendingV2={...pending,operation:'verify_process',expected_revision:3};
 const caps={schema_version:'content-live/2',asset_id:asset,environment:'TEST',generation_id:generation,source_revision:3,processing_state:'pending_verification',retrieve_allowed:false,publish_allowed:false,process_allowed:false,verify_process_allowed:true,prepare_publication_allowed:false,blockers:[],current_publication:null};
 const setup=()=>{const saved=storage({[LIVE_V2_PENDING_KEY]:JSON.stringify([original])});return {saved,request:vi.fn(),token:new MemoryAccessToken()};};
 it('reads first and continues the original complete body exactly once after explicit 404',async()=>{
  const {saved,request,token}=setup();request.mockResolvedValueOnce(human).mockResolvedValueOnce(caps);
  const client=new ContentLiveV2Client({request},token,saved);await client.capabilities(asset);
  request.mockResolvedValueOnce(human).mockRejectedValueOnce(new HttpResponseError(404,'not_found','missing')).mockResolvedValueOnce(human).mockResolvedValueOnce(caps).mockResolvedValueOnce(receipt(original));
  await client.continueVerification(asset,3);
  expect(request.mock.calls.filter(c=>c[1]==='POST')).toEqual([['/knowledge-assets/'+asset+'/live-v2/commands','POST',{operation:'verify_process',expected_revision:3,generation_id:generation,idempotency_key:key}]]);
  expect(client.pending()).toEqual(original);
 });
 it('returns an existing receipt without sending again',async()=>{
  const {saved,request,token}=setup();request.mockResolvedValueOnce(human).mockResolvedValueOnce(caps);const client=new ContentLiveV2Client({request},token,saved);await client.capabilities(asset);
  request.mockResolvedValueOnce(human).mockResolvedValueOnce(receipt(original));await client.continueVerification(asset,3);expect(request.mock.calls.some(c=>c[1]==='POST')).toBe(false);
 });
 it.each([new TypeError('offline'),new HttpResponseError(403,'permission','denied'),new HttpResponseError(409,'conflict','conflict'),new Error('404')])('keeps the lock for an ambiguous or rejected read',async error=>{
  const {saved,request,token}=setup();request.mockResolvedValueOnce(human).mockResolvedValueOnce(caps);const client=new ContentLiveV2Client({request},token,saved);await client.capabilities(asset);
  request.mockResolvedValueOnce(human).mockRejectedValueOnce(error);await expect(client.continueVerification(asset,3)).rejects.toThrow();expect(client.pending()).toEqual(original);expect(request.mock.calls.some(c=>c[1]==='POST')).toBe(false);
 });
 it.each([{generation_id:id(90)},{source_revision:4},{verify_process_allowed:false}])('refuses changed generation or current conditions',async change=>{
  const {saved,request,token}=setup();request.mockResolvedValueOnce(human).mockResolvedValueOnce(caps);const client=new ContentLiveV2Client({request},token,saved);await client.capabilities(asset);
  request.mockResolvedValueOnce(human).mockRejectedValueOnce(new HttpResponseError(404,'not_found','missing')).mockResolvedValueOnce(human).mockResolvedValueOnce({...caps,...change});await expect(client.continueVerification(asset,3)).rejects.toThrow();expect(client.pending()).toEqual(original);expect(request.mock.calls.some(c=>c[1]==='POST')).toBe(false);
 });
 it('refuses a replacement actor and simultaneous continuation',async()=>{
  const {saved,request,token}=setup();request.mockResolvedValueOnce(human).mockResolvedValueOnce(caps);const client=new ContentLiveV2Client({request},token,saved);await client.capabilities(asset);
  const lookup=deferred();request.mockReturnValueOnce(lookup.promise);const first=client.continueVerification(asset,3);await expect(client.continueVerification(asset,3)).rejects.toThrow('仍在提交');lookup.resolve({subject_id:id(91),subject_type:'human'});await expect(first).rejects.toThrow();expect(request.mock.calls.some(c=>c[1]==='POST')).toBe(false);expect(storedV2(saved)).toEqual([original]);
 });
 it('does not guess a missing legacy request body or allow another operation',async()=>{
  for(const value of [{...pending,operation:'verify_process'},pending]){
   const saved=storage({[LIVE_V2_PENDING_KEY]:JSON.stringify([value])}),request=vi.fn().mockResolvedValueOnce(human).mockResolvedValueOnce(caps),client=new ContentLiveV2Client({request},new MemoryAccessToken(),saved);await client.capabilities(asset);await expect(client.continueVerification(asset,3)).rejects.toThrow('完整原核验');expect(request.mock.calls.some(c=>c[1]==='POST')).toBe(false);
  }
 });
});

it('requests the explicitly selected generation and rejects a different returned generation',async()=>{
 const request=vi.fn().mockResolvedValueOnce(human).mockResolvedValueOnce(caps).mockResolvedValueOnce({...caps,generation_id:id(99)}),client=new ContentLiveV2Client({request},new MemoryAccessToken(),storage());
 expect((await client.capabilities(asset,generation)).generation_id).toBe(generation);
 expect(request.mock.calls[1][0]).toBe('/knowledge-assets/'+asset+'/live-v2/capabilities?generation_id='+generation);
 await expect(client.capabilities(asset,generation)).rejects.toThrow();
});
