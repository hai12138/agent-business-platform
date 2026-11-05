import {ResourceTabs} from './ResourceTabs';
import {useEffect,useState} from 'react';
import type {RecordModel} from '../data/contracts';
import {useRecords} from '../data/hooks';
import {integrationDiscovery,type DiscoveryIntent} from '../data/integration-discovery';
import type {DiscoveryJobReceipt} from '../data/integration-api';
import {platform} from '../data/service';
import {IntegrationRecovery,type PendingIntegrationRequest} from '../data/integration-recovery';
import {Alert,Button,Card,Checkbox,Empty,ErrorState,PageHeader,Skeleton,Table} from '../ui/components';
import {navigate} from '../ui/router';
import {CapabilityTestDialog} from './CapabilityTestDialog';
import {CapabilityContractDialog} from './CapabilityContractDialog';
import {resourceDisplay,resourceError} from './resource-display';

type View=Awaited<ReturnType<typeof integrationDiscovery.load>>;
const message=(error:unknown)=>resourceError(error instanceof Error?error.message:'读取发现结果失败');
/** I05 uses persisted metadata only; no inferred types, classifications, samples or contracts. */
export function RealSchemaDiscovery({source}:{source:RecordModel}){
 const catalog=useRecords('capabilities'),[view,setView]=useState<View|null>(null),[error,setError]=useState(''),[refresh,setRefresh]=useState(0);
 const [bindingId,setBindingId]=useState(''),[selected,setSelected]=useState<string[]>([]),[busy,setBusy]=useState(false),[notice,setNotice]=useState('');
 const [recovery]=useState(()=>new IntegrationRecovery()),[pending,setPending]=useState<PendingIntegrationRequest|null>(()=>recovery.pending('discovery',source.id));
 const [intent,setIntent]=useState<DiscoveryIntent|null>(null),[receipt,setReceipt]=useState<DiscoveryJobReceipt|null>(null),[test,setTest]=useState<RecordModel|null>(null);
 const [contractRecord,setContractRecord]=useState<RecordModel|null>(null);
 useEffect(()=>{let active=true;setError('');void integrationDiscovery.load(source.id).then(value=>{if(active)setView(value);}).catch(reason=>{if(active)setError(message(reason));});return()=>{active=false;};},[source.id,refresh]);
 if(error&&!view)return <ErrorState message={error} onRetry={()=>setRefresh(value=>value+1)}/>;
 if(!view)return <Skeleton/>;
 const binding=view.bindings.find(row=>row.id===bindingId)??(view.bindings.length===1?view.bindings[0]:undefined);
 const runs=binding?view.runs.filter(row=>row.metadata?.bindingId===binding.id&&row.metadata.revision===binding.revision):view.runs.filter(row=>row.kind==='openapi');
 const run=receipt?.resultId?runs.find(row=>row.id===receipt.resultId):runs.at(-1);
 const metadata=run?.metadata,candidateIds=new Set(run?.candidates.map(row=>row.id)??[]);
 const candidates=catalog.rows.filter(row=>row.fields.provider===source.id&&candidateIds.has(String(row.fields.capability_id)));
 const chosen=candidates.filter(row=>selected.includes(row.id));
 async function scan(){if(busy||!pending&&!binding)return;setBusy(true);setError('');try{
  if(pending){const value=await recovery.recover(pending,platform.http.integrations);if(!('bindingId' in value))throw new Error('结构发现回执类型不符');setReceipt(value);}
  else if(binding){const next=integrationDiscovery.intent(source.id,binding),saved=await recovery.remember('discovery',source.id,next.requestId,binding);setPending(saved);setIntent(next);try{setReceipt(await next.confirm());}catch(reason){if(!next.sent){recovery.clear(saved);setPending(null);setIntent(null);}throw reason;}}
  setRefresh(value=>value+1);catalog.reload();
 }catch(reason){setError(message(reason));}finally{setBusy(false);}}
 async function review(){setBusy(true);setNotice('');try{if(!chosen.length||chosen.some(row=>row.status!=='Candidate'))throw new Error('请先配置完整能力契约，再提交审查。');for(const row of chosen){await platform.http.integrations.transition(row,'review');setNotice(previous=>previous+' 已提交 '+row.name+'；');}catalog.reload();}catch(reason){setError(message(reason));}finally{setBusy(false);}}
 return <><PageHeader title={source.fields.kind==='postgresql'?'数据库能力发现':'能力发现记录'} description="查看测试环境元数据。"/><ResourceTabs value="data-sources"/>
 {(error||notice)&&<Alert tone={error?'red':'blue'}>{error||notice}</Alert>}
 <div className="resource-three"><Card title={source.name}><p>{resourceDisplay(source.fields.type)} · 测试环境</p><p className="muted">权限：当前发现授权与受控元数据范围</p><div className="stack spaced">{view.bindings.map(row=><Button key={row.id} variant={row===binding?'primary':'secondary'} disabled={busy||pending!==null} onClick={()=>{setBindingId(row.id);setSelected([]);}}>{row.relation} · 修订 {row.revision}{row.enabled?'':' · 停用'}</Button>)}</div><h3 className="spaced">发现范围</h3><div className="resource-note"><p>{binding?binding.relation+' / '+binding.columns.join(', '):'请选择明确的测试环境绑定'}</p>{binding&&<p>绑定：{binding.id}</p>}</div>{(pending||intent)&&<div className="resource-note"><p>请求：{pending?.requestId??intent?.requestId}</p><p>任务：{receipt?.id??'回执未知，请核查，不重发'}</p><p>状态：{resourceDisplay(receipt?.state??'unknown')}</p></div>}<div className="actions"><Button variant="secondary" busy={busy} disabled={!pending&&(source.status!=='enabled'||!binding?.enabled)} onClick={()=>void scan()}>{pending?(receipt?'刷新结构回执':'读取原结构回执'):'重新扫描结构'}</Button>{pending&&receipt&&['completed','failed','rejected'].includes(receipt.state)&&<Button variant="secondary" disabled={busy} onClick={()=>{recovery.clear(pending);setPending(null);setIntent(null);setReceipt(null);setError('');}}>准备新扫描</Button>}</div></Card>
 <Card title={metadata?.relation??'结构发现'}>{metadata?<><Table rows={metadata.columns} rowKey={row=>row.name} columns={[{key:'name',title:'字段',render:row=>row.name},{key:'type',title:'类型',render:row=>row.type},{key:'nullable',title:'约束',render:row=>row.nullable?'可空':'必填'},{key:'classification',title:'敏感性',render:()=> '待契约明确'}]}/><h3 className="spaced">实体关系</h3><Alert>暂无已声明的关联关系。</Alert></>:<Empty title="尚未取得结构元数据" />}<h3 className="spaced">标准数据输出（草案）</h3><div className="resource-note">{run?.candidates.map(row=><p key={row.id}>{row.name} · {resourceDisplay(row.kind)} · {row.locator}</p>)}{run&&<p>发现回执：{run.id}</p>}</div><Button variant="secondary" disabled={chosen.length!==1} onClick={()=>navigate('/resources/capabilities/'+chosen[0].id)}>编辑字段映射</Button></Card>
 <Card title="候选企业能力"><p className="muted">发现结果用于后续契约配置。</p>{catalog.error&&<ErrorState message={resourceError(catalog.error)} onRetry={catalog.reload}/>}<div className="stack spaced">{candidates.map(row=><div className="resource-note" key={row.id}><Checkbox label={row.name+' / '+row.fields.version} disabled={busy} checked={selected.includes(row.id)} onChange={event=>setSelected(current=>event.target.checked?[...current,row.id]:current.filter(id=>id!==row.id))}/><p>{resourceDisplay(row.fields.kind)} · {resourceDisplay(row.status)}</p></div>)}</div><Alert tone="amber" title="结构变化需要重新验证">配置完整契约后，完成审查、测试与发布。</Alert><Button variant="secondary" disabled={chosen.length!==1||!['Detected','Candidate','Review','Test'].includes(chosen[0].status)} onClick={()=>setContractRecord(chosen[0])}>配置能力契约</Button><Button variant="secondary" disabled={chosen.length!==1||chosen[0].fields.kind!=='Query'||!['Review','Test'].includes(chosen[0].status)} onClick={()=>setTest(chosen[0])}>测试只读查询</Button><Button className="spaced" busy={busy} disabled={!chosen.length||chosen.some(row=>row.status!=='Candidate')} onClick={()=>void review()}>提交 {chosen.length} 项候选契约审查</Button></Card></div>{test&&<CapabilityTestDialog record={test} onClose={()=>{setTest(null);catalog.reload();}}/>}{contractRecord&&<CapabilityContractDialog record={contractRecord} onClose={()=>setContractRecord(null)} onSaved={()=>{setContractRecord(null);catalog.reload();}}/>}</>;
}
