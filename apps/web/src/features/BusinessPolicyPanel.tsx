import { formatDateTime } from '../ui/datetime';
import {useEffect,useMemo,useState,useSyncExternalStore} from 'react';
import {access,accessToken} from '../data/access';
import {BusinessPolicyRepository} from '../data/business-policy-api';
import type {PolicyDefinition} from '../data/business-policy-contract';
import type {RecordModel} from '../data/contracts';
import {platform} from '../data/service';
import {Alert,Button,Card,Field,Input,Modal} from '../ui/components';
import {BusinessPolicyController} from './business-policy-controller';
import {BusinessPolicyForm,scopeLabels} from './BusinessPolicyForm';
import {BusinessPolicySelection} from './BusinessPolicySelection';
import './business-policy.css';
function Definition({definition}:{definition:PolicyDefinition}){return <dl><dt>名称</dt><dd>{definition.name}</dd><dt>动作 / 数据范围</dt><dd>{definition.action} {definition.workflow_operation??''} / {scopeLabels[definition.scope]}</dd><dt>固定角色引用</dt><dd>{definition.any_of_roles.map(r=><p key={r.resource_id}>{r.resource_id} · {r.version}</p>)}</dd>{definition.resource_ids.length>0&&<><dt>明确资源 ID</dt><dd>{definition.resource_ids.join('、')}</dd></>}</dl>;}
function PolicySession({record,onSaved,active}:{record:RecordModel;onSaved:()=>void;active:boolean}){
 const controller=useMemo(()=>new BusinessPolicyController(new BusinessPolicyRepository(platform.http,record.id),platform.http.businesses,access),[record.id]);
 useEffect(()=>{controller.activate();return()=>controller.dispose();},[controller]);
 const state=useSyncExternalStore(controller.subscribe,controller.snapshot,controller.snapshot);
 useSyncExternalStore(accessToken.subscribe,accessToken.availabilitySnapshot,accessToken.availabilitySnapshot);
 const [dirty,setDirty]=useState(false);
 const [open,setOpen]=useState(false),[view,setView]=useState<'list'|'detail'|'create'|'revise'|'impact'|'select'>('list'),[query,setQuery]=useState(''),[definition,setDefinition]=useState<PolicyDefinition>();
 const available=accessToken.isAvailable(),blocked=state.busy||!!state.pending||!available,detail=state.detail;
 const close=()=>{if(!state.busy){setOpen(false);if(dirty&&!state.pending){setDirty(false);onSaved();}}};
 const saved=()=>{setDirty(true);void controller.refreshBusiness();};
 const select=async(id:string,version?:number)=>{await controller.select(id,version);setView('detail');};
 const edit=async(revise:boolean)=>{if(revise&&detail){setDefinition(detail.selected.definition);}else setDefinition(undefined);setView(revise?'revise':'create');await controller.loadRoles();};
 const submit=async(value:PolicyDefinition)=>{await controller.mutate({operation:view==='revise'?'revise':'create',...(view==='revise'?{head:detail?.head}:{}),definition:value});if(!controller.snapshot().pending&&!controller.snapshot().conflict&&controller.snapshot().message==='操作已提交成功。')setView('detail');};
 if(!active&&!open)return null;
 return <div hidden={!active} className="business-policy" onKeyDown={event=>{
  if(event.key!=='Tab'||!open)return;const dialog=event.currentTarget.querySelector('dialog[open]');if(!dialog)return;
  const elements=[...dialog.querySelectorAll<HTMLElement>('button:not(:disabled),input:not(:disabled),select:not(:disabled),textarea:not(:disabled),a[href]')].filter(el=>el.getClientRects().length>0);
  const first=elements[0],last=elements.at(-1);if(event.shiftKey&&document.activeElement===first){event.preventDefault();last?.focus();}else if(!event.shiftKey&&document.activeElement===last){event.preventDefault();first?.focus();}
 }}><Card title="业务权限策略" description="管理业务策略与引用版本。">
 <Button variant="secondary" disabled={!available} onClick={()=>{setOpen(true);if(!state.pending){setView('list');void controller.open();}}}>管理业务权限策略</Button>
 {state.pending&&<Alert tone="amber">有请求结果待核实，请打开管理窗口读取结果后继续。</Alert>}
 </Card><Modal open={open&&active} title="业务权限策略" onClose={close} dismissible={!state.busy} width={840} footer={<Button variant="secondary" disabled={state.busy} onClick={close}>关闭</Button>}>
 <div className="business-policy">
 {!available&&<Alert tone="amber">会话暂不可用，输入和请求编号已保留。请恢复登录。</Alert>}
 {state.message&&<Alert tone="amber">{state.message}</Alert>}{state.busy&&<p role="status">正在核验当前权限及业务状态…</p>}
 {state.pending&&<section><p>结果待核实，仅可读取。</p>{state.pending==='model'?<Button disabled={state.busy||!available} onClick={()=>void controller.readModel()}>读取当前业务和提案</Button>:<><p>原请求编号：{state.pending.key}</p><Button disabled={state.busy||!available} onClick={()=>void controller.readReceipt()}>读取原请求回执</Button></>}</section>}
 {state.conflict&&<Alert tone="amber">当前状态已变化，输入保留。{view!=='select'&&detail?<Button variant="secondary" disabled={blocked} onClick={()=>void controller.refreshHead()}>重新读取当前策略</Button>:<Button variant="secondary" disabled={blocked} onClick={()=>void (view==='select'?controller.refreshBusiness():controller.refreshCreation())}>重新读取当前业务</Button>}请检查后重新明确提交。</Alert>}
 <nav aria-label="策略管理操作"><Button variant="secondary" disabled={blocked} onClick={()=>{setView('list');void controller.open(query);}}>策略列表</Button><Button variant="secondary" disabled={blocked||!state.rights?.create} onClick={()=>void edit(false)}>新建策略</Button><Button variant="secondary" disabled={blocked||record.status!=='Draft'||!state.rights} onClick={()=>{setView('select');void controller.loadCandidates();}}>配置需求与能力引用</Button></nav>
 {view==='list'&&<><Field label="搜索策略名称或 ID"><Input value={query} maxLength={160} disabled={blocked} onChange={e=>setQuery(e.target.value)} onKeyDown={e=>{if(e.key==='Enter'&&!e.nativeEvent.isComposing){e.preventDefault();void controller.open(query);}}}/></Field><Button variant="secondary" disabled={blocked} onClick={()=>void controller.open(query)}>搜索策略</Button>{state.rights&&!state.items.length&&<p>暂无当前可读的策略。</p>}{state.items.map(item=><section key={item.head.id}><h3>{item.name}</h3><p>{item.head.id} · 当前定义 v{item.head.current_version} · {item.head.enabled?'已启用':'已停用'}</p><Button variant="secondary" disabled={blocked} onClick={()=>void select(item.head.id)}>查看策略</Button></section>)}</>}
 {view==='detail'&&detail&&<><h3>{detail.selected.definition.name}</h3><p>策略 ID：{detail.head.id}</p><p>正在查看定义 v{detail.selected.version}；当前定义 v{detail.head.current_version} · 当前状态{detail.head.enabled?'已启用':'已停用'} · etag {detail.head.etag}</p><Definition definition={detail.selected.definition}/><p>创建人：{detail.selected.created_by} · {formatDateTime(detail.selected.created_at)}</p>
 <Button disabled={blocked||!state.rights?.revise||detail.selected.version!==detail.head.current_version} onClick={()=>void edit(true)}>修订当前定义</Button><Button variant="secondary" disabled={blocked||!(detail.head.enabled?state.rights?.disable:state.rights?.enable)} onClick={()=>{setView('impact');void controller.loadImpact();}}>查看{detail.head.enabled?'停用':'启用'}影响</Button>
 <h3>只读历史</h3>{state.history.map(v=><p key={v.version}>v{v.version} · {v.definition.name} <Button variant="secondary" disabled={blocked} onClick={()=>void select(detail.head.id,v.version)}>查看定义 v{v.version}</Button></p>)}</>}
 {(view==='create'||view==='revise')&&<BusinessPolicyForm key={view+(view==='revise'?detail?.head.id:'')} initial={definition} roles={state.roles} blocked={blocked||state.conflict||!(view==='create'?state.rights?.create:state.rights?.revise)} onSubmit={value=>void submit(value)}/>}
 {view==='impact'&&<><Alert tone="amber">启停影响本策略的全部版本，包括当前未显示或无权查看的引用。启用不增加执行权限。</Alert>{state.impact?<><p>当前 etag：{state.impact.head.etag} · {state.impact.head.enabled?'已启用':'已停用'}</p>{state.impact.items.map(i=><p key={i.business_version_id+':'+i.policy_version}>业务版本 {i.business_version_id} · 策略 v{i.policy_version} · {i.release_state}</p>)}{!state.impact.items.length&&<p>当前没有可显示的引用。</p>}<Button variant="secondary" disabled={blocked} onClick={()=>void controller.loadImpact()}>重新读取影响</Button><Button variant={state.impact.head.enabled?'danger':'primary'} disabled={blocked||state.conflict||!(state.impact.head.enabled?state.rights?.disable:state.rights?.enable)} onClick={()=>void controller.mutate({operation:state.impact!.head.enabled?'disable':'enable',head:state.impact!.head})}>确认{state.impact.head.enabled?'停用':'启用'}全部版本</Button></>:<p>请先完整读取当前影响。</p>}</>}
 {view==='select'&&<BusinessPolicySelection record={state.business??record} controller={controller} state={state} blocked={blocked||state.conflict} onSaved={saved}/>}
 </div></Modal></div>;
}
export function BusinessPolicyPanel({record,onSaved,active=true}:{record:RecordModel;onSaved:()=>void;active?:boolean}){
 const identity=useSyncExternalStore(accessToken.subscribe,accessToken.sessionSnapshot,accessToken.sessionSnapshot);
 return record.source==='api'?<PolicySession key={record.id+':'+identity} record={record} onSaved={onSaved} active={active}/>:null;
}
