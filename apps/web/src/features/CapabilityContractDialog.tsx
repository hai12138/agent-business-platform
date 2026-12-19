import {useEffect,useState} from 'react';
import {access,accessToken} from '../data/access';
import {HttpResponseError,type RecordModel} from '../data/contracts';
import {platform} from '../data/service';
import {Alert,Button,Field,Modal,Select,Textarea} from '../ui/components';
import {resourceError} from './resource-display';

type Pending={actor:string;id:string;revision:number;contract:Record<string,unknown>};
const key=(id:string)=>'abp.integration-contract.v1:'+id;
function read(id:string):Pending|null{const raw=sessionStorage.getItem(key(id));if(!raw)return null;const value=JSON.parse(raw) as Pending;if(value.id!==id||!Number.isSafeInteger(value.revision)||!value.contract||!value.actor)throw Error('原契约保存记录无效');return value;}
function draft(record:RecordModel){
 const saved=JSON.parse(String(record.fields.contract));if(saved)return saved;
 const kind=String(record.fields.kind);
 return {schema_version:'1',kind,semantics:record.name,side_effect:kind==='Query'?'none':kind==='Action'?'external_write':'external_event',risk:'low',classification:'Internal',authorization_action:kind==='Query'?'query':kind==='Action'?'action':'subscribe',environment:'TEST',input_schema:{type:'object',properties:{},required:[],additionalProperties:false},output_schema:{type:'object',properties:{},required:[],additionalProperties:false},intent:kind==='Event'?'async':'sync',idempotency:kind==='Action'?'provider_key':'none',timeout_seconds:10,max_query_retries:0,verification:null,event:kind==='Event'?{name:'',signature_required:true,freshness_seconds:300,correlation:'invocation_id'}:null,compensatable:false,compensation:null};
}
/** A read can establish matching current configuration; it never claims who committed a lost PUT. */
export function matchesContract(actual:unknown,expected:unknown):boolean{
 if(expected===null||typeof expected!=='object')return Object.is(actual,expected);
 if(Array.isArray(expected))return Array.isArray(actual)&&actual.length===expected.length&&expected.every((v,i)=>matchesContract(actual[i],v));
 return actual!==null&&typeof actual==='object'&&!Array.isArray(actual)&&Object.entries(expected).every(([k,v])=>Object.hasOwn(actual,k)&&matchesContract(Reflect.get(actual,k),v));
}
export function CapabilityContractDialog({record,onClose,onSaved}:{record:RecordModel;onClose:()=>void;onSaved:()=>void}){
 const [pending,setPending]=useState(()=>read(record.id)),[text,setText]=useState(()=>JSON.stringify(draft(record),null,2));
 const [bindings,setBindings]=useState<Record<string,unknown>[]>([]),[selection,setSelection]=useState(''),[loading,setLoading]=useState(true),[busy,setBusy]=useState(false),[error,setError]=useState(''),[done,setDone]=useState(false);
 useEffect(()=>{let active=true;void platform.http.integrations.bindings(String(record.fields.provider)).then(rows=>{if(active){setBindings(rows.filter(row=>row.enabled));const saved=draft(record).provider;if(saved)setSelection(saved.binding_id+'@'+saved.revision);setLoading(false);}}).catch(reason=>{if(active){setError(resourceError(reason instanceof Error?reason.message:'连接配置读取失败'));setLoading(false);}});return()=>{active=false;};},[record]);
 async function run(recover=false){
  if(busy||done||!recover&&pending)return;setBusy(true);setError('');
  try{
   const epoch=accessToken.sessionSnapshot(),actor=await access.session();if(epoch!==accessToken.sessionSnapshot()||actor.subject_type!=='human')throw Error('会话已变化');
   if(recover){
    if(!pending||pending.actor!==actor.subject_id)throw Error('请由原操作者核实契约');
    const current=await platform.get('capabilities',record.id);
    if(current.revision!==pending.revision+1||!matchesContract(JSON.parse(String(current.fields.contract)),pending.contract))throw Error('当前契约与原保存内容未匹配，请保留记录');
   }else{
    const binding=bindings.find(row=>row.id+'@'+row.revision===selection);if(!binding)throw Error('请选择连接配置');
    const value:unknown=JSON.parse(text);if(!value||typeof value!=='object'||Array.isArray(value))throw Error('契约须为 JSON 对象');
    const contract={...value,provider:{source_id:record.fields.provider,binding_id:binding.id,revision:binding.revision}};
    if(Reflect.get(contract,'kind')!==record.fields.kind||Reflect.get(contract,'environment')!=='TEST')throw Error('请保持能力类型与 TEST 环境');
    const current=await platform.get('capabilities',record.id);if(current.revision!==record.revision||epoch!==accessToken.sessionSnapshot())throw Error('能力修订或会话已变化，请重新读取');
    const intent:Pending={actor:actor.subject_id,id:record.id,revision:record.revision,contract};const raw=JSON.stringify(intent);
    sessionStorage.setItem(key(record.id),raw);if(sessionStorage.getItem(key(record.id))!==raw)throw Error('无法保留原保存记录');setPending(intent);
    try{await platform.http.integrations.configureContract(record,contract);}catch(reason){
     if(reason instanceof HttpResponseError&&[401,403,404,409,422].includes(reason.status)){sessionStorage.removeItem(key(record.id));setPending(null);}
     throw reason;
    }
   }
   if(epoch!==accessToken.sessionSnapshot())throw Error('会话已变化，请核实原保存');
   sessionStorage.removeItem(key(record.id));setDone(true);onSaved();
  }catch(reason){setError(resourceError(reason instanceof Error?reason.message:'契约保存失败'));}finally{setBusy(false);}
 }
 return <Modal open scrollBody footer={<> <Button variant="secondary" disabled={busy} onClick={onClose}>关闭</Button>{!done&&(pending?<Button busy={busy} onClick={()=>void run(true)}>核实原契约保存</Button>:<Button busy={busy} disabled={loading||!selection} onClick={()=>void run()}>保存能力契约</Button>)} </>} title="配置能力契约" width={800} dismissible={!busy} onClose={onClose}>
  <div className="stack spaced"><p>{record.name} · v{String(record.fields.version)}</p>
   {pending?<><p>原保存基于修订 {pending.revision}</p><pre className="resource-code">{JSON.stringify(pending.contract,null,2)}</pre></>:<>
    <Field label="连接配置" required><Select aria-label="连接配置" disabled={busy||loading} value={selection} onChange={event=>setSelection(event.target.value)}><option value="">选择精确连接修订</option>{bindings.map(row=><option key={String(row.id)+'@'+row.revision} value={String(row.id)+'@'+row.revision}>{row.kind==='rest'?String(row.method)+' '+row.path:row.kind==='postgresql'?String(row.schema_name)+'.'+row.table_name:row.kind==='mysql'?String(row.database)+'.'+row.table_name:'事件接入'} · 修订 {String(row.revision)} · {String(row.id).slice(0,8)}</option>)}</Select></Field>
    <Field label="能力契约 JSON" required><Textarea aria-label="能力契约 JSON" rows={18} disabled={busy} value={text} onChange={event=>setText(event.target.value)}/></Field>
   </>}
   {done&&<Alert>当前契约已核实，待审查与测试。</Alert>}{error&&<Alert tone="red">{error}</Alert>}

  </div>
 </Modal>;
}
