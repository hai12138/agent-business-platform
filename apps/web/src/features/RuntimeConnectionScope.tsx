import {useEffect,useRef,useState,useSyncExternalStore} from 'react';
import {access,accessToken,platformId} from '../data/access';
import {HttpResponseError,type RecordModel} from '../data/contracts';
import {appendConnectionPolicy,classifications,connectionPolicy,policyInBoundary,sameConnectionPolicy,type Classification,type ConnectionPolicy} from '../data/runtime-egress';
import {platform} from '../data/service';
import {Alert,Button,Checkbox,Field,Modal,Select} from '../ui/components';
import {resourceError} from './resource-display';
import { randomId } from '../data/webcrypto';
type Intent={actor:string;business:string;deployment:string;before:ConnectionPolicy|null;after:ConnectionPolicy};
const key=(id:string)=>'abp.runtime-connection.v1:'+id;
function restore(business:string,deployment:string):Intent|null{
 const raw=sessionStorage.getItem(key(deployment));if(!raw)return null;
 const value=JSON.parse(raw) as Intent;platformId(value.actor);
 if(value.business!==business||value.deployment!==deployment)throw Error('原连接配置不属于此部署');
 if(value.before)connectionPolicy(value.before);connectionPolicy(value.after);
 if(!policyInBoundary(value.after,{scope:value.after.scope,business,deployment}))throw Error('原连接范围不匹配');return value;
}
export function RuntimeConnectionScope({businessId,deploymentId}:{businessId:string;deploymentId:string}){
 const generation=useSyncExternalStore(accessToken.subscribe,accessToken.sessionSnapshot,accessToken.sessionSnapshot);
 return <Editor key={deploymentId+':'+generation} business={businessId} deployment={deploymentId}/>;
}
function Editor({business,deployment}:{business:string;deployment:string}){
 const [open,setOpen]=useState(false),[scope,setScope]=useState<ConnectionPolicy['scope']>('business'),[rows,setRows]=useState<ConnectionPolicy[]>([]),[sources,setSources]=useState<RecordModel[]>([]),[selected,setSelected]=useState(''),[source,setSource]=useState(''),[classes,setClasses]=useState<Classification[]>([]),[intent,setIntent]=useState<Intent|null>(null),[preview,setPreview]=useState<ConnectionPolicy|null>(null),[error,setError]=useState(''),[busy,setBusy]=useState(false),[ready,setReady]=useState(false),[done,setDone]=useState(false);
 const active=useRef(true),flight=useRef(false),generation=useRef(accessToken.sessionSnapshot());
 useEffect(()=>{active.current=true;return()=>{active.current=false;};},[]);
 const guard=()=>{if(!active.current||generation.current!==accessToken.sessionSnapshot()||!accessToken.checkAvailability())throw Error('会话已改变，请核实原操作');};
 async function run(fn:()=>Promise<void>){if(flight.current)return;flight.current=true;setBusy(true);setError('');try{await fn();}catch(e){if(active.current)setError(resourceError(e instanceof Error?e.message:'连接范围操作失败'));}finally{flight.current=false;if(active.current)setBusy(false);}}
 async function read(){guard();setReady(false);setIntent(restore(business,deployment));const all:ConnectionPolicy[]=[];
  for(let offset=0;offset<10000;offset+=100){const page=await platform.http.request('/data-egress-policies?limit=100&offset='+offset);if(!Array.isArray(page))throw Error('连接策略列表无效');all.push(...page.map(connectionPolicy));if(page.length<100)break;if(offset===9900)throw Error('连接策略列表超出范围');}
  const catalog=await platform.http.integrations.list('data-sources');guard();setRows(all);setSources(catalog.filter(s=>s.status==='enabled'));setReady(true);
 }
 const boundary={scope,business,deployment},matching=rows.filter(p=>policyInBoundary(p,boundary)),before=matching.find(p=>p.id===selected)??null;
 function edit(fn:()=>void){fn();setPreview(null);setError('');}
 async function save(){if(!preview||intent||done)return;guard();const actor=await access.session();guard();if(actor.subject_type!=='human')throw Error('需要当前人员身份');
  if(before){const current=connectionPolicy(await platform.http.request('/data-egress-policies/'+before.id));guard();if(!sameConnectionPolicy(before,current))throw Error('策略已改变，请重新读取');}
  const value:Intent={actor:actor.subject_id,business,deployment,before,after:preview},raw=JSON.stringify(value);sessionStorage.setItem(key(deployment),raw);if(sessionStorage.getItem(key(deployment))!==raw)throw Error('无法保留原操作');setIntent(value);
  let response:ConnectionPolicy;
  try{response=connectionPolicy(await platform.http.request('/data-egress-policies/'+preview.id,'PUT',{expected_revision:before?.revision??null,policy:preview}));}
  catch(e){if(e instanceof HttpResponseError&&[401,403,404,409,422].includes(e.status)){sessionStorage.removeItem(key(deployment));setIntent(null);}throw e;}
  guard();if(!sameConnectionPolicy(response,preview))throw Error('回执未匹配，须核实原配置');sessionStorage.removeItem(key(deployment));setIntent(null);setDone(true);
 }
 async function recover(){if(!intent)return;const actor=await access.session();guard();if(actor.subject_id!==intent.actor||actor.subject_type!=='human')throw Error('请由原操作者核实');const result=connectionPolicy(await platform.http.request('/data-egress-policies/'+intent.after.id));guard();if(!sameConnectionPolicy(result,intent.after))throw Error('原配置尚未匹配，请保留记录');sessionStorage.removeItem(key(deployment));setIntent(null);setPreview(intent.after);setDone(true);}
 const locked=busy||!!intent||done;
 return <><Button variant="secondary" onClick={()=>{setOpen(true);void run(read);}}>配置连接范围</Button><Modal open={open} title="部署连接范围" scrollBody width={760} dismissible={!busy} onClose={()=>setOpen(false)} footer={<><Button variant="secondary" disabled={busy} onClick={()=>setOpen(false)}>关闭</Button>{intent?<Button busy={busy} onClick={()=>void run(recover)}>核实原连接配置</Button>:done?<Button onClick={()=>{setDone(false);setPreview(null);setSelected('');setClasses([]);setSource('');void run(read);}}>继续配置</Button>:<Button disabled={busy||!preview||!ready} onClick={()=>void run(save)}>确认保存连接范围</Button>}</>}>
 <div className="stack"><p>业务 {business}<br/>部署 {deployment}</p>{error&&<Alert tone="red">{intent?'尚未取得明确回执，请核实原连接配置。':error}</Alert>}{intent&&<Alert tone="amber">原连接配置待核实 · {intent.after.id}</Alert>}{done&&<Alert tone="green">连接范围已保存并核实。</Alert>}
 <Button variant="secondary" disabled={busy||!!intent} onClick={()=>{setPreview(null);void run(read);}}>刷新连接策略</Button><fieldset className="form-layout" disabled={locked||!ready}>
 <Field label="配置范围"><Select aria-label="配置范围" value={scope} onChange={e=>edit(()=>{setScope(e.target.value as ConnectionPolicy['scope']);setSelected('');})}>{[['platform','平台'],['business','当前业务'],['deployment','当前部署']].map(([id,name])=><option key={id} value={id}>{name}</option>)}</Select></Field>
 <Field label="连接策略"><Select aria-label="连接策略" value={selected} onChange={e=>edit(()=>setSelected(e.target.value))}><option value="">选择策略</option>{scope!=='platform'&&!matching.some(p=>p.effect==='allow')&&<option value="new">新建此范围策略</option>}{matching.map(p=><option disabled={!p.enabled||p.effect!=='allow'} key={p.id} value={p.id}>{p.id} · r{p.revision} · {p.effect==='deny'?'拒绝':p.enabled?'启用':'停用'}</option>)}</Select></Field>
 <Field label="数据来源"><Select aria-label="数据来源" value={source} onChange={e=>edit(()=>setSource(e.target.value))}><option value="">选择来源</option>{sources.map(s=><option key={s.id} value={s.id}>{s.name}</option>)}</Select></Field>
 <div>允许的数据分类{classifications.map(c=><Checkbox key={c} label={c} checked={classes.includes(c)} onChange={e=>edit(()=>setClasses(e.target.checked?[...classes,c]:classes.filter(v=>v!==c)))}/>)}</div>
 <Button variant="secondary" disabled={!source||!selected||!classes.length} onClick={()=>{try{setPreview(appendConnectionPolicy(before,boundary,source,classes,before?.id??randomId()));}catch(e){setError(e instanceof Error?e.message:'配置无效');}}}>预览连接范围</Button></fieldset>
 {preview&&<section><h3>保存预览 · 修订 {preview.revision}</h3><p>保留原有目标与分类，追加本次选择。</p><p>来源：{preview.destinations.map(id=>sources.find(s=>s.id===id)?.name??id).join('、')}</p><p>数据分类：{preview.classifications.join('、')}</p><code>{preview.id}</code></section>}</div></Modal></>;
}
