import { formatDateTime } from '../ui/datetime';
import { useEffect,useState,type ReactNode } from 'react';
import type { RecordModel } from '../data/contracts';
import { stringList } from '../data/runtime';
import { modelUsage } from '../data/system-admin';
import { modelDisplay,modelError } from '../data/model-display';
import type { ModelConnectionStatus } from '../data/model-connection-status';
import { Alert,Badge,Button,Card,Empty,ErrorState,Input,Pagination,Select,Skeleton,Table,type Tone } from '../ui/components';
import { Link } from '../ui/router';
import {modelReasoningLabels,type ModelReasoning} from '../data/model-governance';
import './model-registry.css';

const typeLabels:Record<string,string>={Chat:'大语言模型',Embedding:modelDisplay('Embedding'),Vision:'多模态',Reranker:modelDisplay('Reranker')};
const connectionLabels:Record<ModelConnectionStatus['status'],{value:string;tone:Tone}>={loading:{value:'读取中',tone:'muted'},unavailable:{value:'读取失败',tone:'amber'},unsupported:{value:'仅保存配置',tone:'muted'},disabled:{value:'已停用',tone:'muted'},not_tested:{value:'未测试',tone:'amber'},pending:{value:'测试中',tone:'blue'},passed:{value:'连接测试通过',tone:'green'},synthetic_passed:{value:'模拟测试通过',tone:'blue'},failed:{value:'检测失败',tone:'red'},blocked:{value:'测试受阻',tone:'amber'},unknown:{value:'结果未知',tone:'amber'}};
function modelStatus(row:RecordModel):{value:string;tone:Tone}{
 if(row.status==='disabled')return {value:'已停用',tone:'muted'};
 if(row.fields.health==='healthy')return {value:'健康',tone:'green'};
 if(row.fields.health==='failed')return {value:'检测失败',tone:'red'};
 return {value:'未测试',tone:'amber'};
}
function capabilityText(row:RecordModel){const verified=stringList(row.fields.verified_capabilities),claimed=stringList(row.fields.claimed_capabilities);return verified.length?verified.map(modelDisplay).join(' / '):claimed.length?'声明：'+claimed.map(modelDisplay).join(' / '):'未验证';}
function referenceHref(row:RecordModel){return row.module==='agents'?'/agents/'+encodeURIComponent(row.id)+'/model-policy':row.module==='knowledge'?'/resources/knowledge/'+encodeURIComponent(row.id):'/settings/model-policy';}

const reasoningText=(value:unknown)=>typeof value==='string'&&Object.hasOwn(modelReasoningLabels,value)?modelReasoningLabels[value as ModelReasoning]:'未选择（视为不支持推理）';
export function ModelRegistryView({records,loading,error,onReload,selected,onSelect,onTest,onEdit,onImpact,onDelete,onSynchronize,busy,metadataOnly=false,enableAction,connectionStates={}}:{records:RecordModel[];loading:boolean;error:string;onReload:()=>void;selected?:RecordModel;onSelect:(id:string)=>void;onTest:(model:RecordModel)=>void;onEdit:(model:RecordModel)=>void;onImpact:(model:RecordModel)=>void;onDelete?:(model:RecordModel)=>void;onSynchronize:()=>void;busy:boolean;metadataOnly?:boolean;enableAction?:ReactNode;connectionStates?:Record<string,ModelConnectionStatus>}){
 const [query,setQuery]=useState(''),[type,setType]=useState(''),[status,setStatus]=useState(''),[page,setPage]=useState(1);
 const [references,setReferences]=useState<Record<string,RecordModel[]>>({}),[referenceLoading,setReferenceLoading]=useState(true),[referenceError,setReferenceError]=useState('');
 useEffect(()=>{if(metadataOnly){setReferences({});setReferenceLoading(false);setReferenceError('完整引用统计尚未接入；禁用保留历史引用并阻断后续使用。');return;}let active=true;setReferenceLoading(true);setReferenceError('');void Promise.all(records.map(async row=>[row.id,await modelUsage(row)] as const)).then(rows=>{if(active)setReferences(Object.fromEntries(rows));}).catch(reason=>{if(active)setReferenceError(String(reason));}).finally(()=>{if(active)setReferenceLoading(false);});return()=>{active=false;};},[records,metadataOnly]);
 if(loading&&!records.length)return <Skeleton/>;
 if(error&&!records.length)return <ErrorState message={modelError(error)} onRetry={onReload}/>;
 const connection=(row:RecordModel):ModelConnectionStatus=>row.status==='disabled'?{status:'disabled'}:connectionStates[row.id+':'+row.revision]??{status:'loading'};
 const displayStatus=(row:RecordModel)=>metadataOnly?connectionLabels[connection(row).status]:modelStatus(row);
 const filtered=records.filter(row=>(!type||row.fields.type===type)&&(!status||(metadataOnly?connection(row).status===status:status==='disabled'?row.status==='disabled':row.status!=='disabled'&&(status==='unverified'?!['healthy','failed'].includes(String(row.fields.health)):row.fields.health===status)))&&[row.name,row.fields.model_id,row.fields.provider,capabilityText(row)].join(' ').toLocaleLowerCase().includes(query.trim().toLocaleLowerCase()));
 const count=filtered.length,currentPage=Math.min(page,Math.max(1,Math.ceil(count/10))),visible=filtered.slice((currentPage-1)*10,currentPage*10);
 const healthy=metadataOnly?(records.some(row=>['loading','unavailable'].includes(connection(row).status))?'—':records.filter(row=>connection(row).status==='passed').length):records.filter(row=>row.status==='enabled'&&row.fields.health==='healthy').length;
 const selectedReferences=selected?references[selected.id]??[]:[],verified=selected?stringList(selected.fields.verified_capabilities):[];
 const selectedConnection=metadataOnly&&selected?connection(selected):undefined;
 return <div className="model-registry-content">{error&&<Alert tone="red">{modelError(error)}<Button variant="secondary" onClick={onReload}>重新加载</Button></Alert>}
  <section aria-label="模型统计" className="model-registry-metrics">{[['已配置模型',records.length,'全部注册模型'],[metadataOnly?'连接测试通过':'健康模型',healthy,metadataOnly?'当前配置已通过连接测试':'连接可用（合成证据）'],['本地模型',records.filter(row=>row.fields.location==='local').length,'企业内网部署'],['云端模型',records.filter(row=>row.fields.location==='cloud').length,'外部模型服务']].map(([label,value,hint])=><Card key={label}><p className="muted">{label}</p><div><strong>{value}</strong><small className="muted">{hint}</small></div></Card>)}</section>
  <div className="model-registry-columns"><Card className="model-registry-table" title="模型注册表" description="管理模型配置与验证状态。">
   <div className="filter-bar"><Input aria-label="搜索模型" placeholder="搜索名称、模型 ID 或能力…" value={query} onChange={event=>{setQuery(event.target.value);setPage(1);}}/><Select aria-label="模型类型" value={type} onChange={event=>{setType(event.target.value);setPage(1);}}><option value="">全部类型</option>{Object.entries(typeLabels).map(([value,label])=><option key={value} value={value}>{label}</option>)}</Select><Select aria-label="模型状态" value={status} onChange={event=>{setStatus(event.target.value);setPage(1);}}><option value="">全部状态</option>{metadataOnly?Object.entries(connectionLabels).map(([value,label])=><option key={value} value={value}>{label.value}</option>):<><option value="healthy">健康</option><option value="unverified">未测试</option><option value="failed">检测失败</option><option value="disabled">已停用</option></>}</Select><Button variant="secondary" busy={busy} disabled={metadataOnly} onClick={onSynchronize}>同步到网关</Button></div>
   <Table caption="模型注册表" rows={visible} rowKey={row=>row.id} onRowSelect={row=>onSelect(row.id)} selectedRowKey={selected?.id} columns={[
    {key:'name',title:'模型名称',render:row=><button className="link-button model-name" aria-pressed={selected?.id===row.id} onClick={()=>onSelect(row.id)}>{row.name}</button>},
    {key:'type',title:'类型',render:row=>Object.prototype.hasOwnProperty.call(typeLabels,String(row.fields.type))?typeLabels[String(row.fields.type)]:modelDisplay(row.fields.type??'—')},
    {key:'location',title:'位置',render:row=>modelDisplay(row.fields.location??'未指定')},
    {key:'capabilities',title:'能力标签',render:row=><span title={capabilityText(row)}>{capabilityText(row)}</span>},
    {key:'status',title:'状态',render:row=><Badge tone={displayStatus(row).tone}>{displayStatus(row).value}</Badge>},
    {key:'references',title:'引用',render:row=>referenceLoading?'读取中':referenceError?(metadataOnly?'暂未统计':'读取失败'):<button className="link-button" onClick={()=>onSelect(row.id)}>{(references[row.id]??[]).length} 项引用</button>},
   ]}/><Pagination page={currentPage} count={count} pageSize={10} onChange={setPage}/>
  </Card><aside aria-label="模型详情"><Card className="model-registry-detail" title="模型详情">{selected?<>
   <div className="model-detail-name"><h3>{selected.name}</h3><Badge tone={displayStatus(selected).tone}>{displayStatus(selected).value}</Badge></div>
   <dl className="model-detail-fields">
    <div><dt>模型 ID</dt><dd>{String(selected.fields.model_id??'—')}</dd></div>
    <div><dt>基础地址</dt><dd>{String(selected.fields.endpoint??'未配置')}</dd></div>
    <div><dt>凭据引用</dt><dd>{String(selected.fields.credential_ref??'未选择')}</dd></div>
    <div><dt>凭据标识（掩码）</dt><dd aria-label="密钥不可读取">{selected.fields.credential_ref?'••••••••••••••••':'未选择'}</dd></div>
    {metadataOnly&&selected.fields.type==='Embedding'&&<div><dt>文本向量声明维度</dt><dd>{selected.fields.embedding_dimensions||'未配置'}</dd></div>}
    {selected.fields.type==='Chat'&&selected.fields.provider!=='DeepSeek'&&<div><dt>推理参数</dt><dd>{reasoningText(selected.fields.reasoning)}</dd></div>}
    <div><dt>部署位置</dt><dd>{modelDisplay(selected.fields.location??'未指定')}</dd></div>
    <div><dt>声明上下文</dt><dd>{Number(selected.fields.context)>0?Number(selected.fields.context).toLocaleString()+' 词元':'未声明'}</dd></div>
    <div><dt>最近检测</dt><dd>{selectedConnection?(selectedConnection.checkedAt?formatDateTime(selectedConnection.checkedAt):selectedConnection.status==='not_tested'?'未检测':'—'):selected.fields.verified_at?formatDateTime(String(selected.fields.verified_at)):selected.fields.health==='healthy'&&selected.source==='mock'?'合成数据（无检测时间）':'未检测'}</dd></div>
   </dl>
   {selectedConnection?.message&&<p className="muted">{selectedConnection.message}</p>}
   {selected.fields.type==='Chat'&&selected.fields.provider!=='DeepSeek'&&(!selected.fields.reasoning||selected.fields.reasoning==='none')&&<p className="muted">该模型不支持推理，业务分析的产出质量可能下降。</p>}
   {selected.status==='Draft'&&!metadataOnly&&<p className="muted">r{String(selected.fields.model_revision??selected.revision)} 修订草稿 · 既有生产引用不变</p>}
   {!metadataOnly&&<section className="model-inline-evidence"><h3>能力验证</h3>{verified.length?<div className="model-verified-capabilities">{verified.map(key=><span key={key}>✓ <span>{modelDisplay(key)}</span></span>)}</div>:<p className="muted">没有已验证能力</p>}<small className="muted">推理与长上下文：按测试用例验证，不凭接口名称推断。{selected.source==='mock'?' 当前为合成预览证据。':''}</small></section>}
   <h3>被以下策略使用</h3><div className="model-reference-list">{referenceLoading?<p className="muted">正在读取模型引用…</p>:referenceError?<Alert tone="red">{modelError(referenceError)}</Alert>:selectedReferences.length?selectedReferences.map(row=><Link key={row.id} href={referenceHref(row)}>{row.module==='policies'?row.name:row.name+(row.module==='agents'?' / 模型策略':' / 知识索引')}<small>{row.fields.version?'v'+String(row.fields.version)+' · ':''}{modelDisplay(row.status)}</small></Link>):<p className="muted">暂无模型引用</p>}</div>
   <p className="model-credential-note muted">{metadataOnly?'请在编辑配置中填写可选 API 密钥并测试当前配置。':'凭据只显示标识与掩码；更新走凭据管理，不提供明文复制。'}</p>
   {metadataOnly&&selected.status==='disabled'&&<Alert tone="amber">此模型已停用，不能发起连接测试。可通过独立的启用操作恢复模型，或从左侧选择启用中的模型。编辑配置不会解除停用。</Alert>}
   {enableAction&&<div className="model-enable-action">{enableAction}</div>}
   <div className="actions model-detail-actions"><>{!metadataOnly&&<Button variant="secondary" busy={busy} onClick={()=>onTest(selected)}>测试连接</Button>}</><Button onClick={()=>onEdit(selected)}>编辑配置</Button><Button variant="secondary" disabled={metadataOnly&&selected.status==='disabled'} onClick={()=>onImpact(selected)}>查看停用影响</Button>{onDelete&&<Button variant="secondary" onClick={()=>onDelete(selected)}>删除模型</Button>}</div>
  </>:<Empty title="未选择模型"/>}</Card></aside></div>
 </div>;
}
