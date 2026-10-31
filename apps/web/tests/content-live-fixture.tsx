/** Synthetic UI/transport faults only. No real API, provider, engine or credential fallback. */
import {useState} from 'react';
import {createRoot} from 'react-dom/client';
import {accessToken} from '../src/data/access';
import {ContentLiveClient,type LiveReceipt,type LivePublication} from '../src/data/content-live';
import {HttpResponseError} from '../src/data/contracts';
import {ContentLiveActions} from '../src/features/ContentLiveActions';
import {Alert,Button,Field,Select} from '../src/ui/components';
import '../src/styles.css';
import '../src/ui/foundation.css';
import '../src/ui/motion.css';
import '../src/ui/workspaces.css';
import '../src/features/resources.css';
const id=(n:number)=>'a8930000-0000-4000-8000-'+String(n).padStart(12,'0');
const asset=id(1),generation=id(2),actor=id(3),fixtureKey='abp.fixture.content-live.v1';
interface Fixture {posts:number;reads:number;mode:string;receipt:LiveReceipt|null;publication:LivePublication|null}
function load():Fixture{const raw=sessionStorage.getItem(fixtureKey);return raw?JSON.parse(raw):{posts:0,reads:0,mode:'unavailable',receipt:null,publication:null};}
const fixture=load();
let notify=()=>{};
function save(){sessionStorage.setItem(fixtureKey,JSON.stringify(fixture));notify();}
const publication:LivePublication={id:id(4),asset_id:asset,generation_id:generation,source_revision:3,source_digest:'a'.repeat(64)};
const result=(operation:'retrieve'|'publish')=>operation==='publish'?{publication}:{retrieval:{generation_id:generation,passages:[{reference:'b'.repeat(64),source_id:id(5),file_id:id(6),sha256:'c'.repeat(64),text:'报修单提交后由调度人员处理。设备管理员认领处理工单后，填写处理结果并完成工单。',provenance:'engine_extracted_unverified' as const}],published:false as const,runtime_eligible:false as const}};
window.fetch=async()=>{throw new Error('Synthetic fixture forbids network requests');};
const service=new ContentLiveClient({request:async(path,method='GET',body)=>{
 if(path==='/access/session')return {subject_id:actor,subject_type:'human'};
 if(path==='/knowledge-assets/'+asset+'/live-capabilities'){
  if(fixture.mode==='denied')throw new HttpResponseError(403,'permission','当前人员无权读取');
  return {schema_version:'content-live/1',asset_id:asset,environment:'TEST',generation_id:generation,source_revision:3,processing_state:'complete',retrieve_allowed:fixture.mode!=='unavailable',publish_allowed:fixture.mode!=='unavailable',blockers:fixture.mode==='unavailable'?['live_qualification_unavailable']:[],current_publication:fixture.publication};
 }
 if(path==='/knowledge-assets/'+asset+'/live-commands'&&method==='POST'){
  const command=body as {operation:'retrieve'|'publish';idempotency_key:string};fixture.posts++;
  fixture.receipt={schema_version:'content-live/1',id:id(7),asset_id:asset,generation_id:generation,operation:command.operation,idempotency_key:command.idempotency_key,status:'completed',diagnostic_code:null,result:result(command.operation)};
  if(command.operation==='publish')fixture.publication=publication;
  save();if(fixture.mode==='lost'||fixture.mode==='missing')throw new TypeError('synthetic response lost');
  return {...fixture.receipt,status:'accepted',result:null};
 }
 if(fixture.receipt&&path==='/knowledge-assets/'+asset+'/live-command-receipts/'+fixture.receipt.idempotency_key){
  fixture.reads++;save();if(fixture.mode==='missing')throw new HttpResponseError(404,'not_found','服务请求失败（404）');
  if(fixture.mode==='denied')throw new HttpResponseError(403,'permission','当前人员无权读取');
  return fixture.receipt;
 }
 throw new Error('Unexpected synthetic route');
}},accessToken,sessionStorage);
accessToken.accept('synthetic-content-live-only',3600);
function FixtureApp(){
 const [,update]=useState(0);notify=()=>update(value=>value+1);
 const [mount,setMount]=useState(0),[open,setOpen]=useState(true);
 return <main style={{padding:'clamp(12px,3vw,32px)',maxWidth:1000,margin:'auto'}}>
  <h1>设备报修知识 · 检索与发布</h1><Alert tone="amber" title="独立合成验收夹具">所有结果均为合成数据。实际 API、RAGFlow 与模型调用均为 0；此页面不证明引擎准入。</Alert>
  <div className="resource-note stack spaced"><Field label="合成情景"><Select value={fixture.mode} onChange={event=>{fixture.mode=event.target.value;save();setMount(value=>value+1);}}><option value="unavailable">准入证据缺失</option><option value="normal">已具备合成条件</option><option value="lost">提交成功后丢失响应</option><option value="missing">提交后回执返回 404</option><option value="denied">读取权限被撤销</option></Select></Field><p>命令 POST：<strong data-testid="post-count">{fixture.posts}</strong> · 回执 GET：<strong data-testid="receipt-count">{fixture.reads}</strong></p><Button variant="secondary" onClick={()=>setOpen(value=>!value)}>{open?'关闭再打开组件':'重新打开组件'}</Button></div>
  {open&&<ContentLiveActions key={mount} assetId={asset} revision={3} service={service}/>}
 </main>;
}
createRoot(document.getElementById('root')!).render(<FixtureApp/>);
