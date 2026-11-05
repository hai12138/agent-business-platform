import {useMemo,useRef,useState} from 'react';
import {access} from '../data/access';
import type {RecordModel} from '../data/contracts';
import type {CapabilityTestReceipt} from '../data/integration-api';
import {EventEvidenceClient} from '../data/event-test-evidence';
import {platform} from '../data/service';
import {Alert,Button,Field,Textarea} from '../ui/components';
import {resourceError} from './resource-display';

export function EventTestEvidence({record,run,onRead}:{record:RecordModel;run:CapabilityTestReceipt;onRead:(value:CapabilityTestReceipt)=>void}){
 const client=useMemo(()=>new EventEvidenceClient(platform.http,()=>access.session(),sessionStorage),[]);
 const [text,setText]=useState(''),[pending,setPending]=useState(()=>client.pending(run.id)),[busy,setBusy]=useState(false),[error,setError]=useState('');const flight=useRef(false);
 async function execute(recover=false){if(flight.current)return;flight.current=true;setBusy(true);setError('');try{if(!recover)await client.submit(record,run,text);await client.requireReader(record,run);onRead(await platform.http.integrations.testResult(run.id,record.id));}catch(e){setError(resourceError(e instanceof Error?e.message:'样本结果未核实'));}finally{setPending(client.pending(run.id));flight.current=false;setBusy(false);}}
 return <section className="stack"><h3>签名事件样本</h3>{error&&<Alert tone="red">{error}</Alert>}{pending?<><p>已保留本次提交，请读取原测试回执。</p><Button disabled={busy} onClick={()=>void execute(true)}>读取原样本结果</Button></>:<><Field label="签名样本 JSON" hint="填写来源提供的 timestamp、signature 和原始 body 字符串；不填写签名密钥。"><Textarea aria-label="签名样本 JSON" rows={8} disabled={busy} value={text} onChange={e=>setText(e.target.value)}/></Field><Button disabled={busy||!text.trim()} onClick={()=>void execute()}>提交签名样本</Button></>}</section>;
}
