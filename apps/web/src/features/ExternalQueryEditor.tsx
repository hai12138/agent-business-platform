import {useEffect,useMemo,useRef,useState,useSyncExternalStore} from 'react';
import {access,accessToken} from '../data/access';
import {realBlueprint} from '../data/business-api';
import type {RecordModel} from '../data/contracts';
import {actionDeclarations,arrayProperties,CALLER_UNITS,CALLER_USER,contractOf,externalActionInterview,externalActionProposal,externalQueryInterview,externalQueryProposal,FIELD_PREFIX,inputProperties,outputProperties,queryDeclarations,writeContractUsable,type ExternalQueryInput} from '../data/external-query-authoring';
import {NotificationAuthoring} from '../data/notification-authoring';
import {platform} from '../data/service';
import {Alert,Button,Field,Input,Modal,Select} from '../ui/components';
import {RuntimeRoleProposalReview} from './RuntimeRoleEditor';
import {resourceError} from './resource-display';

const stamp=()=>accessToken.snapshot()+':'+accessToken.availabilitySnapshot();
const empty:ExternalQueryInput={declarationId:'',serviceId:'',inputs:{},mode:'record',rowsPath:'',outputs:{},maxRows:20};
export function ExternalQueryEditor({business,onSaved,kind='query'}:{business:RecordModel;onSaved:()=>void;kind?:'query'|'action'}){
 const session=useSyncExternalStore(accessToken.subscribe,stamp,stamp);
 return <Editor key={business.id+':'+session+':'+kind} business={business} onSaved={onSaved} kind={kind}/>;
}
function Editor({business,onSaved,kind}:{business:RecordModel;onSaved:()=>void;kind:'query'|'action'}){
 const write=kind==='action',title=write?'配置外部写入':'配置外部数据来源';
 const [open,setOpen]=useState(false),[base,setBase]=useState(business),[caps,setCaps]=useState<RecordModel[]>([]),[services,setServices]=useState<RecordModel[]>([]),[cap,setCap]=useState(''),[form,setForm]=useState<ExternalQueryInput>(empty),[proposal,setProposal]=useState<RecordModel>(),[busy,setBusy]=useState(false),[error,setError]=useState(''),[ready,setReady]=useState(false),[saved,setSaved]=useState(false);
 const mounted=useRef(true),flight=useRef(false);
 const client=useMemo(()=>{try{return new NotificationAuthoring(platform.http.businesses,()=>access.session(),window.sessionStorage,accessToken,{key:write?'external-action':'external-query',validate:write?externalActionProposal:externalQueryProposal});}catch{return null;}},[]);
 useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;};},[]);
 const pending=()=>{try{return client?.pending(business.id)!==null;}catch{return true;}};
 async function run(job:()=>Promise<void>){if(flight.current)return;flight.current=true;setBusy(true);setError('');try{await job();}catch(e){if(mounted.current)setError(resourceError(e instanceof Error?e.message:'外部数据来源配置失败'));}finally{flight.current=false;if(mounted.current)setBusy(false);}}
 async function read(){setReady(false);const [b,c,s]=await Promise.all([platform.http.businesses.get(business.id),platform.http.integrations.list('capabilities'),platform.http.businesses.resources(business.id,'service_identity')]);if(mounted.current){setBase(b);setCaps(c.filter(v=>v.status==='Published'&&String(v.fields.kind)===(write?'Action':'Query')&&(!write||(()=>{try{return writeContractUsable(contractOf(v));}catch{return false;}})())));setServices(s.filter(v=>v.status==='enabled'||v.status==='Published'));setReady(true);}}
 async function recover(){const recovered=await client!.recover(business.id);if(recovered&&mounted.current){setBase(recovered.base);setProposal(recovered.confirmed?undefined:recovered.proposal);if(recovered.confirmed){setSaved(true);onSaved();}}await read();}
 const b=realBlueprint(base),declarations=write?actionDeclarations(b):queryDeclarations(b),declaration=declarations.find(d=>d.id===form.declarationId),selected=caps.find(c=>c.id===cap);
 const contract=selected?(()=>{try{return contractOf(selected);}catch{return undefined;}})():undefined;
 const blocked=busy||!client||!ready||pending()||!!proposal||saved,edit=(patch:Partial<ExternalQueryInput>)=>setForm(previous=>({...previous,...patch}));
 const inputFields=declaration?b.fields.filter(f=>declaration.input_fields.includes(f.id)):[],outputFields=declaration?b.fields.filter(f=>declaration.output_fields.includes(f.id)):[];
 const outputNames=contract?outputProperties(contract,form.mode,form.rowsPath):[];
 return <><Button variant="secondary" disabled={business.status!=='Draft'} onClick={()=>{setOpen(true);void run(read);}}>{title}</Button><Modal open={open} title={title} scrollBody width={850} dismissible={!busy} onClose={()=>setOpen(false)} footer={<><Button variant="secondary" disabled={busy} onClick={()=>setOpen(false)}>关闭</Button>{!saved&&(proposal?<Button disabled={busy||pending()||!ready} onClick={()=>void run(async()=>{await client!.confirm(base,proposal);if(mounted.current){setProposal(undefined);setSaved(true);onSaved();}await read();})}>{write?'确认外部写入变更':'确认外部数据来源变更'}</Button>:<Button disabled={blocked||!form.declarationId||!cap||!form.serviceId} onClick={()=>void run(async()=>{
  const chosen=await platform.get('capabilities',cap),currentServices=await platform.http.businesses.resources(base.id,'service_identity');
  if(!currentServices.some(s=>s.id===form.serviceId&&(s.status==='enabled'||s.status==='Published')))throw Error('所选服务身份当前不可用');
  const interview=await (write?externalActionInterview:externalQueryInterview)(base,form,chosen);
  const value=await client!.propose(base,interview);if(mounted.current)setProposal(value);
 })}>{write?'生成外部写入提案':'生成外部数据来源提案'}</Button>)}</>}>
 <div className="stack"><p>{base.name} · 草稿修订 {base.revision}</p>{error&&<Alert tone="red">{error}</Alert>}{saved&&<Alert tone="green">已保存。请在所需资源中确认所选企业能力的精确版本绑定，再冻结并测试发布。</Alert>}{pending()&&<Alert tone="amber">原操作待核实<Button variant="secondary" disabled={busy} onClick={()=>void run(recover)}>读取原提案</Button></Alert>}<Button variant="secondary" disabled={busy} onClick={()=>void run(read)}>刷新草稿与资源</Button>
 {proposal?<RuntimeRoleProposalReview proposal={proposal}/>:<fieldset className="form-layout" disabled={blocked}>
  <Field label={write?'操作能力声明':'查询能力声明'}><Select aria-label={write?'操作能力声明':'查询能力声明'} value={form.declarationId} onChange={e=>edit({declarationId:e.target.value,inputs:{},outputs:{}})}><option value="">{write?'选择尚未配置外部写入的操作能力':'选择尚未绑定外部来源的查询能力'}</option>{declarations.map(d=><option key={d.id} value={d.id}>{d.name} · {d.version}</option>)}</Select></Field>
  <Field label={write?'已发布企业写入能力':'已发布企业查询能力'}><Select aria-label={write?'已发布企业写入能力':'已发布企业查询能力'} value={cap} onChange={e=>{setCap(e.target.value);edit({inputs:{},outputs:{},rowsPath:''});}}><option value="">选择精确版本</option>{caps.map(c=><option key={c.id} value={c.id}>{c.name} · v{String(c.fields.version)}</option>)}</Select></Field>
  <Field label="执行服务身份"><Select aria-label="执行服务身份" value={form.serviceId} onChange={e=>edit({serviceId:e.target.value})}><option value="">选择服务身份</option>{services.map(s=><option key={s.id} value={s.id}>{s.name}</option>)}</Select></Field>
  {contract&&declaration&&<>
   <h4>输入映射</h4>{inputProperties(contract).length===0?<p className="muted">该能力没有输入属性。</p>:inputProperties(contract).map(property=><Field key={property} label={'输入属性 '+property}><Select aria-label={'输入属性 '+property} value={form.inputs[property]??''} onChange={e=>edit({inputs:{...form.inputs,[property]:e.target.value}})}><option value="">不映射</option>{inputFields.map(f=><option key={f.id} value={FIELD_PREFIX+f.id}>业务输入字段：{f.name}</option>)}<option value={CALLER_USER}>调用者用户 ID</option><option value={CALLER_UNITS}>调用者所属组织</option></Select></Field>)}
   {!write&&<>
   <h4>结果映射</h4>
   <Field label="结果形态"><Select aria-label="结果形态" value={form.mode} onChange={e=>edit({mode:e.target.value as 'record'|'rows',outputs:{},rowsPath:''})}><option value="record">单条记录</option><option value="rows">列表（最多 20 行）</option></Select></Field>
   {form.mode==='rows'&&<><Field label="数组路径"><Select aria-label="数组路径" value={form.rowsPath} onChange={e=>edit({rowsPath:e.target.value,outputs:{}})}><option value="">选择数组属性</option>{arrayProperties(contract).map(p=><option key={p} value={p}>{p}</option>)}</Select></Field><Field label="最多行数"><Input aria-label="最多行数" type="number" min={1} max={20} value={form.maxRows} onChange={e=>edit({maxRows:Number(e.target.value)})}/></Field></>}
   {outputNames.map(name=><Field key={name} label={'输出属性 '+name}><Select aria-label={'输出属性 '+name} value={form.outputs[name]??''} onChange={e=>edit({outputs:{...form.outputs,[name]:e.target.value}})}><option value="">不映射</option>{outputFields.map(f=><option key={f.id} value={f.id}>业务输出字段：{f.name}</option>)}</Select></Field>)}
   </>}
  </>}
  <p className="muted">{write?'输入只可来自本能力声明的输入字段或调用者身份；第一版不映射写入结果，用户只看到执行状态。测试发布会向外部测试系统写入一次。':'输入只可来自本能力声明的输入字段或调用者身份；结果写入本能力声明的平台自有输出字段。'}</p>
 </fieldset>}</div></Modal></>;
}
