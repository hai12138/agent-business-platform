/** Isolated synthetic transport. Never reaches the platform, engine or provider. */
import {useState} from 'react';
import {createRoot} from 'react-dom/client';
import {accessToken} from '../src/data/access';
import {HttpResponseError} from '../src/data/contracts';
import {ContentLiveV2Client,type ReceiptV2,type PublicationV2,type OperationV2} from '../src/data/content-live-v2';
import {ContentPublicationReview} from '../src/features/ContentPublicationReview';
import {Alert,Button,Checkbox,Field,Select} from '../src/ui/components';
import {actor,asset,generation,id,caps,report,mappedReport,receipt,budgetOffer,processBudgetOffer} from './fixtures/content-v2';
import '../src/styles.css';
import '../src/ui/foundation.css';
import '../src/ui/motion.css';
import '../src/ui/workspaces.css';
import '../src/features/resources.css';
interface Fixture {commands:number;reads:number;offers:number;mode:string;receipts:Record<string,ReceiptV2>;publication:PublicationV2|null;processingState?:'queued'|'pending_verification'|'complete'}
const storageKey='abp.fixture.content-live.v2';
const saved=sessionStorage.getItem(storageKey),fixture:Fixture=saved?JSON.parse(saved):{commands:0,reads:0,offers:0,mode:'unavailable',receipts:{},publication:null};
let notify=()=>{};
function save(){sessionStorage.setItem(storageKey,JSON.stringify(fixture));notify();}
window.fetch=async()=>{throw new Error('Synthetic fixture forbids network');};
const base='/knowledge-assets/'+asset+'/live-v2';
const service=new ContentLiveV2Client({request:async(path,method='GET',body)=>{
 if(path==='/access/session')return {subject_id:actor,subject_type:'human'};
 if(fixture.mode==='denied')throw new HttpResponseError(403,'permission','当前人员无权读取');
 if(path===base+'/capabilities'){const state=fixture.processingState??'complete',available=fixture.mode!=='unavailable',complete=state==='complete';return {...caps,processing_state:state,process_allowed:available&&state==='queued',verify_process_allowed:available&&state==='pending_verification',retrieve_allowed:available&&complete,publish_allowed:available&&complete,prepare_publication_allowed:available&&complete,blockers:!available?['live_qualification_unavailable']:complete?[]:['live_completion_unavailable'],current_publication:fixture.publication,...(fixture.mode==='waiver'?{security_acceptance:{environment:'TEST',disposition:'accepted_test_only',finding_status:'OPEN',open_findings:68,decision_digest:'a'.repeat(64),scan_digest:'b'.repeat(64),waived_checks:['no_unresolved_security_gate','engine_only_broker','no_secret_or_input_logs','incarnation_isolated']}}:{})};}
 if(path===base+'/publication-requirements?limit=50&offset=0')return {schema_version:'content-live/2',items:[{business_id:report.business_id,business_name:report.business_name,business_revision:report.business_revision,requirements:report.requirements}],next_offset:null};
 if(path===base+'/budget-offer'&&method==='POST'){const input=body as {query:string;idempotency_key:string};fixture.offers++;save();return budgetOffer(input.idempotency_key,input.query);}
 if(path===base+'/process-budget-offer'&&method==='POST'){const input=body as {idempotency_key:string};fixture.offers++;save();return processBudgetOffer(input.idempotency_key);}
 if(path===base+'/commands'&&method==='POST'){
  const input=body as {operation:OperationV2;idempotency_key:string};fixture.commands++;
  const reportValue=fixture.mode==='mapped'?mappedReport:report;
  const publication:PublicationV2={id:id(30),asset_id:asset,generation_id:generation,source_revision:3,source_digest:reportValue.source_digest,report_id:reportValue.id,report_digest:reportValue.digest};
  const result:ReceiptV2['result']=input.operation==='process'?{processing:{generation_id:generation,processing_state:'pending_verification',completion_id:null}}:input.operation==='verify_process'?{processing:{generation_id:generation,processing_state:'complete',completion_id:id(31)}}:input.operation==='prepare_publication'?{report:reportValue}:input.operation==='publish'?{publication}:{retrieval:{generation_id:generation,passages:[{reference:'f'.repeat(64),source_id:report.quotes[0].source_id,file_id:report.quotes[0].file_id,sha256:report.quotes[0].sha256,text:report.quotes[0].text,provenance:'engine_extracted_unverified'}],published:false,runtime_eligible:false}};
  const completed=receipt({actor,asset,generation,key:input.idempotency_key,operation:input.operation},'completed',result);fixture.receipts[input.idempotency_key]=completed;if(input.operation==='publish')fixture.publication=publication;if(input.operation==='process')fixture.processingState='pending_verification';if(input.operation==='verify_process')fixture.processingState='complete';save();
  if(fixture.mode==='lost'||fixture.mode==='missing')throw new TypeError('synthetic lost response');return {...completed,status:'accepted',result:null};
 }
 if(path.startsWith(base+'/command-receipts/')){fixture.reads++;save();if(fixture.mode==='missing')throw new HttpResponseError(404,'not_found','服务请求失败（404）');const result=fixture.receipts[path.split('/').at(-1)!];if(!result)throw new HttpResponseError(404,'not_found','服务请求失败（404）');return result;}
 throw new Error('Unexpected synthetic route');
}},accessToken,sessionStorage);
accessToken.accept('synthetic-v2-fixture-only',3600);
function FixtureApp(){
 const [,update]=useState(0);notify=()=>update(value=>value+1);const [mount,setMount]=useState(0),[open,setOpen]=useState(true),[disabled,setDisabled]=useState(false),[historical,setHistorical]=useState(false);
 return <main style={{padding:'clamp(12px,3vw,32px)',maxWidth:1000,margin:'auto'}}><h1>设备报修知识 · 报告与预算确认</h1>
  <Alert tone="amber" title="独立合成验收夹具">所有结果均为合成数据；真实 API、RAGFlow、模型调用和费用均为 0。此页不证明引擎准入。</Alert>
  <div className="resource-note stack spaced"><Field label="合成情景"><Select value={fixture.mode} onChange={event=>{fixture.mode=event.target.value;if(fixture.mode==='processing')fixture.processingState='queued';if(fixture.mode==='waiver')fixture.processingState='complete';save();setMount(value=>value+1);}}><option value="unavailable">准入证据缺失</option><option value="processing">待处理来源</option><option value="normal">已具备合成条件</option><option value="mapped">有界 Markdown 映射（合成）</option><option value="waiver">TEST 安全豁免（合成）</option><option value="lost">提交成功后丢失响应</option><option value="missing">提交后回执返回 404</option><option value="denied">读取权限被撤销</option></Select></Field>
   <p>业务命令 POST：<strong data-testid="command-count">{fixture.commands}</strong> · 回执 GET：<strong data-testid="receipt-count">{fixture.reads}</strong> · 预算只读：<strong data-testid="offer-count">{fixture.offers}</strong></p>
   <Checkbox label="合成知识已禁用" checked={disabled} onChange={event=>setDisabled(event.target.checked)}/><Checkbox label="查看合成历史修订" checked={historical} onChange={event=>setHistorical(event.target.checked)}/>
   <Button variant="secondary" onClick={()=>setOpen(value=>!value)}>{open?'关闭再打开组件':'重新打开组件'}</Button>
  </div>
  {open&&<ContentPublicationReview key={mount} assetId={asset} revision={3} disabled={disabled} historical={historical} service={service}/>}
 </main>;
}
createRoot(document.getElementById('root')!).render(<FixtureApp/>);
