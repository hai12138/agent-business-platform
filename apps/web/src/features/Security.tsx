import { formatDateTime } from '../ui/datetime';
import { useEffect,useMemo,useState,useSyncExternalStore } from 'react';
import { organizationMembers,organizationTree,securityUsers,SecurityOverviewQuery } from '../data/security-overview';
import './security-overview.css';
import { bindVerifiedIdentity } from '../data/admin';
import { stringList } from '../data/runtime';
import { useRecords } from '../data/hooks';
import { Alert,Badge,Button,Card,Empty,ErrorState,Input,Modal,PageHeader,Pagination,Select,Skeleton,Status,Table } from '../ui/components';
import { Link } from '../ui/router';
import { adminDisplay,adminError,adminPrincipal,adminTone } from '../data/admin-display';
import { ImportUsers, RoleAssignment } from './SecurityActions';
import { UserProfileEditor } from './UserProfileEditor';
import { OrganizationImport } from './OrganizationImport';

function SecurityStatus({value}:{value:string}){
  return ['pending','unmapped','conflict'].includes(value)?<Badge tone={adminTone(value)}>{adminDisplay(value)}</Badge>:<Status value={value}/>;
}
function useSecurityOverview(){
  const query=useMemo(()=>new SecurityOverviewQuery(),[]);
  const state=useSyncExternalStore(query.subscribe,query.snapshot,query.snapshot);
  useEffect(()=>{void query.refresh();return query.cancel;},[query]);
  return {...state,reload:query.refresh};
}
function OverviewMetrics({items}:{items:{label:string;value:number|null;note:string}[]}){
  return <div className={'security-overview-metrics metrics-'+items.length}>{items.map(item=><Card key={item.label}><small>{item.label}</small><p className="security-metric-value">{item.value??'未记录'}</p><small className="muted">{item.note}</small></Card>)}</div>;
}
const dateLabel=(value:string)=>Number.isNaN(Date.parse(value))?'未记录':formatDateTime(value);
export function Organizations({actorId='u1'}:{actorId?:string}={}){
  const data=useSecurityOverview();const view=data.view;const [selected,setSelected]=useState('');const [treeQuery,setTreeQuery]=useState('');const [query,setQuery]=useState('');const [page,setPage]=useState(1);
  const active=view?.units.find(unit=>unit.id===(selected||view.defaultUnitId));
  const members=view&&active?organizationMembers(view,active.id,query):null;
  const organization=view?.organizations.find(row=>row.id===active?.fields.organization_id);const parent=view?.units.find(unit=>unit.id===active?.fields.parent_id);
  const owner=String(active?.fields.owner_id??active?.fields.owner??'');const ownerLabel=view?.users.find(row=>row.user.id===owner)?.user.name||owner||'未记录';
  const source=String(active?.fields.source_system??organization?.fields.source_system??'平台维护');
  const currentPage=Math.min(page,Math.max(1,Math.ceil((members?.rows.length??0)/8)));
  return <><PageHeader title="组织架构" description="维护当前组织事实与成员归属；外部来源字段以权威来源为准，业务角色独立分配。" actions={<><Link className="button button-secondary" href="/security/users">查看成员</Link><OrganizationImport onSaved={data.reload}/></>}/>
    {!view?(data.error?<ErrorState message={adminError(data.error)} onRetry={data.reload}/>:<Skeleton/>):<div className="security-overview" aria-busy={data.loading}>
      {data.error&&<Alert tone="red">{adminError(data.error)} <Button variant="secondary" onClick={data.reload}>重试</Button></Alert>}
      <OverviewMetrics items={[{label:'组织成员',value:view.metrics.organizationMembers,note:'按稳定用户 ID 去重'},{label:'部门数量',value:view.metrics.departments,note:'平台组织单元'},{label:'业务角色',value:view.metrics.businessRoles,note:'独立于组织归属'},{label:'待确认变更',value:view.metrics.pendingChanges,note:'仅统计已记录的变更'}]}/>
      <div className="organization-overview-grid">
        <Card className="organization-tree-card" title="组织结构"><div className="organization-company"><strong>{organization?.name??view.organizations[0]?.name??'暂无组织'}</strong><small>{view.metrics.departments} 个部门</small></div><Input aria-label="搜索组织名称或部门编码" placeholder="组织名称或部门编码" value={treeQuery} onChange={event=>setTreeQuery(event.target.value)}/><div className="organization-tree" role="group" aria-label="组织结构树">
          {organizationTree(view,treeQuery).map(({unit,depth,memberCount})=><button key={unit.id} className={'organization-tree-node '+(active?.id===unit.id?'selected':'')} aria-pressed={active?.id===unit.id} style={{paddingLeft:12+depth*16}} onClick={()=>{setSelected(unit.id);setQuery('');setPage(1);}}><span>{depth?'▸':'▾'} <strong>{unit.name}</strong>{unit.status!=='enabled'&&<small>{adminDisplay(unit.status)}</small>}</span><small>{memberCount}</small></button>)}
          {!organizationTree(view,treeQuery).length&&<Empty title="未找到组织节点"/>}
        </div><Link className="button button-secondary organization-role-link" href="/security/business-roles">管理业务角色</Link></Card>
        <Card className="organization-members-card" title={active?.name??'选择组织单元'} actions={<span className="security-card-title">{active&&<SecurityStatus value={active.status}/>}<Link href="/security/users">查看全部成员</Link></span>}>
          {active&&members?<><dl className="organization-metadata"><div><dt>上级组织</dt><dd>{parent?.name??organization?.name??'根节点'}</dd></div><div><dt>部门编码</dt><dd>{String(active.fields.code??'—')}</dd></div><div><dt>负责人</dt><dd>{ownerLabel}</dd></div><div><dt>最近更新</dt><dd>{dateLabel(active.updatedAt)}</dd></div></dl><p className="organization-scope-note">{members.includesDescendants?'当前成员范围：含下级组织。':'当前成员范围：所选组织单元。'}</p>
            <div className="organization-member-summary"><strong>部门成员 <span>{members.total}</span></strong><small>启用 {members.enabled} · 停用 {members.disabled}</small></div>
            <div className="filter-bar"><Input aria-label="搜索组织成员" placeholder="姓名 / 手机号 / 业务角色" value={query} onChange={event=>{setQuery(event.target.value);setPage(1);}}/><RoleAssignment actorId={actorId} onSaved={data.reload}/></div>
            <Table rows={members.rows.slice((currentPage-1)*8,currentPage*8)} rowKey={row=>row.user.id} columns={[{key:'name',title:'姓名',render:row=><Link href={'/security/users/'+row.user.id}>{row.user.name}</Link>},{key:'phone',title:'手机号',render:row=>row.phone},{key:'roles',title:'业务角色',render:row=>row.businessRoles.join('、')||'—'},{key:'status',title:'状态',render:row=><SecurityStatus value={row.user.status}/>} ,{key:'source',title:'来源',render:row=>row.source}]}/><Pagination count={members.rows.length} page={currentPage} onChange={setPage}/>
            <p className="muted organization-history-note">停用成员保留历史组织关系与业务事实。</p>
          </>:<Empty title="暂无组织成员范围"/>}
        </Card>
        <Card className="organization-import-card" title="导入与变更"><h3>当前组织来源</h3><div className="security-fact-panel"><strong>{source}</strong></div><h3>最近一次导入</h3>{view.imports[0]?<div className="security-fact-panel"><strong>{view.imports[0].name}</strong><p>{dateLabel(view.imports[0].updatedAt)}</p><SecurityStatus value={view.imports[0].status}/></div>:<p className="muted">暂无已记录的组织导入审计。</p>}<h3>待确认变更</h3>{view.pendingChanges.length?<div className="security-change-list">{view.pendingChanges.slice(0,3).map(row=><div key={row.id}><strong>{row.name}</strong><p>{row.description||'等待明确确认；尚未改变当前组织事实。'}</p></div>)}</div>:<p className="muted">尚无操作记录。</p>}<Alert title="冲突不会静默覆盖" tone="amber">来源权威冲突需要人工复核。停用节点保留历史成员与业务事实。</Alert><OrganizationImport label="打开导入预览" onSaved={data.reload}/></Card>
      </div>
    </div>}</>;
}
export function UserDetail({id,actorId='u1'}:{id:string;actorId?:string}){
  const users=useRecords('users');const memberships=useRecords('memberships');const bindings=useRecords('bindings');const units=useRecords('units');const [editing,setEditing]=useState(false);const user=users.rows.find(row=>row.id===id);
  if(users.loading)return <Skeleton/>;if(users.error)return <ErrorState message={adminError(users.error)} onRetry={users.reload}/>;if(!user)return <Empty title="用户不存在"/>;
  return <><PageHeader title={user.name} description={'平台用户 · '+user.id} actions={<Button onClick={()=>setEditing(true)}>编辑用户</Button>}/><div className="grid-2"><Card title="用户资料"><p>账号：{String(user.fields.username??'—')}</p><p>手机号：{String(user.fields.phone??'—')}</p><SecurityStatus value={user.status}/><p className="muted spaced">人员 · 稳定平台主体</p></Card><Card title="组织归属">{memberships.rows.filter(row=>row.fields.platform_user_id===id).map(row=><div className="list-item" key={row.id}><span>{units.rows.find(unit=>unit.id===row.fields.organization_unit_id)?.name}</span>{row.fields.is_primary&&<SecurityStatus value="主归属"/>}</div>)}</Card><Card title="身份绑定">{bindings.rows.filter(row=>row.fields.platform_user_id===id).map(row=><div className="list-item wrap" key={row.id}><div>{String(row.fields.issuer)}<br/><small>{String(row.fields.subject)}</small></div><SecurityStatus value={row.status}/></div>)}<Link href="/security/identity-bindings">管理身份映射</Link></Card></div>{editing&&<UserProfileEditor actorId={actorId} record={user} onClose={()=>setEditing(false)} onSaved={()=>{setEditing(false);users.reload();}}/>}</>;
}
export function Users({actorId='u1'}:{actorId?:string}={}){
  const data=useSecurityOverview();const view=data.view;const [query,setQuery]=useState('');const [status,setStatus]=useState('');const [page,setPage]=useState(1);const [open,setOpen]=useState(false);const [notice,setNotice]=useState('');
  const rows=view?securityUsers(view,query,status):[];const currentPage=Math.min(page,Math.max(1,Math.ceil(rows.length/8)));
  return <><PageHeader title="组织与安全" description="管理平台用户、组织、平台角色、业务角色、身份映射与审计。" actions={<><Button onClick={()=>setOpen(true)}>新增用户</Button><ImportUsers label="批量导入" onSaved={data.reload}/></>}/>
    {notice&&<Alert>{adminError(notice)}</Alert>}{!view?(data.error?<ErrorState message={adminError(data.error)} onRetry={data.reload}/>:<Skeleton/>):<div className="security-overview" aria-busy={data.loading}>
      {data.error&&<Alert tone="red">{adminError(data.error)} <Button variant="secondary" onClick={data.reload}>重试</Button></Alert>}
      <OverviewMetrics items={[{label:'用户总数',value:view.metrics.users,note:'人员平台主体'},{label:'平台角色',value:view.metrics.platformRoles,note:'后台管理职责'},{label:'业务角色',value:view.metrics.businessRoles,note:'企业业务职责'},{label:'待处理映射',value:view.metrics.pendingMappings,note:'等待可信身份确认'},{label:'高风险审计',value:view.metrics.highRiskAudit,note:'仅统计明确风险标记'}]}/>
      <div className="users-overview-grid">
        <Card className="security-users-card" title="用户"><div className="filter-bar security-user-filters"><Input aria-label="搜索用户" placeholder="姓名 / 手机号 / 部门" value={query} onChange={event=>{setQuery(event.target.value);setPage(1);}}/><Select aria-label="用户状态" value={status} onChange={event=>{setStatus(event.target.value);setPage(1);}}><option value="">全部状态</option><option value="enabled">启用</option><option value="disabled">停用</option></Select><OrganizationImport onSaved={data.reload}/><RoleAssignment actorId={actorId} onSaved={data.reload}/></div>
          <Table rows={rows.slice((currentPage-1)*8,currentPage*8)} rowKey={row=>row.user.id} columns={[{key:'name',title:'姓名',render:row=><Link href={'/security/users/'+row.user.id}>{row.user.name}</Link>},{key:'phone',title:'手机号',render:row=>row.phone},{key:'org',title:'部门',render:row=>row.departments.join('、')||'—'},{key:'platform',title:'平台角色',render:row=>row.platformRoles.join('、')||'—'},{key:'business',title:'业务角色',render:row=>row.businessRoles.join('、')||'—'},{key:'status',title:'状态',render:row=><SecurityStatus value={row.user.status}/>}]} /><Pagination count={rows.length} page={currentPage} onChange={setPage}/>
        </Card>
        <Card className="security-role-card" title="业务角色"><h3>业务角色来自全局角色库</h3><div className="security-role-list">{view.businessRoles.length?view.businessRoles.slice(0,4).map(role=><Link key={role.id} href="/security/business-roles"><strong>{role.name}</strong><small>{role.description||'独立的企业业务职责'}</small></Link>):<p className="muted">暂无业务角色记录。</p>}</div><Link className="button button-secondary" href="/security/business-roles">管理业务角色</Link></Card>
        <Card className="security-identity-card" title="身份映射与审计"><h3>渠道身份映射</h3><div className="security-identity-counts">{view.identityCounts.length?view.identityCounts.map(provider=><Link href="/security/identity-bindings" key={provider.id}><span>{provider.name}</span><strong>{provider.count} 人</strong></Link>):<p className="muted">暂无身份来源记录。</p>}<div><span>手机号已验证</span><strong>{view.phoneVerified===null?'未记录':view.phoneVerified+' 人'}</strong></div></div><h3>安全审计日志</h3><div className="security-audit-list">{view.audit.length?view.audit.slice(0,3).map(row=><div key={row.id}><strong>{row.name}</strong><p>{row.description||String(row.fields.event??'事件说明未记录')}</p><small>{dateLabel(row.updatedAt)} · {adminDisplay(row.status)}</small></div>):<p className="muted">暂无审计记录。</p>}</div><Link className="button button-secondary" href="/security/audit">查看审计</Link></Card>
      </div>
    </div>}{open&&<UserProfileEditor actorId={actorId} onClose={()=>setOpen(false)} onSaved={()=>{setOpen(false);void data.reload();setNotice('用户资料已保存');}}/>}</>;
}
export function IdentityBindings(){
  const data=useRecords('bindings');const providers=useRecords('providers');const users=useRecords('users');const [selectedId,setSelectedId]=useState('');const [conflict,setConflict]=useState(false);const [notice,setNotice]=useState('');const selected=data.rows.find(row=>row.id===selectedId)??data.rows[0];const candidates=selected?stringList(selected.fields.candidate_ids):[];const candidate=users.rows.find(row=>row.id===candidates[0]);const valid=selected?.fields.verification==='verified'&&selected.fields.enterprise_verified===true&&selected.fields.identity_verified===true&&candidates.length===1&&candidate?.status==='enabled'&&candidate.fields.principal_kind==='human'&&selected.fields.principal_kind==='human';
  return <><PageHeader title="渠道身份映射" description="核对外部身份与平台人员的对应关系。" actions={<><Button variant="secondary" onClick={()=>setConflict(true)}>处理身份冲突</Button><Link className="button button-secondary" href="/security/audit">查看绑定审计</Link></>}/>{notice&&<Alert>{adminError(notice)}</Alert>}<div className="detail-layout"><Card title="身份映射记录">{data.loading?<Skeleton/>:data.error?<ErrorState message={adminError(data.error)} onRetry={data.reload}/>:<Table rows={data.rows} rowKey={row=>row.id} columns={[{key:'source',title:'来源',render:row=><button className="link-button" onClick={()=>setSelectedId(row.id)}>{providers.rows.find(provider=>provider.id===row.fields.identity_provider_id)?.name??String(row.fields.issuer)}</button>},{key:'external',title:'外部身份',render:row=>String(row.fields.subject)},{key:'user',title:'平台主体',render:row=>users.rows.find(user=>user.id===row.fields.platform_user_id)?.name??'待匹配'},{key:'status',title:'绑定状态',render:row=><SecurityStatus value={row.status}/>}]} />}</Card><Card title="可信证据与候选平台用户">{selected?<div className="stack"><p>外部来源：{String(selected.fields.issuer)}</p><p>外部用户：{String(selected.fields.subject)}</p><SecurityStatus value={selected.fields.enterprise_verified===true?'企业已验证':'企业未验证'}/><SecurityStatus value={selected.fields.identity_verified===true?'身份已验证':'身份未验证'}/><div className="identity-candidate"><strong>{candidate?.name??'尚无唯一候选'}</strong><p>{candidate?.id??'—'} · {adminPrincipal(candidate?.fields.principal_kind??'未确定')}</p><small>候选数 {candidates.length}；姓名、手机号不构成自动绑定证据。</small></div><Button disabled={!valid} onClick={async()=>{if(!candidate)return;try{await bindVerifiedIdentity(selected,candidate.id);data.reload();setNotice('可信身份已绑定到稳定平台用户');}catch(reason){setNotice(String(reason));}}}>确认绑定到平台用户</Button><Button variant="secondary" onClick={()=>setConflict(true)}>改选已有平台用户</Button><Alert>服务身份独立管理，不转换为人员。存在歧义时保持未绑定。</Alert></div>:<Empty/>}</Card></div><Modal open={conflict} title="身份冲突人工处理" onClose={()=>setConflict(false)}><div className="stack"><Alert tone="amber">须先通过可信来源补全企业、外部用户与候选证据；此页面不会用手工输入覆盖证据。</Alert>{candidates.map(id=><div className="identity-candidate" key={id}>{users.rows.find(user=>user.id===id)?.name??id} · {id}</div>)}<p>当前候选数：{candidates.length}。无法确认唯一有效主体时，保持隔离并返回身份映射。</p><Button variant="secondary" onClick={()=>setConflict(false)}>返回身份映射</Button></div></Modal></>;
}
