import {useEffect,useMemo,useRef,useState,useSyncExternalStore} from 'react';
import {access,accessToken} from '../data/access';
import {realBlueprint} from '../data/business-api';
import {capabilityFlows,capabilityNodeInterview,capabilityNodeProposal} from '../data/capability-node-authoring';
import type {RecordModel} from '../data/contracts';
import {NotificationAuthoring} from '../data/notification-authoring';
import {platform} from '../data/service';
import {Alert,Button,Field,Input,Modal,Select,Textarea} from '../ui/components';
import {RuntimeRoleProposalReview} from './RuntimeRoleEditor';
import {resourceError} from './resource-display';

const stamp=()=>accessToken.snapshot()+':'+accessToken.availabilitySnapshot();
export function CapabilityNodeEditor({business,onSaved}:{business:RecordModel;onSaved:()=>void}){
 const session=useSyncExternalStore(accessToken.subscribe,stamp,stamp);
 return <Editor key={business.id+':'+session} business={business} onSaved={onSaved}/>;
}
function Editor({business,onSaved}:{business:RecordModel;onSaved:()=>void}){
 const [open,setOpen]=useState(false),[base,setBase]=useState(business),[history,setHistory]=useState<RecordModel[]>([]),[caps,setCaps]=useState<RecordModel[]>([]),[services,setServices]=useState<RecordModel[]>([]),[flow,setFlow]=useState(''),[cap,setCap]=useState(''),[service,setService]=useState(''),[name,setName]=useState(''),[input,setInput]=useState('null'),[result,setResult]=useState('null'),[proposal,setProposal]=useState<RecordModel>(),[busy,setBusy]=useState(false),[error,setError]=useState(''),[ready,setReady]=useState(false),[saved,setSaved]=useState(false);
 const mounted=useRef(true),flight=useRef(false);
 const client=useMemo(()=>{try{return new NotificationAuthoring(platform.http.businesses,()=>access.session(),window.sessionStorage,accessToken,{key:'capability-node',validate:capabilityNodeProposal});}catch{return null;}},[]);
 useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;};},[]);
 const pending=()=>{try{return client?.pending(business.id)!==null;}catch{return true;}};
 async function run(job:()=>Promise<void>){if(flight.current)return;flight.current=true;setBusy(true);setError('');try{await job();}catch(e){if(mounted.current)setError(resourceError(e instanceof Error?e.message:'能力节点配置失败'));}finally{flight.current=false;if(mounted.current)setBusy(false);}}
 async function read(){setReady(false);const [b,h,c,s]=await Promise.all([platform.http.businesses.get(business.id),platform.http.businesses.history(business.id),platform.http.integrations.list('capabilities'),platform.http.businesses.resources(business.id,'service_identity')]);if(mounted.current){setBase(b);setHistory(h);setCaps(c.filter(v=>v.status==='Published'));setServices(s.filter(v=>v.status==='enabled'||v.status==='Published'));setReady(true);}}
 async function recover(){const recovered=await client!.recover(business.id);if(recovered&&mounted.current){setBase(recovered.base);setProposal(recovered.confirmed?undefined:recovered.proposal);if(recovered.confirmed){setSaved(true);onSaved();}}await read();}
 const b=realBlueprint(base),blocked=busy||!client||!ready||pending()||!!proposal||saved;
 return <><Button variant="secondary" disabled={business.status!=='Draft'} onClick={()=>{setOpen(true);void run(read);}}>添加外部能力节点</Button><Modal open={open} title="外部能力节点" scrollBody width={850} dismissible={!busy} onClose={()=>setOpen(false)} footer={<><Button variant="secondary" disabled={busy} onClick={()=>setOpen(false)}>关闭</Button>{!saved&&(proposal?<Button disabled={busy||pending()||!ready} onClick={()=>void run(async()=>{await client!.confirm(base,proposal);if(mounted.current){setProposal(undefined);setSaved(true);onSaved();}await read();})}>确认能力节点变更</Button>:<Button disabled={blocked||!flow||!cap||!service||!name.trim()} onClick={()=>void run(async()=>{
  const selected=await platform.get('capabilities',cap),currentServices=await platform.http.businesses.resources(base.id,'service_identity');
  if(!currentServices.some(s=>s.id===service&&(s.status==='enabled'||s.status==='Published')))throw Error('所选服务身份当前不可用');
  const interview=await capabilityNodeInterview(base,{flowId:flow,name,serviceId:service,input:JSON.parse(input),result:JSON.parse(result)},selected,history);
  const value=await client!.propose(base,interview);if(mounted.current)setProposal(value);
 })}>生成能力节点提案</Button>)}</>}>
 <div className="stack"><p>{base.name} · 草稿修订 {base.revision}</p>{error&&<Alert tone="red">{error}</Alert>}{saved&&<Alert tone="green">节点已保存。请在所需资源中确认所选能力的精确版本绑定。</Alert>}{pending()&&<Alert tone="amber">原操作待核实<Button variant="secondary" disabled={busy} onClick={()=>void run(recover)}>读取原能力节点提案</Button></Alert>}<Button variant="secondary" disabled={busy} onClick={()=>void run(read)}>刷新草稿与资源</Button>
 {proposal?<RuntimeRoleProposalReview proposal={proposal}/>:<fieldset className="form-layout" disabled={blocked}>
  <Field label="插入位置"><Select aria-label="插入位置" value={flow} onChange={e=>setFlow(e.target.value)}><option value="">选择流程连线</option>{capabilityFlows(base).map(f=><option key={f.id} value={f.id}>{b.workflow?.nodes.find(n=>n.id===f.source)?.name??f.source} → {b.workflow?.nodes.find(n=>n.id===f.target)?.name??f.target}</option>)}</Select></Field>
  <Field label="节点名称"><Input aria-label="节点名称" value={name} maxLength={160} onChange={e=>setName(e.target.value)}/></Field>
  <Field label="已发布企业能力"><Select aria-label="已发布企业能力" value={cap} onChange={e=>setCap(e.target.value)}><option value="">选择精确版本</option>{caps.map(c=><option key={c.id} value={c.id}>{c.name} · v{String(c.fields.version)}</option>)}</Select></Field>
  <Field label="执行服务身份"><Select aria-label="执行服务身份" value={service} onChange={e=>setService(e.target.value)}><option value="">选择服务身份</option>{services.map(s=><option key={s.id} value={s.id}>{s.name}</option>)}</Select></Field>
  <Field label="输入字段映射 JSON"><Textarea aria-label="输入字段映射 JSON" value={input} rows={4} onChange={e=>setInput(e.target.value)}/></Field><Field label="结果字段映射 JSON"><Textarea aria-label="结果字段映射 JSON" value={result} rows={4} onChange={e=>setResult(e.target.value)}/></Field>
  <p className="muted">无需映射时填 null。输入来源为 fields/业务字段 ID，结果目标为平台自有字段 ID。</p><div>{b.fields.map(f=><p key={f.id}>{f.name} · <code>{f.id}</code></p>)}</div>
 </fieldset>}</div></Modal></>;
}
