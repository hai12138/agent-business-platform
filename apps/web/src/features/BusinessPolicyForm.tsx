import {useState} from 'react';
import {decodePolicyDefinition,policyOperations,policyScopes,type PolicyDefinition} from '../data/business-policy-contract';
import type {RecordModel} from '../data/contracts';
import {Alert,Button,Checkbox,Field,Input,Select,Textarea} from '../ui/components';
import {formOfSubjects,type SubjectModel} from '../data/subjects';
import {SubjectPicker} from './SubjectPicker';
export const scopeLabels={all:'全部（仍受当前执行权限限制）',organization:'所在组织',organization_unit:'所在部门',organization_subtree:'所在部门及下级',self_owned:'本人拥有',explicit_resources:'明确资源 ID'};
export function BusinessPolicyForm({initial,roles,blocked,onSubmit}:{initial?:PolicyDefinition;roles:RecordModel[];blocked:boolean;onSubmit:(definition:PolicyDefinition)=>void}){
 const [name,setName]=useState(initial?.name??''),[action,setAction]=useState(initial?.action??'query'),[scope,setScope]=useState(initial?.scope??'self_owned');
 const [operation,setOperation]=useState(initial?.workflow_operation??'start'),[selected,setSelected]=useState(initial?.any_of_roles??[]),[subjects,setSubjects]=useState<SubjectModel[]>(initial?.any_of_subjects??[]),[ids,setIds]=useState(initial?.resource_ids.join('\n')??''),[error,setError]=useState('');
 const unavailable=selected.filter(ref=>!roles.some(r=>r.id===ref.resource_id&&r.fields.version===ref.version));
 const submit=()=>{try{if(unavailable.length)throw new Error('部分原角色版本不可选，请明确移除并重新选择已有角色');const definition=decodePolicyDefinition({name:name.trim(),resource_type:'business_capability',action,scope,any_of_roles:selected,...(subjects.length?{any_of_subjects:subjects}:{}),resource_ids:scope==='explicit_resources'?ids.split(/[\s,，]+/).filter(Boolean):[],...(action==='action'?{workflow_operation:operation}:{})});setError('');onSubmit(definition);}catch(e){setError(e instanceof Error?e.message:'请检查输入');}};
 return <div className="business-policy-form"><p>策略定义只是业务约束，不授予员工执行权限。{initial?'保存会产生新定义版本，保留原启停状态。':'创建后默认为停用，启用需要另行确认。'}</p>
 <fieldset disabled={blocked}><legend>{initial?'修订定义':'新策略定义'}</legend>
 <Field label="策略名称" required><Input value={name} maxLength={160} onChange={e=>setName(e.target.value)}/></Field>
 <Field label="能力类型"><Select value={action} onChange={e=>setAction(e.target.value as PolicyDefinition['action'])}><option value="query">查询</option><option value="action">执行动作</option></Select></Field>
 {action==='action'&&<Field label="工作流操作"><Select value={operation} onChange={e=>setOperation(e.target.value as typeof operation)}>{policyOperations.map(op=><option key={op} value={op}>{op}</option>)}</Select></Field>}
 <fieldset><legend>已有业务角色（选择精确版本，不新建或分配角色）</legend>{roles.map(role=><div key={role.id}><Checkbox label={role.name+' · '+String(role.fields.version)} checked={selected.some(ref=>ref.resource_id===role.id&&ref.version===role.fields.version)} onChange={e=>setSelected([...selected.filter(ref=>ref.resource_id!==role.id),...(e.target.checked?[{resource_id:role.id,version:String(role.fields.version)}]:[])])}/><small>{role.id}</small></div>)}{!roles.length&&<p>暂无可读且有效的角色，请联系角色管理员。</p>}{unavailable.map(ref=><p key={ref.resource_id}>原引用不可选：{ref.resource_id} · {ref.version} <Button variant="secondary" onClick={()=>setSelected(selected.filter(r=>r.resource_id!==ref.resource_id))}>移除此原角色引用</Button></p>)}</fieldset>
 <fieldset><legend>或按人员 / 部门指定（无需角色）</legend><SubjectPicker form={formOfSubjects(subjects)} allowLeader={false} disabled={blocked} onChange={(_form,next)=>setSubjects(next)}/></fieldset>
 <Field label="数据范围"><Select value={scope} onChange={e=>setScope(e.target.value as PolicyDefinition['scope'])}>{policyScopes.map(s=><option key={s} value={s}>{scopeLabels[s]}</option>)}</Select></Field>
 {scope==='explicit_resources'&&<Field label="明确资源 ID" hint="每行一个 UUID，最多 200 个。"><Textarea value={ids} maxLength={7400} onChange={e=>setIds(e.target.value)}/></Field>}
 </fieldset>{error&&<Alert tone="amber">{error}</Alert>}<Button disabled={blocked} onClick={submit}>{initial?'保存新定义版本':'创建停用策略'}</Button></div>;
}
