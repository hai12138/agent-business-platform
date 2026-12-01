import { formatDateTime } from '../ui/datetime';
import {useCallback,useEffect,useRef,useState,useSyncExternalStore,type ReactNode} from 'react';
import {accessToken} from '../data/access';
import {accountName,type AccountLabel} from '../data/account-labels';
import {useAccountLabels} from '../ui/use-account-labels';
import {adminDisplay,adminError} from '../data/admin-display';
import {DataError,HttpResponseError} from '../data/contracts';
import {accountTypeLabels,directoryCanContinue,securityDirectory,validAccountPassword,validAccountPhone,validAccountUsername,validLoginUsername,type AccountStatusResult,type DirectoryPage,type DirectoryWindow,type HumanIdentityBinding,type HumanMembership,type HumanUser,type Organization,type OrganizationStatus,type OrganizationUnit,type PersonItem} from '../data/security-directory';
import {Alert,Button,Card,Checkbox,Empty,ErrorState,Field,Input,Modal,PageHeader,Pagination,Select,Skeleton,Status,Table} from '../ui/components';
import {Link} from '../ui/router';
import {useAccessGrant} from '../ui/access';
import {ManualIdentityBinding} from './ManualIdentityBinding';
import {accountCommandCatch} from './account-outcome';
import {PeopleImport} from './PeopleImport';
import {UnitImport} from './UnitImport';
import {AssignUsersDialog,AssignUnitDialog,MembershipActions} from './MembershipDialogs';
import {OrgTree} from './OrgTree';
import {DeletePersonDialog,RemoveNodeDialog} from './RemovalDialogs';
import {forecastRemoval} from '../data/removal';
import {loadDirectoryData} from '../data/organization-directory';
import {ALL_DEPARTMENTS,UNASSIGNED_DEPARTMENT,departmentOptions,nodeKey,nodeMembers,organizationTreeRows,unitPath,withoutArchived,type DirectoryData,type NodeKind} from '../data/organization-tree';
import {RealRoleAssignment} from './RealRoleViews';
import {HumanProfilePanel,RealOrganizationMetadataEditor,type OrganizationMetadataTarget} from './RealSecurityMetadataEditors';
import {useRuntimeRead} from './RuntimeInteraction';
import './security-overview.css';
import './security-directories.css';

type ReadState<T>={loading:boolean;error?:string;data?:T;reload:()=>void};
export type SecurityDirectoryView='users'|'user'|'organizations'|'providers'|'bindings';
function date(value:string|null){return value===null?'—':formatDateTime(value);}
function Id({children}:{children:string}){return <code className="security-stable-id">{children}</code>;}
function AccountIdentity({id,labels}:{id:string;labels:ReadonlyMap<string,AccountLabel>}){return <><strong>{accountName(id,labels)}</strong><Id>{id}</Id></>;}
function ReadResult<T>({state,children}:{state:ReadState<T>;children:(data:T)=>ReactNode}){
 if(state.loading)return <Skeleton/>;
 if(state.error)return <ErrorState message={state.error} onRetry={state.reload}/>;
 return state.data===undefined?null:<>{children(state.data)}</>;
}
function useDirectoryWindow<T>(read:(window:DirectoryWindow)=>Promise<DirectoryPage<T>>){
 const [offsets,setOffsets]=useState([0]);const offset=offsets[offsets.length-1];
 const load=useCallback(()=>read({limit:50,offset}),[read,offset]);const state=useRuntimeRead(load);
 return {...state,offset,previous:offsets.length>1?()=>setOffsets(values=>values.slice(0,-1)):undefined,next:state.data&&directoryCanContinue(state.data)?()=>setOffsets(values=>[...values,state.data!.next_offset!]):undefined};
}
/** Offsets count authorized results only; the contract exposes no source-directory count. */
export function DirectoryPaging({page,offset,onPrevious,onNext}:{page:DirectoryPage<unknown>;offset:number;onPrevious?:()=>void;onNext?:()=>void}){
 const horizon=page.next_offset!==null&&!directoryCanContinue(page);
 return <div className="security-directory-paging"><Alert tone={horizon?'amber':'blue'}>{horizon?'已到授权结果读取窗口上限，已授权结果尚未读完；不能继续翻页。':page.next_offset===null?'已到当前可读结果末页。':'已授权结果尚未读完，可继续下一窗口。'}</Alert><nav className="pagination" aria-label="目录窗口分页"><span className="muted">授权结果起点 {offset} · 本页可见 {page.items.length} 条</span><Button variant="secondary" disabled={!onPrevious} onClick={onPrevious}>上一窗口</Button><Button variant="secondary" disabled={!onNext||horizon} onClick={onNext}>下一窗口</Button></nav></div>;
}
export function RealSecurityDirectories({view,id}:{view:SecurityDirectoryView;id?:string}){
 const generation=useSyncExternalStore(accessToken.subscribe,accessToken.sessionSnapshot,accessToken.sessionSnapshot);
 return <SecurityDirectorySession key={generation+':'+view+':'+(id??'')} view={view} id={id}/>;
}
export function SecurityDirectorySession({view,id}:{view:SecurityDirectoryView;id?:string}){
 if(view==='providers')return <ProviderDirectory/>;
 if(view==='bindings')return <HumanBindingDirectory/>;
 if(view==='organizations')return <OrganizationDirectory/>;
 if(view==='user')return <HumanDetail id={id??''}/>;
 return <HumanDirectory/>;
}
export function ProviderDirectory(){
 const read=useCallback((window:DirectoryWindow)=>securityDirectory.providers(window),[]),state=useDirectoryWindow(read);
 return <><PageHeader title="身份提供方" description="查看身份源与平台标识。" actions={<Link className="button button-secondary" href="/security/identity-bindings">查看人员身份映射</Link>}/><Card title="身份源目录"><ReadResult state={state}>{page=><><Table rows={page.items} rowKey={row=>row.id} columns={[{key:'name',title:'身份源',render:row=><><strong>{row.name}</strong><Id>{row.id}</Id></>},{key:'issuer',title:'签发方',render:row=><span className="security-metadata-text">{row.issuer}</span>},{key:'status',title:'状态',render:row=><Status value={row.status}/>},{key:'updated',title:'最近更新',render:row=>date(row.updated_at)}]}/><DirectoryPaging page={page} offset={state.offset} onPrevious={state.previous} onNext={state.next}/></>}</ReadResult></Card></>;
}
function BindingWindow({userId,user,labels}:{userId:string;user?:HumanUser;labels:ReadonlyMap<string,AccountLabel>}){
 const read=useCallback((window:DirectoryWindow)=>securityDirectory.bindings(userId,window),[userId]),state=useDirectoryWindow(read);
 const [selectedId,setSelectedId]=useState('');
 const selected=state.data?.items.find(row=>row.id===selectedId);
 return <div className="detail-layout"><Card title="人员身份映射记录" actions={user&&<ManualIdentityBinding key={user.id} user={user}/>}><ReadResult state={state}>{page=><><Table rows={page.items} rowKey={row=>row.id} columns={[{key:'binding',title:'绑定',render:row=><button className="link-button security-metadata-text" onClick={()=>setSelectedId(row.id)}>{row.id}</button>},{key:'provider',title:'身份源平台 ID',render:row=><Id>{row.identity_provider_id}</Id>},{key:'subject',title:'来源内主体标识',render:row=><span className="security-metadata-text">{row.subject}</span>},{key:'status',title:'状态',render:row=><Status value={row.status}/>} ]}/><DirectoryPaging page={page} offset={state.offset} onPrevious={state.previous} onNext={state.next}/></>}</ReadResult></Card><Card title="绑定事实">{selected?<BindingFacts binding={selected} labels={labels}/>:<Empty title="选择绑定查看事实" description="查看所选人员的身份绑定。"/>}<Link href="/security/identity-providers">查看已授权身份源</Link></Card></div>;
}
function BindingFacts({binding,labels}:{binding:HumanIdentityBinding;labels:ReadonlyMap<string,AccountLabel>}){return <dl className="security-directory-facts"><dt>平台用户</dt><dd><AccountIdentity id={binding.platform_user_id} labels={labels}/></dd><dt>身份提供方</dt><dd><Id>{binding.identity_provider_id}</Id></dd><dt>来源内主体标识</dt><dd className="security-metadata-text">{binding.subject}</dd><dt>绑定状态</dt><dd><Status value={binding.status}/></dd><dt>创建时间</dt><dd>{date(binding.created_at)}</dd><dt>解绑时间</dt><dd>{date(binding.unbound_at)}</dd></dl>;}
export function HumanBindingDirectory(){
 const read=useCallback(()=>securityDirectory.users(),[]),state=useRuntimeRead(read);const [selected,setSelected]=useState('');
 const user=state.data?.find(row=>row.id===selected);
 const ids=!state.loading&&!state.error?(state.data??[]).filter(row=>row.principal_kind==='human').map(row=>row.id):[];const labels=useAccountLabels(ids,ids.length>0);
 return <><PageHeader title="渠道身份映射" description="查看人员与身份源的绑定。"/><Card title="选择人员"><ReadResult state={state}>{users=>users.length?<Field label="平台用户"><Select value={user?.id??''} onChange={event=>setSelected(event.target.value)}><option value="">请选择已读取的人员</option>{users.map(row=><option key={row.id} value={row.id}>{accountName(row.id,labels)} · {row.id} · {adminDisplay(row.status)}</option>)}</Select></Field>:<Empty title="暂无可读人员"/>}</ReadResult></Card>{user?<BindingWindow key={user.id} userId={user.id} user={!state.loading&&!state.error?user:undefined} labels={labels}/>:<Alert>请先选择可读用户。尚未读取任何用户的身份绑定。</Alert>}</>;
}
function personOrganizations(row:PersonItem){
 const orgs=row.organizations;
 if(!orgs.length)return '—';
 const mark=(org:PersonItem['organizations'][number])=>org.unit_name+(org.is_primary?'（主）':'');
 const shown=orgs.slice(0,2).map(mark).join('、')+(orgs.length>2?`、等 ${orgs.length} 个`:'');
 const title=orgs.map(org=>`${org.organization_name} / ${org.unit_name}${org.is_primary?'（主）':''}`).join('、');
 return <span title={title}>{shown}</span>;
}
export function HumanDirectory(){
 const [query,setQuery]=useState(''),[needle,setNeedle]=useState(''),[filter,setFilter]=useState(''),[offset,setOffset]=useState(0),[department,setDepartment]=useState(ALL_DEPARTMENTS),[includeSubunits,setIncludeSubunits]=useState(true);
 const [creating,setCreating]=useState(false),[created,setCreated]=useState<{id:string;status:string}>(),[importing,setImporting]=useState(false);
 const canCreate=useAccessGrant({action:'create',resource_type:'platform_user'});
 const canAssign=useAccessGrant({action:'create',resource_type:'organization_membership'});
 const canDelete=useAccessGrant({action:'update',resource_type:'platform_user'});
 const [deleting,setDeleting]=useState<PersonItem>();
 const [assign,setAssign]=useState<{data:DirectoryData;person:{id:string;name:string}}>(),[assignError,setAssignError]=useState(''),[assigning,setAssigning]=useState('');
 async function openAssign(row:PersonItem){setAssignError('');setAssigning(row.platform_user_id);try{setAssign({data:withoutArchived(await loadDirectoryData()),person:{id:row.platform_user_id,name:row.name??row.username??row.platform_user_id.slice(0,8)}});}catch(reason){setAssignError(reason instanceof Error?reason.message:'组织目录读取失败');}finally{setAssigning('');}}
 useEffect(()=>{const timer=setTimeout(()=>{setNeedle(query.trim());setOffset(0);},300);return()=>clearTimeout(timer);},[query]);
 const read=useCallback(()=>securityDirectory.people({query:needle||undefined,status:filter===''?undefined:filter as 'enabled'|'disabled'|'deleted',limit:20,offset,...(department===UNASSIGNED_DEPARTMENT?{unassigned:true}:department!==ALL_DEPARTMENTS?{unit_id:department,include_descendants:includeSubunits}:{})}),[needle,filter,offset,department,includeSubunits]);
 const state=useRuntimeRead(read);const page=state.data;
 const readDepartments=useCallback(()=>loadDirectoryData().then(data=>departmentOptions(withoutArchived(data))),[]),departments=useRuntimeRead(readDepartments);
 const departmentChoices=Array.isArray(departments.data)?departments.data:[{value:ALL_DEPARTMENTS,label:'全部部门'}];
 const ids=page?.items.map(row=>row.platform_user_id)??[];const labels=useAccountLabels(ids,ids.length>0);
 return <>{deleting&&<DeletePersonDialog userId={deleting.platform_user_id} name={deleting.name??deleting.username??deleting.platform_user_id.slice(0,8)} placements={deleting.organizations.map(org=>org.organization_name+' / '+org.unit_name+(org.is_primary?'（主）':''))} onClose={()=>{setDeleting(undefined);state.reload();}} onDeleted={()=>undefined}/>}{assign&&<AssignUnitDialog data={assign.data} person={assign.person} onClose={()=>setAssign(undefined)} onDone={state.reload}/>}{assignError&&<Alert tone="red">{adminError(assignError)}</Alert>}<PageHeader title="人员" description="管理人员资料与登录账号。" actions={<><Button disabled={!canCreate} onClick={()=>setCreating(true)}>新增人员</Button><Button variant="secondary" disabled={!canCreate} onClick={()=>setImporting(true)}>批量导入</Button><RealRoleAssignment onSaved={state.reload}/></>}/>{created&&<Alert tone="green">已创建平台用户：<Link href={'/security/users/'+created.id}><AccountIdentity id={created.id} labels={labels}/></Link> · {adminDisplay(created.status)}。</Alert>}<div className="detail-layout"><Card title="人员目录"><div className="filter-bar"><Input aria-label="搜索姓名、登录账号或手机号" placeholder="姓名 / 登录账号 / 手机号" value={query} onChange={event=>setQuery(event.target.value)}/><Select aria-label="用户状态" value={filter} onChange={event=>{setFilter(event.target.value);setOffset(0);}}><option value="">全部状态</option><option value="enabled">启用</option><option value="disabled">停用</option><option value="deleted">已删除</option></Select><Select aria-label="按部门筛选" value={department} onChange={event=>{setDepartment(event.target.value);setOffset(0);}}>{departmentChoices.map(option=><option key={option.value} value={option.value}>{option.label}</option>)}</Select><Checkbox label="包含下级部门" checked={includeSubunits} disabled={department===ALL_DEPARTMENTS||department===UNASSIGNED_DEPARTMENT} onChange={event=>{setIncludeSubunits(event.target.checked);setOffset(0);}}/>{departments.error&&<span className="muted">部门列表暂时无法读取</span>}<Button variant="secondary" onClick={state.reload}>刷新</Button></div><ReadResult state={state}>{data=><><Table rows={data.items} rowKey={row=>row.platform_user_id} columns={[{key:'name',title:'姓名',render:row=>row.name===null?<Link href={'/security/users/'+row.platform_user_id}><AccountIdentity id={row.platform_user_id} labels={labels}/></Link>:<Link href={'/security/users/'+row.platform_user_id}>{row.name}</Link>},{key:'username',title:'登录账号',render:row=>row.username??'—'},{key:'phone',title:'手机号',render:row=>row.phone??'—'},{key:'organizations',title:'所属组织',render:personOrganizations},{key:'assign',title:'组织归属',render:row=>row.status==='deleted'?<span className="muted">—</span>:<Button variant="secondary" busy={assigning===row.platform_user_id} disabled={!canAssign} title={canAssign?undefined:'没有维护组织归属的权限'} onClick={()=>void openAssign(row)}>分配组织</Button>},{key:'delete',title:'删除',render:row=>row.status==='deleted'?<span className="muted">已删除</span>:<Button variant="ghost" disabled={!canDelete} title={canDelete?undefined:'没有删除人员的权限'} onClick={()=>setDeleting(row)}>删除</Button>},{key:'type',title:'账号类型',render:row=>accountTypeLabels[row.account_type??'member']},{key:'status',title:'状态',render:row=><Status value={row.status}/>},{key:'created',title:'创建时间',render:row=>date(row.created_at)}]}/><Pagination page={Math.floor(offset/20)+1} count={data.total} pageSize={20} onChange={pageNumber=>setOffset((pageNumber-1)*20)}/></>}</ReadResult></Card><Card title="角色与身份"><div className="stack"><Link href="/security/business-roles">管理业务角色</Link></div><Alert tone="amber">仅显示当前已加载的记录。</Alert></Card></div>{creating&&<PersonCreateDialog onClose={()=>{setCreating(false);state.reload();}} onSaved={row=>{setCreating(false);setCreated(row);state.reload();}}/>}{importing&&<PeopleImport onClose={()=>{setImporting(false);state.reload();}}/>}</>;
}
function Memberships({userId,name}:{userId:string;name:string}){
 const read=useCallback(()=>securityDirectory.memberships(userId),[userId]),state=useRuntimeRead(read);
 const readDirectory=useCallback(()=>loadDirectoryData(),[]),directoryState=useRuntimeRead(readDirectory);const directory=directoryState.data&&Array.isArray(directoryState.data.units)?withoutArchived(directoryState.data):undefined;
 const canAssign=useAccessGrant({action:'create',resource_type:'organization_membership'});const [assigning,setAssigning]=useState(false);
 return <Card title="组织归属" actions={<Button variant="secondary" disabled={!canAssign||!directory} title={canAssign?undefined:'没有维护组织归属的权限'} onClick={()=>setAssigning(true)}>添加组织归属</Button>}><ReadResult state={state}>{memberships=><><Table rows={memberships} rowKey={row=>row.id} columns={[{key:'unit',title:'组织单元',render:row=>(directory&&unitPath(directory,row.organization_unit_id))||<Id>{row.organization_unit_id}</Id>},{key:'type',title:'归属类型',render:row=>row.membership_type},{key:'primary',title:'主归属',render:row=>row.is_primary?'是':'否'},{key:'status',title:'记录状态',render:row=><Status value={row.status}/>},{key:'period',title:'有效区间',render:row=>date(row.effective_from)+' — '+(row.effective_to?date(row.effective_to):'无结束时间')},...(directory?[{key:'actions',title:'操作',render:(row:HumanMembership)=>row.status==='active'?<MembershipActions data={directory} userId={userId} userName={name} unitId={row.organization_unit_id} primary={row.is_primary} onChanged={()=>{state.reload();directoryState.reload();}}/>:<span className="muted">已结束</span>}]:[])]}/>{assigning&&directory&&<AssignUnitDialog data={directory} person={{id:userId,name}} onClose={()=>setAssigning(false)} onDone={()=>{state.reload();directoryState.reload();}}/>}</>}</ReadResult></Card>;
}
type CreateMode='create'|'link';
export function PersonCreateDialog({onClose,onSaved}:{onClose:()=>void;onSaved:(row:{id:string;status:string})=>void}){
 const [mode,setMode]=useState<CreateMode>('create');
 const [name,setName]=useState(''),[login,setLogin]=useState(''),[phone,setPhone]=useState(''),[email,setEmail]=useState('');
 const [password,setPassword]=useState(''),[passwordConfirm,setPasswordConfirm]=useState('');
 const [confirmed,setConfirmed]=useState(false),[busy,setBusy]=useState(false),[uncertain,setUncertain]=useState(false),[error,setError]=useState('');
 const lock=useRef(false),live=useRef(true),generation=useRef(accessToken.sessionSnapshot());
 useEffect(()=>{live.current=true;return()=>{live.current=false;};},[]);
 const current=()=>live.current&&generation.current===accessToken.sessionSnapshot();
 function problem():string{
  if(!name.trim())return '请输入姓名。';
  if(!validAccountPhone(phone))return '手机号须为 7–15 位数字（可选 +）。';
  if(mode==='create'){
   if(!validAccountUsername(login))return '登录账号仅限小写字母、数字及 . _ @ -，且不能使用 admin。';
   if(!validAccountPassword(password))return '密码须为 8–128 位且不含控制字符。';
   if(password!==passwordConfirm)return '两次输入的密码不一致。';
  }else if(!validLoginUsername(login))return '登录账号仅限小写字母、数字及 . _ @ -。';
  return '';
 }
 async function submit(){
  if(lock.current||!confirmed||!current()||uncertain)return;
  if(!accessToken.read()){setError('会话已过期，请重新登录后读取用户事实');setConfirmed(false);return;}
  const invalid=problem();if(invalid){setError(invalid);setConfirmed(false);return;}
  lock.current=true;setBusy(true);setError('');let retryable=false;
  try{
   const result=mode==='create'
    ?await securityDirectory.createPerson({name:name.trim(),username:login.trim(),phone:phone.trim(),email:email.trim()||null,password})
    :await securityDirectory.createPerson({name:name.trim(),username:login.trim(),phone:phone.trim(),email:email.trim()||null,existing_username:login.trim()});
   if(current())onSaved({id:result.platform_user_id,status:'enabled'});
  }catch(reason){
   if(!current())return;
   const outcome=accountCommandCatch(reason);retryable='copy' in outcome;
   setUncertain(!retryable);setConfirmed(false);
   setError('copy' in outcome?outcome.copy:'未取得可验证的成功回执，操作结果待核实。请返回目录重新读取，勿重复创建或提交。');
  }finally{setPassword('');setPasswordConfirm('');if(current())setBusy(false);if(retryable)lock.current=false;}
 }
 const disabled=busy||uncertain;
 return <Modal open title="新增人员" dismissible={!busy} onClose={onClose}><div className="stack">
  <div className="filter-bar" role="group" aria-label="创建方式"><Button variant={mode==='create'?'primary':'secondary'} disabled={disabled} onClick={()=>{setMode('create');setConfirmed(false);}}>创建登录账号</Button><Button variant={mode==='link'?'primary':'secondary'} disabled={disabled} onClick={()=>{setMode('link');setConfirmed(false);}}>关联已有登录账号</Button></div>
  {mode==='link'&&<Alert tone="amber">将创建平台人员并关联已存在的登录账号；不会修改该登录账号的密码或状态。</Alert>}
  <Alert tone="blue">新增的人员默认为普通成员，不含平台管理权限；需要管理权限时请在人员详情中设为管理员。</Alert>
  <Field label="姓名" required><Input value={name} disabled={disabled} onChange={event=>{setName(event.target.value);setConfirmed(false);}}/></Field>
  <Field label={mode==='create'?'登录账号':'已有登录账号'} required hint={mode==='create'?'小写字母、数字及 . _ @ -；admin 为内置账号不可使用':'填写登录服务中已存在的账号'}><Input value={login} disabled={disabled} onChange={event=>{setLogin(event.target.value);setConfirmed(false);}}/></Field>
  <Field label="手机号" required hint="可选 +，后接 7–15 位数字"><Input type="tel" value={phone} disabled={disabled} onChange={event=>{setPhone(event.target.value);setConfirmed(false);}}/></Field>
  <Field label="邮箱"><Input type="email" value={email} disabled={disabled} onChange={event=>{setEmail(event.target.value);setConfirmed(false);}}/></Field>
  {mode==='create'&&<><Field label="初始密码" required hint="首次登录不要求修改，可由管理员随时重置。"><Input type="password" autoComplete="new-password" value={password} disabled={disabled} onChange={event=>{setPassword(event.target.value);setConfirmed(false);}}/></Field><Field label="确认密码" required><Input type="password" autoComplete="new-password" value={passwordConfirm} disabled={disabled} onChange={event=>{setPasswordConfirm(event.target.value);setConfirmed(false);}}/></Field></>}
  <Checkbox label={mode==='create'?'我确认创建登录账号与平台人员':'我确认创建平台人员并关联已有登录账号'} checked={confirmed} disabled={disabled} onChange={event=>setConfirmed(event.target.checked)}/>
  {error&&<Alert tone="red">{error}</Alert>}
  <footer className="modal-footer"><Button variant="secondary" disabled={busy} onClick={onClose}>{uncertain?'返回目录核实':'取消'}</Button><Button busy={busy} disabled={!confirmed||uncertain} onClick={()=>void submit()}>{mode==='create'?'创建人员':'创建并关联'}</Button></footer>
 </div></Modal>;
}
function ResetPasswordDialog({userId,onClose,onDone}:{userId:string;onClose:()=>void;onDone:()=>void}){
 const [password,setPassword]=useState(''),[confirmPassword,setConfirmPassword]=useState(''),[busy,setBusy]=useState(false),[error,setError]=useState(''),[uncertain,setUncertain]=useState(false);
 const lock=useRef(false),live=useRef(true),generation=useRef(accessToken.sessionSnapshot());
 useEffect(()=>{live.current=true;return()=>{live.current=false;};},[]);
 const current=()=>live.current&&generation.current===accessToken.sessionSnapshot();
 async function submit(){
  if(lock.current||busy||uncertain||!current())return;
  if(!accessToken.read()){setError('会话已过期，请重新登录后读取用户事实');return;}
  if(!validAccountPassword(password)){setError('密码须为 8–128 位且不含控制字符。');return;}
  if(password!==confirmPassword){setError('两次输入的密码不一致。');return;}
  lock.current=true;setBusy(true);setError('');let retryable=false;
  try{await securityDirectory.resetPassword(userId,password);if(current())onDone();}
  catch(reason){if(!current())return;const outcome=accountCommandCatch(reason);retryable='copy' in outcome;setUncertain(!retryable);setError('copy' in outcome?outcome.copy:'未取得可验证的成功回执，操作结果待核实。请返回详情重新读取，勿重复提交。');}
  finally{setPassword('');setConfirmPassword('');if(current())setBusy(false);if(retryable)lock.current=false;}
 }
 return <Modal open title="重置登录密码" dismissible={!busy} onClose={onClose}><div className="stack">
  <Field label="新密码" required hint="首次登录不要求修改，可由管理员随时重置。"><Input type="password" autoComplete="new-password" value={password} disabled={busy||uncertain} onChange={event=>setPassword(event.target.value)}/></Field>
  <Field label="确认密码" required><Input type="password" autoComplete="new-password" value={confirmPassword} disabled={busy||uncertain} onChange={event=>setConfirmPassword(event.target.value)}/></Field>
  {error&&<Alert tone="red">{error}</Alert>}
  <footer className="modal-footer"><Button variant="secondary" disabled={busy} onClick={onClose}>{uncertain?'返回详情核实':'取消'}</Button><Button busy={busy} disabled={uncertain} onClick={()=>void submit()}>确认重置</Button></footer>
 </div></Modal>;
}
function AccountStatusDialog({userId,target,onClose,onDone}:{userId:string;target:'enabled'|'disabled';onClose:()=>void;onDone:(result:AccountStatusResult)=>void}){
 const [confirmed,setConfirmed]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState(''),[uncertain,setUncertain]=useState(false);
 const lock=useRef(false),live=useRef(true),generation=useRef(accessToken.sessionSnapshot());
 useEffect(()=>{live.current=true;return()=>{live.current=false;};},[]);
 const current=()=>live.current&&generation.current===accessToken.sessionSnapshot();
 async function submit(){
  if(lock.current||!confirmed||!current()||uncertain)return;
  if(!accessToken.read()){setError('会话已过期，请重新登录后读取用户事实');setConfirmed(false);return;}
  lock.current=true;setBusy(true);setError('');let retryable=false;
  try{const result=await securityDirectory.setAccountStatus(userId,target==='enabled');if(current())onDone(result);}
  catch(reason){if(!current())return;const outcome=accountCommandCatch(reason);retryable='copy' in outcome;setUncertain(!retryable);setConfirmed(false);setError('copy' in outcome?outcome.copy:'未取得可验证的成功回执，操作结果待核实。请返回详情重新读取，勿重复提交。');}
  finally{if(current())setBusy(false);if(retryable)lock.current=false;}
 }
 const disabling=target==='disabled';
 return <Modal open title={disabling?'停用登录账号':'启用登录账号'} dismissible={!busy} onClose={onClose}><div className="stack">
  <Alert tone="amber">{disabling?'停用后无法继续访问，历史任务与记录保留。最后一位有效管理员不可停用。':'启用后该人员可按其身份与角色继续访问。'}</Alert>
  <Checkbox label={disabling?'我已核对停用影响':'我已核对启用影响'} checked={confirmed} disabled={busy||uncertain} onChange={event=>setConfirmed(event.target.checked)}/>
  {error&&<Alert tone="red">{error}</Alert>}
  <footer className="modal-footer"><Button variant="secondary" disabled={busy} onClick={onClose}>{uncertain?'返回详情核实':'取消'}</Button><Button busy={busy} disabled={!confirmed||uncertain} onClick={()=>void submit()}>{disabling?'确认停用':'确认启用'}</Button></footer>
 </div></Modal>;
}
function LinkAccountDialog({userId,onClose,onDone}:{userId:string;onClose:()=>void;onDone:()=>void}){
 const [username,setUsername]=useState(''),[confirmed,setConfirmed]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState(''),[uncertain,setUncertain]=useState(false);
 const lock=useRef(false),live=useRef(true),generation=useRef(accessToken.sessionSnapshot());
 useEffect(()=>{live.current=true;return()=>{live.current=false;};},[]);
 const current=()=>live.current&&generation.current===accessToken.sessionSnapshot();
 async function submit(){
  if(lock.current||!confirmed||!current()||uncertain)return;
  if(!accessToken.read()){setError('会话已过期，请重新登录后读取用户事实');setConfirmed(false);return;}
  if(!validLoginUsername(username)){setError('登录账号仅限小写字母、数字及 . _ @ -。');setConfirmed(false);return;}
  lock.current=true;setBusy(true);setError('');let retryable=false;
  try{await securityDirectory.linkAccount(userId,username.trim());if(current())onDone();}
  catch(reason){if(!current())return;const outcome=accountCommandCatch(reason);retryable='copy' in outcome;setUncertain(!retryable);setConfirmed(false);setError('copy' in outcome?outcome.copy:'未取得可验证的成功回执，操作结果待核实。请返回详情重新读取，勿重复提交。');}
  finally{if(current())setBusy(false);if(retryable)lock.current=false;}
 }
 return <Modal open title="关联已有登录账号" dismissible={!busy} onClose={onClose}><div className="stack">
  <Field label="已有登录账号" required hint="填写登录服务中已存在的账号"><Input value={username} disabled={busy||uncertain} onChange={event=>{setUsername(event.target.value);setConfirmed(false);}}/></Field>
  <Checkbox label="我确认关联该登录账号到此平台人员" checked={confirmed} disabled={busy||uncertain} onChange={event=>setConfirmed(event.target.checked)}/>
  {error&&<Alert tone="red">{error}</Alert>}
  <footer className="modal-footer"><Button variant="secondary" disabled={busy} onClick={onClose}>{uncertain?'返回详情核实':'取消'}</Button><Button busy={busy} disabled={!confirmed||uncertain} onClick={()=>void submit()}>确认关联</Button></footer>
 </div></Modal>;
}
function LoginAccountCard({user,canUpdate,onChanged}:{user:HumanUser;canUpdate:boolean;onChanged:()=>void}){
 const read=useCallback(()=>securityDirectory.account(user.id),[user.id]),state=useRuntimeRead(read);
 const canLink=useAccessGrant({action:'create',resource_type:'identity_binding'});
 const typeState=useRuntimeRead(useCallback(()=>securityDirectory.accountType(user.id),[user.id])),[typeBusy,setTypeBusy]=useState(false),[typeError,setTypeError]=useState('');
 const changeType=async(next:'admin'|'member')=>{if(typeBusy)return;setTypeBusy(true);setTypeError('');try{await securityDirectory.setAccountType(user.id,next);typeState.reload();onChanged();}catch(reason){setTypeError(adminError(reason instanceof Error?reason.message:'账号类型修改失败'));}finally{setTypeBusy(false);}};
 const [resetting,setResetting]=useState(false),[statusTarget,setStatusTarget]=useState<'enabled'|'disabled'>(),[linking,setLinking]=useState(false),[notice,setNotice]=useState<{tone:'green'|'amber';text:string}|null>(null);
 return <Card title="登录账号" actions={<>{state.data&&canUpdate&&<>{state.data.binding_id&&<Button variant="secondary" onClick={()=>{setNotice(null);setResetting(true);}}>重置密码</Button>}<Button variant="secondary" disabled={typeState.data==='super_admin'} title={typeState.data==='super_admin'?'超级管理员不可停用':undefined} onClick={()=>{setNotice(null);setStatusTarget(user.status==='enabled'?'disabled':'enabled');}}>{user.status==='enabled'?'停用账号':'启用账号'}</Button></>}</>}>
  {notice&&<Alert tone={notice.tone}>{notice.text}</Alert>}
  <ReadResult state={state}>{account=><>
   <dl className="security-directory-facts"><dt>账号类型</dt><dd>{typeState.data?accountTypeLabels[typeState.data]:'—'}</dd><dt>登录账号</dt><dd className="security-metadata-text">{account.username??'—'}</dd><dt>账号状态</dt><dd>{account.available?(account.enabled?'启用':'停用'):account.binding_id?adminDisplay(user.status):'—'}</dd><dt>来源</dt><dd>{account.binding_id?(account.managed?'平台创建':'已关联的外部账号'):'—'}</dd></dl>
   {typeError&&<Alert tone="red">{typeError}</Alert>}{typeState.data==='super_admin'&&<p className="muted">超级管理员唯一，不可停用、删除或降级。</p>}{canUpdate&&typeState.data==='member'&&<Button variant="secondary" busy={typeBusy} onClick={()=>void changeType('admin')}>设为管理员</Button>}{canUpdate&&typeState.data==='admin'&&<Button variant="secondary" busy={typeBusy} onClick={()=>void changeType('member')}>设为普通用户</Button>}
   {!account.available&&account.binding_id&&<Alert tone="amber">账号服务暂不可用，仅显示平台状态。</Alert>}
   {!account.binding_id&&<><Alert>尚未关联登录账号。</Alert>{canLink&&<Button variant="secondary" onClick={()=>{setNotice(null);setLinking(true);}}>关联已有登录账号</Button>}</>}
  </>}</ReadResult>
  {resetting&&<ResetPasswordDialog userId={user.id} onClose={()=>setResetting(false)} onDone={()=>{setResetting(false);setNotice({tone:'green',text:'密码已重置，下次登录生效。'});state.reload();onChanged();}}/>}
  {statusTarget&&<AccountStatusDialog userId={user.id} target={statusTarget} onClose={()=>setStatusTarget(undefined)} onDone={result=>{setStatusTarget(undefined);const settled=result.keycloak_synced||!state.data?.binding_id;setNotice(settled?{tone:'green',text:result.status==='enabled'?'账号状态已更新为启用。':'账号状态已更新为停用。'}:{tone:'amber',text:'平台状态已更新，登录服务同步未确认，请稍后在此页重试。'});state.reload();onChanged();}}/>}
  {linking&&<LinkAccountDialog userId={user.id} onClose={()=>setLinking(false)} onDone={()=>{setLinking(false);setNotice({tone:'green',text:'登录账号已关联。'});state.reload();onChanged();}}/>}
 </Card>;
}
function ChannelIdentityCard(){
 return <Card title="渠道身份"><dl className="security-directory-facts"><dt>企业微信</dt><dd>未配置渠道。配置企业微信渠道后可在此绑定。</dd><dt>飞书</dt><dd>未配置渠道。配置飞书渠道后可在此绑定。</dd></dl></Card>;
}
export function HumanDetail({id}:{id:string}){
 const read=useCallback(()=>securityDirectory.user(id),[id]),state=useRuntimeRead(read);
 const [deleting,setDeleting]=useState(false);
 const canUpdate=useAccessGrant({action:'update',resource_type:'platform_user',resource_id:id});
 const person=!state.loading&&!state.error&&state.data?.principal_kind==='human'?state.data:undefined;const labels=useAccountLabels(person?[person.id]:[],!!person);
 return <><PageHeader title="人员详情" actions={<>{state.data&&state.data.status!=='deleted'&&<Button variant="danger" disabled={!canUpdate} title={canUpdate?undefined:'没有删除人员的权限'} onClick={()=>setDeleting(true)}>删除人员</Button>}<Link className="button button-secondary" href="/security/users">返回用户目录</Link></>}/>{state.data?.status==='deleted'&&<Alert tone="amber">该人员已删除：不能登录，组织归属与角色已撤销，仅可查看历史。</Alert>}{deleting&&state.data&&<DeletePersonDialog userId={state.data.id} name={person?accountName(person.id,labels):String(state.data.id)} placements={[]} onClose={()=>{setDeleting(false);state.reload();}} onDeleted={()=>undefined}/>}<ReadResult state={state}>{user=><><Card title="稳定平台主体"><AccountIdentity id={user.id} labels={labels}/><Status value={user.status}/><p>主体类型：人员</p><p>创建：{date(user.created_at)} · 更新：{date(user.updated_at)}</p></Card><LoginAccountCard user={user} canUpdate={canUpdate&&user.status!=='deleted'} onChanged={state.reload}/><ChannelIdentityCard/></>}</ReadResult><HumanProfilePanel userId={id} parentReadable={!!state.data} enabled={state.data?.status==='enabled'}/>{state.data&&<><Memberships userId={state.data.id} name={person?accountName(person.id,labels):String(state.data.id)}/><details className="security-advanced"><summary>外部身份绑定（高级）</summary><BindingWindow userId={state.data.id} user={person} labels={labels}/></details></>}</>;
}

type OrganizationCommand={kind:'create_organization'}|{kind:'organization_status';organization:Organization}|{kind:'create_unit';organization:Organization;parent:OrganizationUnit|null}|{kind:'unit_status';unit:OrganizationUnit}|{kind:'move_unit';unit:OrganizationUnit;candidates:OrganizationUnit[];roots:OrganizationUnit[]};
const commandTitle=(command:OrganizationCommand)=>({create_organization:'新增组织',organization_status:'变更组织状态',create_unit:'新增组织单元',unit_status:'变更单元状态',move_unit:'移动组织单元'})[command.kind];
export function OrganizationCommandDialog({command,onClose,onSaved}:{command:OrganizationCommand;onClose:()=>void;onSaved:(row:Organization|OrganizationUnit)=>void}){
 const [name,setName]=useState(''),[code,setCode]=useState(''),[sort,setSort]=useState('0'),[target,setTarget]=useState('');
 const [lifecycle,setLifecycle]=useState<OrganizationStatus>('organization' in command?command.organization.status:'unit' in command?command.unit.status:'enabled');
 const [targetRoot,setTargetRoot]=useState('');
 const readTargets=useCallback(()=>command.kind==='move_unit'&&targetRoot?securityDirectory.descendants(command.unit.organization_id,targetRoot):Promise.resolve([] as OrganizationUnit[]),[command,targetRoot]);
 const targets=useRuntimeRead(readTargets);
 const moveCandidates=command.kind==='move_unit'?Array.from(new Map([...command.candidates,...(targets.data??[])].map(row=>[row.id,row])).values()):[];
 const [confirmed,setConfirmed]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState(''),[uncertain,setUncertain]=useState(false);
 const lock=useRef(false),live=useRef(true),generation=useRef(accessToken.sessionSnapshot());
 useEffect(()=>{live.current=true;return()=>{live.current=false;};},[]);
 const current=()=>live.current&&generation.current===accessToken.sessionSnapshot();
 const create=command.kind==='create_organization'||command.kind==='create_unit';
 async function submit(){
  if(lock.current||!confirmed||!current()||uncertain)return;
  if(!accessToken.read()){setError('会话已过期，请重新登录后读取组织事实');setConfirmed(false);return;}
  lock.current=true;setBusy(true);setError('');let sent=false;let retryable=false;
  try{
   if(create&&(!name.trim()||!code.trim()))throw new DataError('validation','请输入名称和编码');
   if(command.kind==='create_unit'&&(!sort.trim()||!Number.isSafeInteger(Number(sort))))throw new DataError('validation','排序值必须是整数');
   if(command.kind==='move_unit'&&target&&!moveCandidates.some(row=>row.id===target))throw new DataError('validation','请选择当前已读取的组织单元');
   sent=true;
   const result=command.kind==='create_organization'?await securityDirectory.createOrganization(name,code):command.kind==='organization_status'?await securityDirectory.setOrganizationStatus(command.organization.id,lifecycle):command.kind==='create_unit'?await securityDirectory.createUnit(command.organization.id,name,code,command.parent?.id??null,Number(sort)):command.kind==='unit_status'?await securityDirectory.setUnitStatus(command.unit,lifecycle):await securityDirectory.moveUnit(command.unit,target||null);
   if(current())onSaved(result);
  }catch(reason){
   if(!current())return;
   const rejected=reason instanceof HttpResponseError&&[400,401,403,404,409,422].includes(reason.status);
   const unknown=sent&&!rejected;retryable=!unknown;
   setUncertain(unknown);setConfirmed(false);
   setError(unknown?'未取得可验证的成功回执，操作结果待核实。请返回目录重新读取，勿重复提交。':reason instanceof DataError?reason.message:'操作未完成，请重新核对');
  }finally{if(current())setBusy(false);if(retryable)lock.current=false;}
 }
 const targetPending=command.kind==='move_unit'&&!!targetRoot&&(targets.loading||!!targets.error);
 const disabled=busy||uncertain;
 return <Modal open title={commandTitle(command)} dismissible={!busy} onClose={onClose}><div className="stack">
  {'organization' in command&&<p>组织：{command.organization.name}<Id>{command.organization.id}</Id></p>}{'unit' in command&&<p>组织单元：{command.unit.name}<Id>{command.unit.id}</Id></p>}
  {create&&<><Field label="名称" required><Input value={name} disabled={disabled} onChange={event=>{setName(event.target.value);setConfirmed(false);}}/></Field><Field label="编码" required><Input value={code} disabled={disabled} onChange={event=>{setCode(event.target.value);setConfirmed(false);}}/></Field></>}
  {command.kind==='create_unit'&&<><p>上级：{command.parent?.name??'组织根级'}</p><Field label="排序值"><Input type="number" step="1" value={sort} disabled={disabled} onChange={event=>{setSort(event.target.value);setConfirmed(false);}}/></Field></>}
  {(command.kind==='organization_status'||command.kind==='unit_status')&&<Field label="目标生命周期"><Select value={lifecycle} disabled={disabled} onChange={event=>{setLifecycle(event.target.value as OrganizationStatus);setConfirmed(false);}}><option value="enabled">启用</option><option value="disabled">停用</option><option value="archived">归档</option></Select></Field>}
  {command.kind==='move_unit'&&<><Field label="读取目标分支"><Select value={targetRoot} disabled={disabled} onChange={event=>{setTargetRoot(event.target.value);setTarget('');setConfirmed(false);}}><option value="">使用当前已读取的节点</option>{command.roots.map(row=><option key={row.id} value={row.id}>{row.name} · {row.id}</option>)}</Select></Field>{targetRoot&&targets.loading&&<Skeleton rows={1}/>} {targetRoot&&targets.error&&<ErrorState message={targets.error} onRetry={targets.reload}/>}<Field label="新的上级组织单元"><Select value={target} disabled={disabled||targetPending} onChange={event=>{setTarget(event.target.value);setConfirmed(false);}}><option value="">移动至组织根级</option>{moveCandidates.filter(row=>row.id!==command.unit.id).map(row=><option key={row.id} value={row.id}>{row.name} · {row.id}</option>)}</Select></Field><p className="muted">仅含已加载的节点。</p></>}
  <Alert tone="amber">请核对对象与变更。停用或归档影响当前组织范围，历史关系保留。</Alert>
  <Checkbox label="我已核对并确认以上组织变更" checked={confirmed} disabled={disabled} onChange={event=>setConfirmed(event.target.checked)}/>
  {error&&<Alert tone="red">{adminError(error)}</Alert>}<footer className="modal-footer"><Button variant="secondary" disabled={busy} onClick={onClose}>{uncertain?'返回目录核实':'取消'}</Button><Button busy={busy} disabled={!confirmed||uncertain||targetPending} onClick={()=>void submit()}>确认提交</Button></footer>
 </div></Modal>;
}
function Breadcrumb({path}:{path:string}){const parts=path.split(' / ').filter(Boolean);return <nav aria-label="所在位置"><ol className="org-breadcrumb">{parts.map((part,index)=><li key={index} aria-current={index===parts.length-1?'location':undefined}>{part}</li>)}</ol></nav>;}
function UnitLeaderControls({unit,people,disabled,onChanged}:{unit:OrganizationUnit;people:{id:string;name:string}[];disabled:boolean;onChanged:(row:OrganizationUnit)=>void}){
 const [open,setOpen]=useState(false),[choice,setChoice]=useState(''),[busy,setBusy]=useState(false),[error,setError]=useState('');
 const apply=async(userId:string|null)=>{if(busy)return;setBusy(true);setError('');try{const row=await securityDirectory.setUnitLeader(unit,userId);setOpen(false);setChoice('');onChanged(row);}catch(reason){setError(reason instanceof Error?reason.message:'设置负责人失败');}finally{setBusy(false);}};
 return <><Button variant="secondary" disabled={disabled||busy} onClick={()=>{setChoice(unit.leader_user_id??'');setError('');setOpen(true);}}>设置负责人</Button>{unit.leader_user_id&&<Button variant="secondary" disabled={disabled||busy} onClick={()=>void apply(null)}>清除负责人</Button>}
  <Modal open={open} title={'设置负责人 · '+unit.name} dismissible={!busy} onClose={()=>setOpen(false)} footer={<><Button variant="secondary" disabled={busy} onClick={()=>setOpen(false)}>取消</Button><Button busy={busy} disabled={!choice} onClick={()=>void apply(choice)}>确认设置</Button></>}>
   {error&&<Alert tone="red">{error}</Alert>}<p className="muted">负责人必须是已启用的人员；人员停用或删除后会自动清除。</p>
   <Field label="选择人员"><Select aria-label="选择负责人" value={choice} onChange={event=>setChoice(event.target.value)}><option value="">请选择</option>{people.map(person=><option key={person.id} value={person.id}>{person.name}</option>)}</Select></Field></Modal></>;
}

export function OrganizationDirectory(){
 const read=useCallback(()=>loadDirectoryData(),[]),state=useRuntimeRead(read);
 const [showArchived,setShowArchived]=useState(false),[removing,setRemoving]=useState<{kind:NodeKind;id:string;name:string;forecast:ReturnType<typeof forecastRemoval>}>();
 const full=state.data,data=full&&(showArchived?full:{...withoutArchived(full),raw:full.raw});
 const [selectedKey,setSelectedKey]=useState(''),[collapsed,setCollapsed]=useState<ReadonlySet<string>>(new Set()),[treeQuery,setTreeQuery]=useState(''),[memberQuery,setMemberQuery]=useState(''),[includeDescendants,setIncludeDescendants]=useState(true),[page,setPage]=useState(1);
 const [command,setCommand]=useState<OrganizationCommand>(),[notice,setNotice]=useState(''),[metadata,setMetadata]=useState<OrganizationMetadataTarget>(),[unitImport,setUnitImport]=useState(false),[assigning,setAssigning]=useState(false);
 const rows=data?organizationTreeRows(data,treeQuery,collapsed):[];
 const fallback=data?nodeKey('organization',data.organizations[0]?.id??''):'';
 const key=data&&(data.organizations.some(row=>nodeKey('organization',row.id)===selectedKey)||data.units.some(row=>nodeKey('unit',row.id)===selectedKey))?selectedKey:fallback;
 const kind:NodeKind=key.startsWith('unit:')?'unit':'organization',id=key.slice(key.indexOf(':')+1);
 const rawUnit=data?.raw.units.find(row=>row.id===id&&kind==='unit'),rawOrganization=data?.raw.organizations.find(row=>row.id===(kind==='unit'?rawUnit?.organization_id:id));
 const canUpdateMetadata=useAccessGrant({resource_type:kind==='unit'?'organization_unit':'organization',action:'update',resource_id:id||undefined});
 const canImportUnits=useAccessGrant({action:'create',resource_type:'organization_unit'});
 const canAddMember=useAccessGrant({action:'create',resource_type:'organization_membership'});
 const canRemove=useAccessGrant(kind==='unit'?{action:'delete',resource_type:'organization_unit',resource_id:id||undefined}:{action:'update',resource_type:'organization',resource_id:id||undefined});
 const archivedNode=(kind==='unit'?rawUnit?.status:rawOrganization?.status)==='archived';
 const reload=state.reload;
 const list=data&&id?nodeMembers(data,{kind,id},includeDescendants,memberQuery):undefined;
 const currentPage=Math.min(page,Math.max(1,Math.ceil((list?.rows.length??0)/8)));
 const toggle=(nodeId:string)=>setCollapsed(current=>{const next=new Set(current);if(next.has(nodeId))next.delete(nodeId);else next.add(nodeId);return next;});
 const choose=(nodeId:string)=>{setSelectedKey(nodeId);setMemberQuery('');setPage(1);};
 const roots=data?data.raw.units.filter(row=>rawOrganization&&row.organization_id===rawOrganization.id&&(!row.parent_id||!data.raw.units.some(other=>other.id===row.parent_id))):[];
 const orgUnits=data?.raw.units.filter(row=>row.organization_id===rawOrganization?.id)??[];
 const done=(row:Organization|OrganizationUnit)=>{setCommand(undefined);setNotice('已确认 '+row.name+' · '+row.id+' · '+adminDisplay(row.status)+' · 更新 '+date(row.updated_at));reload();};
 return <><PageHeader title="组织架构" description="管理组织与层级，查看各部门成员。" actions={<><Link className="button button-secondary" href="/security/users">查看用户归属</Link><Button variant="secondary" disabled={!rawOrganization||!canImportUnits} onClick={()=>setUnitImport(true)}>导入组织单元</Button><Button onClick={()=>setCommand({kind:'create_organization'})}>新增组织</Button></>}/>
  {notice&&<Alert tone="green">{notice}</Alert>}
  <ReadResult state={state}>{loaded=>loaded.partial&&<Alert tone="amber">仅显示部分数据：目录超过读取上限或已到授权读取范围，成员数量可能偏少。</Alert>}</ReadResult>
  {data&&<div className="security-directory-org-grid organization-tree-layout">
   <Card title="组织结构" actions={<Checkbox label="显示已归档" checked={showArchived} onChange={event=>setShowArchived(event.target.checked)}/>}><Input aria-label="搜索组织名称或编码" placeholder="组织名称或编码" value={treeQuery} onChange={event=>setTreeQuery(event.target.value)}/>
    <OrgTree label="组织结构树" rows={rows.map(node=>({key:node.key,kind:node.kind,label:node.name,code:node.code,depth:node.depth,hasChildren:node.hasChildren,expanded:node.expanded,selected:node.key===key,muted:node.status!=='enabled',tag:node.status!=='enabled'?adminDisplay(node.status):undefined,subtitle:node.leaderUserId?'负责人 '+(data.people.find(person=>person.id===node.leaderUserId)?.name??node.leaderUserId.slice(0,8)):undefined,count:node.memberCount}))} onToggle={toggle} onSelect={choose} empty={<Empty title="未找到组织节点"/>}/></Card>
   <div className="stack">
    {rawOrganization&&<Card title={kind==='unit'?(rawUnit?.name??''):rawOrganization.name} actions={<Status value={kind==='unit'?(rawUnit?.status??''):rawOrganization.status}/>}>
     <Breadcrumb path={kind==='unit'?unitPath(data,id):rawOrganization.name}/>
     <dl className="security-directory-facts"><dt>稳定平台 ID</dt><dd><Id>{id}</Id></dd><dt>编码</dt><dd>{kind==='unit'?rawUnit?.code:rawOrganization.code}</dd>{kind==='unit'&&rawUnit&&<><dt>排序值</dt><dd>{rawUnit.sort_order}</dd><dt>负责人</dt><dd>{rawUnit.leader_user_id?(data.people.find(person=>person.id===rawUnit.leader_user_id)?.name??rawUnit.leader_user_id.slice(0,8)):'未设置'}</dd></>}<dt>最近更新</dt><dd>{date(kind==='unit'?(rawUnit?.updated_at??null):rawOrganization.updated_at)}</dd></dl>
     <div className="actions wrap">
      {kind==='unit'&&rawUnit&&<UnitLeaderControls unit={rawUnit} people={data.people.filter(person=>person.status==='enabled')} disabled={!canUpdateMetadata||archivedNode} onChanged={row=>{setNotice('已更新 '+row.name+' 的负责人');reload();}}/>}
      <Button variant="secondary" disabled={!canUpdateMetadata||archivedNode} onClick={()=>{setNotice('');setMetadata(kind==='unit'?{kind:'unit',id,organizationId:rawOrganization.id}:{kind:'organization',id});}}>{kind==='unit'?'编辑单元资料':'编辑组织资料'}</Button>
      <Button variant="secondary" disabled={archivedNode} onClick={()=>setCommand({kind:'create_unit',organization:rawOrganization,parent:kind==='unit'?(rawUnit??null):null})}>{kind==='unit'?'新增下级单元':'新增根级单元'}</Button>
      <Button variant="secondary" disabled={archivedNode} onClick={()=>setCommand(kind==='unit'&&rawUnit?{kind:'unit_status',unit:rawUnit}:{kind:'organization_status',organization:rawOrganization})}>{kind==='unit'?'变更单元状态':'变更组织状态'}</Button>
      {kind==='unit'&&rawUnit&&<Button variant="secondary" disabled={archivedNode} onClick={()=>setCommand({kind:'move_unit',unit:rawUnit,candidates:orgUnits,roots:roots??[]})}>移动单元</Button>}{!archivedNode&&<RealRoleAssignment key={key} initialNode={{kind,id}} onSaved={reload}/>}<Button variant="danger" disabled={!canRemove||archivedNode} title={canRemove?undefined:'没有删除权限'} onClick={()=>setRemoving({kind,id,name:kind==='unit'?(rawUnit?.name??''):rawOrganization.name,forecast:forecastRemoval(data,{kind,id})})}>{kind==='unit'?'删除部门':'删除组织'}</Button></div></Card>}
    <Card title={'成员 · '+(list?.total??0)} actions={<Button disabled={kind!=='unit'||!canAddMember||rawUnit?.status!=='enabled'||archivedNode} title={kind!=='unit'?'请先选择部门':!canAddMember?'没有维护组织归属的权限':undefined} onClick={()=>setAssigning(true)}>添加成员</Button>}>
     <div className="filter-bar"><Input aria-label="搜索成员" placeholder="姓名 / 账号" value={memberQuery} onChange={event=>{setMemberQuery(event.target.value);setPage(1);}}/><Checkbox label="包含下级部门" checked={includeDescendants||kind==='organization'} disabled={kind==='organization'} onChange={event=>{setIncludeDescendants(event.target.checked);setPage(1);}}/></div>
     {list&&<><p className="muted">启用 {list.enabled} · 停用 {list.disabled}</p>
      <Table rows={list.rows.slice((currentPage-1)*8,currentPage*8)} rowKey={row=>row.person.id} columns={[{key:'name',title:'姓名',render:row=><Link href={'/security/users/'+row.person.id}>{row.person.name}</Link>},{key:'account',title:'账号',render:row=>row.person.account||'—'},{key:'unit',title:'所属部门',render:row=>row.placements.map(place=>place.path+(place.primary?'（主归属）':'')).join('；')||'—'},{key:'status',title:'状态',render:row=><Status value={row.person.status}/>},{key:'actions',title:'操作',render:row=><div className="membership-action-list">{row.placements.map(place=><div key={place.unitId} className="membership-action-row">{row.placements.length>1&&<small className="muted">{place.path}</small>}<MembershipActions data={data} userId={row.person.id} userName={row.person.name} unitId={place.unitId} primary={place.primary} onChanged={reload}/></div>)}</div>}]}/>
      <Pagination count={list.rows.length} page={currentPage} onChange={setPage}/></>}
    </Card></div></div>}
  {removing&&<RemoveNodeDialog kind={removing.kind} name={removing.name} forecast={removing.forecast} run={()=>removing.kind==='unit'?securityDirectory.removeUnit(removing.id):securityDirectory.removeOrganization(removing.id)} onClose={()=>{setRemoving(undefined);reload();}} onRemoved={outcome=>setNotice((removing.kind==='unit'?'部门':'组织')+(outcome.outcome==='deleted'?'已删除。':'已归档。'))}/>}
  {command&&<OrganizationCommandDialog command={command} onClose={()=>{setCommand(undefined);reload();}} onSaved={done}/>}
  {metadata&&<RealOrganizationMetadataEditor key={metadata.kind+':'+metadata.id} target={metadata} onClose={()=>{setMetadata(undefined);reload();}} onSaved={row=>{setMetadata(undefined);setNotice('资料保存已确认：'+row.name+' · '+row.id+' · 版本 '+row.revision+' · 编码 '+row.code+('sort_order' in row?' · 排序 '+row.sort_order:'')+' · 更新 '+date(row.updated_at));reload();}}/>}
  {unitImport&&rawOrganization&&<UnitImport organization={rawOrganization} onClose={()=>{setUnitImport(false);reload();}}/>}
  {assigning&&data&&kind==='unit'&&<AssignUsersDialog data={data} unit={{id,path:unitPath(data,id)}} onClose={()=>setAssigning(false)} onDone={reload}/>}</>;
}
