import {useEffect,useMemo,useRef,useState} from 'react';
import {SecurityDirectoryClient,type IdentityProvider} from '../data/security-directory';
import {platform} from '../data/service';
import {ServiceAuthenticationClient,type ServiceLoginBinding} from '../data/service-authentication';
import {Alert,Button,Field,Input,Select} from '../ui/components';
import {resourceError} from './resource-display';

/** Mounted inside the existing identity-scoped Service manager. */
export function ServiceAuthentication({service,name,enabled}:{service:string;name:string;enabled:boolean}){
 const client=useMemo(()=>new ServiceAuthenticationClient(platform.http,sessionStorage),[]);
 const [rows,setRows]=useState<ServiceLoginBinding[]>([]),[providers,setProviders]=useState<IdentityProvider[]>([]),[provider,setProvider]=useState(''),[subject,setSubject]=useState(''),[confirm,setConfirm]=useState(false),[busy,setBusy]=useState(false),[ready,setReady]=useState(false),[error,setError]=useState(''),[message,setMessage]=useState('');
 const active=useRef(true),flight=useRef(false),pending=client.pending(service),selected=providers.find(p=>p.id===provider);
 async function readProviders(){const values:IdentityProvider[]=[],directory=new SecurityDirectoryClient(platform.http);let offset=0;for(;;){const page=await directory.providers({limit:50,offset});values.push(...page.items);if(page.next_offset===null)return values;if(page.next_offset>10000)throw Error('身份源目录超出读取范围');offset=page.next_offset;}}
 async function read(){setReady(false);const [b,p]=await Promise.all([client.rows(service),readProviders()]);if(active.current){setRows(b);setProviders(p.filter(v=>v.status==='enabled'));setReady(true);}}
 async function run(fn:()=>Promise<void>){if(flight.current)return;flight.current=true;setBusy(true);setError('');try{await fn();}catch(e){if(active.current)setError(resourceError(e instanceof Error?e.message:'身份配置失败'));}finally{flight.current=false;if(active.current)setBusy(false);}}
 useEffect(()=>{active.current=true;void run(read);return()=>{active.current=false;};},[]);
 const locked=busy||!!pending||!ready||!enabled;
 return <section className="stack"><h3>服务登录身份</h3>{error&&<Alert tone="red">{error}</Alert>}{message&&<Alert tone="green">{message}</Alert>}
  <Button variant="secondary" disabled={busy} onClick={()=>void run(read)}>刷新登录身份</Button>
  {rows.map(r=><div key={r.id}><p>{providers.find(p=>p.id===r.identity_provider_id)?.name??r.identity_provider_id} · {r.status==='enabled'?'有效':'已解除'}</p><code>{r.subject}</code></div>)}
  {pending?<Alert tone="amber">原绑定结果待核实<Button disabled={busy} onClick={()=>void run(async()=>{await client.recover(service);setConfirm(false);setMessage('已核实原登录身份');await read();})}>核实原服务身份绑定</Button></Alert>:confirm?<div className="resource-note"><p>{name} → {selected?.name}</p><p>签发方：{String(selected?.issuer??'')}</p><p>主体：{subject.trim()}</p><div className="actions"><Button variant="secondary" disabled={busy} onClick={()=>setConfirm(false)}>返回编辑</Button><Button disabled={locked||!selected} onClick={()=>void run(async()=>{await client.bind(service,selected!,subject);setConfirm(false);setMessage('服务登录身份已绑定');await read();})}>确认绑定服务登录身份</Button></div></div>:<>
   <Field label="服务身份提供方"><Select aria-label="服务身份提供方" value={provider} disabled={locked} onChange={e=>setProvider(e.target.value)}><option value="">选择已登记签发方</option>{providers.map(p=><option key={p.id} value={p.id}>{p.name}</option>)}</Select></Field>
   <Field label="外部服务主体"><Input aria-label="外部服务主体" value={subject} disabled={locked} onChange={e=>setSubject(e.target.value)} maxLength={4096}/></Field>
   <Button disabled={locked||!selected||!subject.trim()} onClick={()=>setConfirm(true)}>预览服务身份绑定</Button>
  </>}
 </section>;
}
