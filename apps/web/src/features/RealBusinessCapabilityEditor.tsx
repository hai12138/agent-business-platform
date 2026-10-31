import {useEffect,useMemo,useRef,useState,useSyncExternalStore} from 'react';
import {access,accessToken,type DataScope} from '../data/access';
import {proposalDefinition,realBlueprint} from '../data/business-api';
import {capabilityFields,capabilityOperationLabels,capabilityScopeLabels,type CapabilityDraftInput,type CapabilityOperation} from '../data/business-capability-authoring';
import type {CapabilityDeclaration,CapabilityDeclarationV4} from '../data/business-modeling-contract';
import type {RecordModel} from '../data/contracts';
import {platform} from '../data/service';
import type {RuntimeActionName} from '../data/workflow-runtime-contract';
import {Alert,Button,Checkbox,Field,Input,Modal,Select,Textarea} from '../ui/components';
import {CapabilityAuthoringController} from './business-capability-authoring-controller';
import {actionLabels} from './RuntimeInteraction';

function fresh(capability?:CapabilityDeclaration|CapabilityDeclarationV4):CapabilityDraftInput {
 const requirement=capability?.authorization_requirement;
 return {id:capability?.id??crypto.randomUUID(),name:capability?.name??'',version:'',semantics:capability?.semantics??'',sideEffects:capability?.side_effects??'',operation:'',nodeId:'',taskAction:requirement?.workflow_operation&&requirement.workflow_operation!=='start'?requirement.workflow_operation:'',inputFields:capability?.input_fields??[],outputFields:capability?.output_fields??[],roles:requirement?.any_of_roles??[],scope:requirement?.scope??''};
}
export function CapabilityDeclarationReview({capability,record}:{capability:CapabilityDeclaration|CapabilityDeclarationV4;record:RecordModel}){
 const blueprint=realBlueprint(record),requirement=capability.authorization_requirement;
 const fields=(ids:string[])=>ids.map(id=>(blueprint.fields.find(f=>f.id===id)?.name??'已有字段')+'（'+id+'）').join('、')||'无业务字段';
 return <section><h4>{capability.name} · {capability.kind==='Query'?'查询':'操作'} · {capability.version}</h4><p className="formal-code">{capability.id}</p><p>{capability.semantics}</p><p>副作用：{capability.side_effects} · {capability.intent==='async'?'异步':'同步'}</p><p>输入：{fields(capability.input_fields)}</p><p>输出：{fields(capability.output_fields)}</p>{requirement?<><p>要求角色：{requirement.any_of_roles.map(ref=>ref.resource_id+' @ '+ref.version).join('、')}</p><p>范围：{capabilityScopeLabels[requirement.scope]} {requirement.resource_ids.join('、')}</p><p>动作：{requirement.action}{requirement.workflow_operation?' / '+(requirement.workflow_operation==='start'?'发起业务实例':actionLabels[requirement.workflow_operation]):''}</p></>:<p>原授权引用：{capability.authorization?.resource_id} @ {capability.authorization?.version}</p>}<p>能力依赖：{capability.capability_requirement_ids.join('、')||'无额外企业能力需求'}</p></section>;
}
export function RealBusinessCapabilityEditor({business,onClose,onSaved}:{business:RecordModel;onClose:()=>void;onSaved:()=>void}){
 const identity=useSyncExternalStore(accessToken.subscribe,accessToken.sessionSnapshot,accessToken.sessionSnapshot);
 return <CapabilityEditorSession key={business.id+':'+identity} business={business} onClose={onClose} onSaved={onSaved}/>;
}
function CapabilityEditorSession({business,onClose,onSaved}:{business:RecordModel;onClose:()=>void;onSaved:()=>void}){
 const controller=useMemo(()=>new CapabilityAuthoringController(business,platform.http.businesses,access),[business.id]);
 const state=useSyncExternalStore(controller.subscribe,controller.snapshot,controller.snapshot);
 useSyncExternalStore(accessToken.subscribe,accessToken.availabilitySnapshot,accessToken.availabilitySnapshot);
 const callback=useRef(onSaved);callback.current=onSaved;
 useEffect(()=>{controller.activate();void controller.read();return()=>controller.dispose();},[controller]);
 useEffect(()=>{if(state.saved){callback.current();setSelected('');setInput(fresh());}},[state.saved]);
 const [input,setInput]=useState<CapabilityDraftInput>(()=>fresh()),[selected,setSelected]=useState('');
 const blueprint=realBlueprint(state.business),supported=['4','5'].includes(blueprint.schema_version),blocked=state.busy||!!state.pending||!accessToken.isAvailable(),proposal=state.proposal;
 const pendingProposal=proposal?.status==='Needs Confirmation',canWrite=!blocked&&!state.conflict&&!pendingProposal&&supported;
 const node=blueprint.runtime_definition?.human_tasks.find(n=>n.node_id===input.nodeId),needsNode=input.operation==='task'||input.operation==='task_action';
 const edit=(patch:Partial<CapabilityDraftInput>)=>setInput(previous=>({...previous,...patch}));
 const changeOperation=(operation:CapabilityOperation|'')=>edit({operation,nodeId:'',taskAction:'',inputFields:[],outputFields:[]});
 const fieldList=(direction:'input'|'output')=>{const values=direction==='input'?input.inputFields:input.outputFields,options=capabilityFields(blueprint,input.operation,input.nodeId,direction);return <div>{options.map(field=><Checkbox key={field.id} label={field.name+' · '+field.id} checked={values.includes(field.id)} onChange={event=>edit({[direction==='input'?'inputFields':'outputFields']:event.target.checked?[...values,field.id]:values.filter(id=>id!==field.id)})}/>)}{!options.length&&<p>此映射没有可选业务{direction==='input'?'输入':'输出'}字段。</p>}{values.filter(id=>!options.some(f=>f.id===id)).length>0&&<Alert tone="amber">原字段不适用于当前映射，请重新选择执行绑定。</Alert>}</div>;};
 const declarations=proposal?proposalDefinition(proposal).proposed.capabilities:[];
 return <Modal open title="创建业务能力新版本" width={760} dismissible={!state.busy} onClose={onClose} footer={<><Button variant="secondary" disabled={state.busy} onClick={onClose}>取消</Button>{pendingProposal?<><Button variant="secondary" disabled={blocked||!state.rights?.confirm} onClick={()=>void controller.finish(false)}>拒绝此提案</Button><Button disabled={blocked||!state.rights?.confirm||proposal.revision!==state.business.revision} onClick={()=>void controller.finish(true)}>确认能力声明变更</Button></>:<Button busy={state.busy} disabled={!canWrite||!state.rights?.propose} onClick={()=>void controller.propose(input)}>保存能力草稿提案</Button>}</>}>
 <p className="muted">{state.business.name} · 当前修订 {state.business.revision}；旧冻结版本及智能体引用保持不变。</p>
 {state.message&&<Alert tone={state.saved?'green':'amber'}>{state.message}</Alert>}
 {!accessToken.isAvailable()&&<Alert tone="amber">会话暂不可用，普通输入保留；同一身份续期后可继续读取。</Alert>}
 {!supported&&<Alert tone="amber">当前定义不支持明确授权要求；不会自动升级旧蓝图。</Alert>}
 <Button variant="secondary" disabled={state.busy||!accessToken.isAvailable()} onClick={()=>void controller.read()}>{state.pending?'读取原请求与当前业务':'重新读取当前业务与角色'}</Button>
 {state.conflict&&<Alert tone="amber">业务已变化，输入保留。请重新读取，核对最新修订后明确提交。</Alert>}
 {pendingProposal?<><Alert title="审阅能力声明差异">{proposal.description}。确认会生成新业务修订，不执行或发布业务。</Alert><p>提案 {proposal.id} · 基础修订 {proposal.revision}</p>{proposal.revision!==state.business.revision&&<Alert tone="amber">提案基于旧修订，禁止确认。请拒绝后按当前修订重新生成。</Alert>}<div className="formal-diff spaced"><div><h3>当前能力声明</h3>{blueprint.capabilities.length?blueprint.capabilities.map(c=><CapabilityDeclarationReview key={c.id} capability={c} record={state.business}/>):<p>无能力声明</p>}</div><div><h3>变更后能力声明</h3>{declarations.map(c=><CapabilityDeclarationReview key={c.id} capability={c} record={state.business}/>)}</div></div></>:<>
 <fieldset className="form-layout spaced business-capability-form" disabled={!canWrite}>
 <Field label="能力草稿"><Select aria-label="选择能力草稿" value={selected} onChange={event=>{const id=event.target.value;setSelected(id);setInput(fresh(blueprint.capabilities.find(c=>c.id===id)));}}><option value="">新增明确声明</option>{blueprint.capabilities.map(c=><option key={c.id} value={c.id}>{c.name} · 当前 {c.version}</option>)}</Select></Field>
 <Field label="能力名称" required><Input aria-label="能力名称" maxLength={160} value={input.name} onChange={event=>edit({name:event.target.value})}/></Field>
 <Field label="能力编码" hint="稳定能力 ID；当前业务中保持不变。"><Input aria-label="能力编码" readOnly value={input.id}/></Field>
 <Field label="新版本" required><Input aria-label="新版本" maxLength={80} value={input.version} onChange={event=>edit({version:event.target.value})}/></Field>
 <Field label="业务含义" required><Textarea aria-label="业务含义" maxLength={2000} value={input.semantics} onChange={event=>edit({semantics:event.target.value})}/></Field>
 <Field label="副作用" required><Input aria-label="副作用" maxLength={2000} value={input.sideEffects} onChange={event=>edit({sideEffects:event.target.value})}/></Field>
 <Field label="执行绑定" required><div><Select aria-label="执行绑定" value={input.operation} onChange={event=>changeOperation(event.target.value as CapabilityOperation|'')}><option value="">选择已有查询或操作</option>{Object.entries(capabilityOperationLabels).map(([key,label])=><option key={key} value={key}>{label}</option>)}</Select>{needsNode&&<Select aria-label="人员任务节点" value={input.nodeId} onChange={event=>edit({nodeId:event.target.value,taskAction:'',inputFields:[],outputFields:[]})}><option value="">选择已有人员任务节点</option>{blueprint.runtime_definition?.human_tasks.map(n=><option key={n.node_id} value={n.node_id}>{blueprint.workflow?.nodes.find(w=>w.id===n.node_id)?.name??n.node_id} · {n.node_id}</option>)}</Select>}{input.operation==='task_action'&&<Select aria-label="任务动作" value={input.taskAction} onChange={event=>edit({taskAction:event.target.value as RuntimeActionName})}><option value="">选择此节点已声明的动作</option>{node?.actions.map(a=><option key={a.action} value={a.action}>{actionLabels[a.action]}</option>)}</Select>}<small>这里只声明契约；冻结后还需为候选确认精确映射。</small></div></Field>
 <Field label="输入契约">{fieldList('input')}</Field><Field label="输出契约">{fieldList('output')}</Field>
 <Field label="权限与前置条件" required><div><p>选择已有业务角色精确版本；不会授予执行权限。</p>{state.roles.map(role=><div key={role.id}><Checkbox label={role.name+' · '+String(role.fields.version)} checked={input.roles.some(r=>r.resource_id===role.id&&r.version===role.fields.version)} onChange={event=>edit({roles:[...input.roles.filter(r=>r.resource_id!==role.id),...(event.target.checked?[{resource_id:role.id,version:String(role.fields.version)}]:[])]})}/><small>{role.id}</small></div>)}{!state.roles.length&&<p>暂无当前可读的可用业务角色。</p>}{input.roles.filter(ref=>!state.roles.some(r=>r.id===ref.resource_id&&r.fields.version===ref.version)).map(ref=><p key={ref.resource_id}>原角色版本不可用：{ref.resource_id} @ {ref.version}<Button variant="secondary" onClick={()=>edit({roles:input.roles.filter(r=>r.resource_id!==ref.resource_id)})}>移除此原角色引用</Button></p>)}<Select aria-label="权限范围" value={input.scope} onChange={event=>edit({scope:event.target.value as DataScope|''})}><option value="">明确选择权限范围</option>{Object.entries(capabilityScopeLabels).map(([value,label])=><option key={value} value={value}>{label}</option>)}</Select>{input.scope==='explicit_resources'&&<p className="formal-code">明确能力资源 ID：{input.id}</p>}<small>当前角色授权、实例关系、节点规则和状态仍由服务端检查；缺少事实时拒绝。</small></div></Field>
 </fieldset>
 {state.proposals.filter(p=>p.status==='Needs Confirmation').map(p=><p key={p.id}>已有能力提案 · 修订 {p.revision} <Button variant="secondary" disabled={blocked} onClick={()=>controller.select(p)}>审阅已有能力提案</Button></p>)}
 </>}
 <Alert title="必须通过业务 / 集成 / 权限验证">字段、权限、规则和依赖变化需要审阅；保存提案不冻结、不发布，不替换既有智能体版本或迁移实例。</Alert>
 </Modal>;
}
