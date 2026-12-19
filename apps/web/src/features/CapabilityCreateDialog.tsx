import {useRef,useState} from 'react';
import {access,accessToken,platformId} from '../data/access';
import {HttpResponseError,type RecordModel} from '../data/contracts';
import {platform} from '../data/service';
import {Alert,Button,Field,Input,Modal,Select} from '../ui/components';
import {resourceError} from './resource-display';
import { randomId } from '../data/webcrypto';
type Intent={actor:string;request:string;source:string;name:string;kind:'Query'|'Action'};
const key='abp.capability-create.v1';
function saved():Intent|null{const raw=sessionStorage.getItem(key);if(!raw)return null;const v=JSON.parse(raw) as Intent;[v.actor,v.request,v.source].forEach(platformId);if(!['Query','Action'].includes(v.kind)||!v.name?.trim())throw Error('原创建记录无效');return v;}
export function CapabilityCreateDialog({sources,onClose,onSaved}:{sources:RecordModel[];onClose:()=>void;onSaved:(row:RecordModel)=>void}){
 const [source,setSource]=useState(''),[name,setName]=useState(''),[kind,setKind]=useState<'Query'|'Action'>('Query'),[intent,setIntent]=useState(saved),[busy,setBusy]=useState(false),[error,setError]=useState('');
 const flight=useRef(false),epoch=useRef(accessToken.sessionSnapshot());
 async function save(recover=false){if(flight.current||intent&&!recover)return;flight.current=true;setBusy(true);setError('');
  try{if(epoch.current!==accessToken.sessionSnapshot())throw Error('会话已改变');const actor=await access.session();if(actor.subject_type!=='human'||epoch.current!==accessToken.sessionSnapshot())throw Error('会话已改变');
   const value=intent??{actor:actor.subject_id,request:randomId(),source:platformId(source),name:name.trim(),kind};if(value.actor!==actor.subject_id)throw Error('请由原操作者核实');let result:RecordModel;
   if(recover)result=await platform.http.integrations.creationRequest(value.request);
   else{const raw=JSON.stringify(value);sessionStorage.setItem(key,raw);if(sessionStorage.getItem(key)!==raw)throw Error('无法保留原创建请求');setIntent(value);
    try{result=await platform.http.integrations.detect(value.source,value.name,value.kind,value.request);}catch(e){if(e instanceof HttpResponseError&&[401,403,404,409,422].includes(e.status)){sessionStorage.removeItem(key);setIntent(null);}throw e;}
   }
   if(epoch.current!==accessToken.sessionSnapshot()||result.name!==value.name||result.fields.provider!==value.source||result.fields.kind!==value.kind)throw Error('原创建回执尚未匹配');sessionStorage.removeItem(key);onSaved(result);
  }catch(e){setError(resourceError(e instanceof Error?e.message:'创建能力失败'));}finally{flight.current=false;setBusy(false);}
 }
 return <Modal open scrollBody title="登记企业能力" onClose={onClose} dismissible={!busy} footer={<><Button variant="secondary" disabled={busy} onClick={onClose}>关闭</Button>{intent?<Button busy={busy} onClick={()=>void save(true)}>核实原创建请求</Button>:<Button busy={busy} disabled={!name.trim()||name.trim().length>160||!source} onClick={()=>void save()}>登记候选能力</Button>}</>}><div className="stack">{error&&<Alert tone="red">{error}</Alert>}{intent?<Alert tone="amber">原创建请求待核实 · {intent.request}</Alert>:<><Field label="能力名称" required><Input aria-label="能力名称" disabled={busy} value={name} maxLength={160} onChange={e=>setName(e.target.value)}/></Field><Field label="能力类型"><Select aria-label="能力类型" disabled={busy} value={kind} onChange={e=>setKind(e.target.value as 'Query'|'Action')}><option value="Query">查询</option><option value="Action">操作</option></Select></Field><Field label="数据来源" required><Select aria-label="数据来源" disabled={busy} value={source} onChange={e=>setSource(e.target.value)}><option value="">选择来源</option>{sources.filter(s=>s.source==='api'&&s.status==='enabled'&&['rest','postgresql','mysql'].includes(String(s.fields.kind))).map(s=><option key={s.id} value={s.id}>{s.name}</option>)}</Select></Field></>}</div></Modal>;
}
