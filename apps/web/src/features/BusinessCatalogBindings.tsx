import {useState} from 'react';
import {realBlueprint} from '../data/business-api';
import {isCatalogKind, type CatalogKind} from '../data/business-catalog';
import type {Requirement, ResourceBinding} from '../data/business-modeling-contract';
import type {RecordModel} from '../data/contracts';
import {Alert,Button,Card,Empty,Field,Input,Modal,Radio} from '../ui/components';
import {useBusinessCatalogBinding} from './useBusinessCatalogBinding';
import './business-catalog-bindings.css';

const label=(kind:CatalogKind)=>kind==='model'?'模型':'出域策略';
type BindingState=ReturnType<typeof useBusinessCatalogBinding>;
export function BusinessCatalogPicker({kind,need,state,open,onClose}:{kind:CatalogKind;need:Requirement;state:BindingState;open:boolean;onClose:()=>void}){
 const blocked=state.pending||state.busy||!state.available;
 return <Modal open={open} title={'选择已有'+label(kind)} dismissible={!state.busy} onClose={onClose} footer={<>
  <Button variant="secondary" disabled={state.busy} onClick={onClose}>{state.pending?'关闭':'取消'}</Button>
  <Button disabled={blocked||state.phase!=='ready'||!state.choice} busy={state.phase==='saving'} onClick={()=>void state.confirm()}>确认绑定</Button>
 </>}><div className="business-catalog-binding">
  <p>{need.description}</p><p className="muted">来源：平台资源目录。请选择精确修订；引用本身不授予调用或出域权限。</p>
  {!state.available&&<Alert tone="amber">会话暂不可用，选择已保留，请恢复登录后继续。</Alert>}
  <Field label={kind==='model'?'搜索模型名称':'搜索出域策略 ID'}><Input value={state.query} maxLength={160} disabled={blocked} onChange={event=>state.setQuery(event.target.value)} onKeyDown={event=>{if(event.key==='Enter'&&!event.nativeEvent.isComposing){event.preventDefault();void state.search();}}}/></Field>
  <Button variant="secondary" disabled={blocked} onClick={()=>void state.search()}>搜索已有资源</Button>
  {state.phase==='loading'&&<p role="status">正在读取当前资源与业务状态…</p>}
  {state.message&&<Alert tone={state.phase==='done'?'green':'amber'}>{state.message}</Alert>}
  {state.phase==='ready'&&!state.rows.length&&<Empty title="暂无可选资源" description="没有匹配且可引用的当前资源。可修改搜索条件，或联系资源管理员核对启用状态和读取权限。"/>}
  {!!state.rows.length&&<fieldset className="business-catalog-options" disabled={blocked}><legend>选择一个已有{label(kind)}（不默认选择）</legend>{state.rows.map(row=><div key={row.id} className="business-catalog-option"><Radio name={'resource-'+need.id} label={row.name+' · 修订 '+row.fields.version} checked={state.choice===row.id} onChange={()=>state.choose(row.id)}/><small className="formal-code">资源 ID：{row.id}</small></div>)}</fieldset>}
  {(state.pending||state.phase==='stale'||state.phase==='error')&&<Button variant="secondary" disabled={state.busy||!state.available} onClick={()=>void state.readCurrent()}>读取当前业务</Button>}
 </div></Modal>;
}
function CatalogRequirement({record,need,binding,onSaved}:{record:RecordModel;need:Requirement&{kind:CatalogKind};binding?:ResourceBinding;onSaved:()=>void}){
 const [opened,setOpened]=useState(''),key=record.id+':'+record.revision+':'+need.id;
 const state=useBusinessCatalogBinding(record,need,()=>{setOpened('');onSaved();});
 const readonly=record.status!=='Draft';
 const close=()=>{if(state.busy)return;state.cancel();setOpened('');};
 return <section className="business-catalog-requirement" aria-label={label(need.kind)+'需求'}>
  <h3>{label(need.kind)} · {need.description}</h3>
  {binding?<p className="formal-code">当前绑定：{binding.reference.resource_id} · 修订 {binding.reference.version}</p>:<p>尚未绑定已有资源。</p>}
  {!need.confirmed&&<p>请先确认业务分析提案，再选择已有资源。</p>}
  {readonly&&<p>当前版本只读。</p>}
  <Button variant="secondary" disabled={readonly||!need.confirmed||state.busy||!state.available} onClick={()=>{setOpened(key);if(!state.pending)void state.search();}}>选择已有{label(need.kind)}</Button>
  {state.pending&&opened!==key&&<Alert tone="amber">上次绑定结果待核查。<Button variant="secondary" disabled={state.busy||!state.available} onClick={()=>void state.readCurrent()}>读取当前业务</Button></Alert>}
  <BusinessCatalogPicker kind={need.kind} need={need} state={state} open={opened===key} onClose={close}/>
 </section>;
}
export function BusinessCatalogBindings({record,onSaved}:{record:RecordModel;onSaved:()=>void}){
 if(record.source!=='api')return null;
 const blueprint=realBlueprint(record),needs=blueprint.requirements.filter((need):need is Requirement&{kind:CatalogKind}=>isCatalogKind(need.kind));
 if(!needs.length)return null;
 return <Card title="模型与出域策略依赖" description="绑定平台已有资源；准备状态由服务重新检查。" className="business-catalog-binding">{needs.map(need=><CatalogRequirement key={record.id+':'+need.id} record={record} need={need} binding={blueprint.bindings.find(binding=>binding.requirement_id===need.id)} onSaved={onSaved}/>)}</Card>;
}
