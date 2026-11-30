import {useEffect,useMemo,useRef,useState,useSyncExternalStore} from 'react';
import {access,accessToken} from '../data/access';
import {proposalDefinition,realBlueprint} from '../data/business-api';
import {emptyRuntimeRoleInput,runtimeRoleScopes,type RuntimeRoleInput} from '../data/runtime-role-authoring';
import type {RecordModel} from '../data/contracts';
import {platform} from '../data/service';
import {Alert,Button,Modal} from '../ui/components';
import {formOfSubjects} from '../data/subjects';
import {SubjectPicker} from './SubjectPicker';
import {RuntimeRoleAuthoringController} from './runtime-role-authoring-controller';
import {actionLabels} from './RuntimeInteraction';

export function RuntimeRoleScopeForm({record,nodeId,roles,input,onChange,disabled}:{record:RecordModel;nodeId:string;roles:RecordModel[];input:RuntimeRoleInput;onChange:(value:RuntimeRoleInput)=>void;disabled:boolean}){
 const scopes=runtimeRoleScopes(realBlueprint(record),nodeId);
 return <fieldset className="form-layout business-capability-form spaced" disabled={disabled}>{scopes.length?scopes.map(scope=><section key={scope.key}><h3>{scope.key==='assignment'?'候选人员范围':(actionLabels[scope.key.slice(7) as keyof typeof actionLabels]??scope.key.slice(7))+' · 目标人员范围'}</h3>{scope.roleIds.length>0&&<Alert tone="amber" title="旧版业务角色（业务角色已下线）">{scope.roleIds.map(id=>roles.find(role=>role.id===id)?.name??'已不可读的角色').join('、')}；指定人员或部门后将替换这些角色，未改动时保持原样。</Alert>}<p>保留组织范围：{scope.organizationUnitIds.join('、')||'无额外组织限制'}</p><p>{scope.key==='assignment'?'处理人员 / 部门 / 部门负责人':'目标人员 / 部门'}：</p><SubjectPicker form={formOfSubjects(input.scopes.find(value=>value.key===scope.key)?.subjects)} allowLeader={scope.key==='assignment'} disabled={disabled} onChange={(_form,subjects)=>onChange({...input,scopes:input.scopes.map(value=>value.key===scope.key?{...value,subjects,roleIds:subjects.length?[]:scope.roleIds}:value)})}/></section>):<Alert>此节点没有已声明的候选或目标范围，本入口不能新增范围。</Alert>}</fieldset>;
}
export function RuntimeRoleProposalReview({proposal}:{proposal:RecordModel}){
 const definition=proposalDefinition(proposal);
 return <><p className="formal-code">提案 {proposal.id} · 基础修订 {proposal.revision}</p><Alert title="审阅完整差异">{definition.interview.statement} 确认仅更新当前草稿；冻结、发布和人员授权仍分别办理。</Alert>{definition.diff.map((part,index)=><section key={part.section+':'+index}><h3>{part.section==='runtime_definition'?'任务运行定义':part.section==='workflow'?'流程工件定义':part.section}</h3><div className="formal-diff spaced"><div><h4>原定义</h4><pre className="formal-code" style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{part.before}</pre></div><div><h4>变更后</h4><pre className="formal-code" style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{part.after}</pre></div></div></section>)}</>;
}
export function RuntimeRoleEditor({business,nodeId,onClose,onSaved}:{business:RecordModel;nodeId:string;onClose:()=>void;onSaved:()=>void}){
 const identity=useSyncExternalStore(accessToken.subscribe,accessToken.sessionSnapshot,accessToken.sessionSnapshot);
 return <RuntimeRoleEditorSession key={business.id+':'+nodeId+':'+identity} business={business} nodeId={nodeId} onClose={onClose} onSaved={onSaved}/>;
}
function RuntimeRoleEditorSession({business,nodeId,onClose,onSaved}:{business:RecordModel;nodeId:string;onClose:()=>void;onSaved:()=>void}){
 const controller=useMemo(()=>new RuntimeRoleAuthoringController(business,nodeId,platform.http.businesses,access),[business.id,nodeId]);
 const state=useSyncExternalStore(controller.subscribe,controller.snapshot,controller.snapshot);
 useSyncExternalStore(accessToken.subscribe,accessToken.availabilitySnapshot,accessToken.availabilitySnapshot);
 const callback=useRef(onSaved);callback.current=onSaved;
 const [input,setInput]=useState(()=>emptyRuntimeRoleInput(business,nodeId));
 useEffect(()=>{controller.activate();void controller.read();return()=>controller.dispose();},[controller]);
 useEffect(()=>{if(state.saved)callback.current();},[state.saved]);
 const blocked=state.busy||!!state.pending||!state.ready||!accessToken.isAvailable(),proposal=state.proposal,pendingProposal=proposal?.status==='Needs Confirmation',canWrite=!blocked&&!state.conflict&&!pendingProposal;
 const node=realBlueprint(state.business).workflow?.nodes.find(node=>node.id===nodeId);
 return <Modal open title="节点处理人与目标人员" scrollBody width={850} dismissible={!state.busy} onClose={onClose} footer={<><Button variant="secondary" disabled={state.busy} onClick={onClose}>关闭</Button>{pendingProposal?<><Button variant="secondary" disabled={blocked||!state.rights?.confirm} onClick={()=>void controller.finish(false)}>拒绝处理人提案</Button><Button disabled={blocked||state.conflict||!state.rights?.confirm||proposal.revision!==state.business.revision} onClick={()=>void controller.finish(true)}>确认处理人变更</Button></>:<Button busy={state.busy} disabled={!canWrite||!state.rights?.propose} onClick={()=>void controller.propose(input)}>生成处理人变更提案</Button>}</>}>
 <p>{state.business.name} · {node?.name??nodeId} · 草稿修订 {state.business.revision}</p><p className="formal-code">节点 {nodeId}</p>

 {state.message&&<Alert tone={state.saved?'green':'amber'}>{state.message}</Alert>}
 {!accessToken.isAvailable()&&<Alert tone="amber">会话暂不可用，输入保留。同一人员续期后可继续读取。</Alert>}
 <Button variant="secondary" disabled={state.busy||!accessToken.isAvailable()} onClick={()=>void controller.read()}>{state.pending?'读取原提案与确认结果':'读取当前草稿与修订历史'}</Button>
 {state.conflict&&<Alert tone="amber">草稿已变化；原输入保留。读取最新事实后重新核对，不会自动提交。</Alert>}
 {pendingProposal?<RuntimeRoleProposalReview proposal={proposal}/>:<><RuntimeRoleScopeForm record={state.business} nodeId={nodeId} roles={state.roles} input={input} onChange={setInput} disabled={!canWrite}/>{state.proposals.filter(row=>row.status==='Needs Confirmation').map(row=><p key={row.id}>已有运行定义提案 · 修订 {row.revision}<Button variant="secondary" disabled={blocked} onClick={()=>controller.select(row)}>审阅已有运行提案</Button></p>)}</>}
 </Modal>;
}
