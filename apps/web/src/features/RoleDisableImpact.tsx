import { useState } from 'react';
import { adminError } from '../data/admin-display';
import type { RecordModel } from '../data/contracts';
import { useRecords } from '../data/hooks';
import { disablePreviewRole } from '../data/admin';
import { hasRoleManagementGrant } from '../data/control-plane';
import { stringList } from '../data/runtime';
import { Alert,Button,Modal } from '../ui/components';
import { Link } from '../ui/router';
export function RoleDisableImpact({role,actorId,onClose,onSaved}:{role:RecordModel;actorId:string;onClose:()=>void;onSaved:()=>void}){
  const work=useRecords('work');const businesses=useRecords('businesses');const users=useRecords('users');const [error,setError]=useState('');const [busy,setBusy]=useState(false);
  const tasks=work.rows.filter(task=>task.fields.role_ref===role.id&&['待处理','待补录'].includes(task.status));const references=businesses.rows.filter(business=>business.status!=='disabled'&&(Object.values(business.fields).includes(role.id)||business.links.includes(role.id)));
  const blocked=tasks.length>0||references.length>0||role.fields.last_administrator===true;const canManage=hasRoleManagementGrant(users.rows.find(user=>user.id===actorId));
  return <Modal open title="角色停用影响" onClose={onClose}><div className="stack"><Alert tone={blocked?'red':'amber'} title={blocked?role.name+' 仍有关联依赖':'复核停用影响'}>{stringList(role.fields.member_ids).length} 位成员、{references.length} 项业务与 {tasks.length} 项待处理任务。停用前须复核依赖和任务迁移；历史责任链始终保留。</Alert><p>角色编码：{String(role.fields.code??role.id)}</p><p>原业务版本与审计记录必须保留；最后一个有效平台管理员不可移除。</p>{references.map(row=><Link key={row.id} href={'/businesses/'+row.id}>{row.name}</Link>)}{error&&<Alert tone="red">{adminError(error)}</Alert>}<div className="actions"><Link className="button button-primary" href={tasks[0]?'/runtime/'+String(tasks[0].fields.instance):'/runtime/approvals'}>查看待办与影响</Link><Button variant="secondary" busy={busy} disabled={blocked||!canManage||work.loading||businesses.loading||!!work.error||!!businesses.error} onClick={async()=>{setBusy(true);try{await disablePreviewRole(role,undefined,actorId);onSaved();}catch(reason){setError(String(reason));}finally{setBusy(false);}}}>停用角色</Button></div></div></Modal>;
}
