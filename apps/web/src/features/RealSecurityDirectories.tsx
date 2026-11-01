import {useCallback,useEffect,useRef,useState,useSyncExternalStore,type ReactNode} from 'react';
import {accessToken} from '../data/access';
import {accountName,type AccountLabel} from '../data/account-labels';
import {useAccountLabels} from '../ui/use-account-labels';
import {adminDisplay,adminError} from '../data/admin-display';
import {DataError,HttpResponseError} from '../data/contracts';
import {directoryCanContinue,securityDirectory,type DirectoryPage,type DirectoryWindow,type HumanIdentityBinding,type HumanUser,type Organization,type OrganizationStatus,type OrganizationUnit} from '../data/security-directory';
import {Alert,Button,Card,Checkbox,Empty,ErrorState,Field,Input,Modal,PageHeader,Select,Skeleton,Status,Table} from '../ui/components';
import {Link} from '../ui/router';
import {useAccessGrant} from '../ui/access';
import {SecurityNavigation} from './SecurityNavigation';
import {ManualIdentityBinding} from './ManualIdentityBinding';
import {HumanProfilePanel,RealOrganizationMetadataEditor,type OrganizationMetadataTarget} from './RealSecurityMetadataEditors';
import {useRuntimeRead} from './RuntimeInteraction';
import './security-overview.css';
import './security-directories.css';

type ReadState<T>={loading:boolean;error?:string;data?:T;reload:()=>void};
export type SecurityDirectoryView='users'|'user'|'organizations'|'providers'|'bindings';
function date(value:string|null){return value===null?'—':new Date(value).toLocaleString('zh-CN',{hour12:false});}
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
 return <div className="security-directory-paging"><Alert tone={horizon?'amber':'blue'}>{horizon?'已到授权结果读取窗口上限，已授权结果尚未读完；不能继续翻页。':page.next_offset===null?'已到已授权结果末页；不代表源全量记录。':'已授权结果尚未读完，可继续下一窗口。'}</Alert><nav className="pagination" aria-label="目录窗口分页"><span className="muted">授权结果起点 {offset} · 本页可见 {page.items.length} 条</span><Button variant="secondary" disabled={!onPrevious} onClick={onPrevious}>上一窗口</Button><Button variant="secondary" disabled={!onNext||horizon} onClick={onNext}>下一窗口</Button></nav></div>;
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
 return <><PageHeader title="身份提供方" description="已注册身份源的稳定平台标识与当前状态" actions={<Link className="button button-secondary" href="/security/identity-bindings">查看人员身份映射</Link>}/><SecurityNavigation active="identity-bindings"/><Card title="身份源目录"><ReadResult state={state}>{page=><><Table rows={page.items} rowKey={row=>row.id} columns={[{key:'name',title:'身份源',render:row=><><strong>{row.name}</strong><Id>{row.id}</Id></>},{key:'issuer',title:'签发方',render:row=><span className="security-metadata-text">{row.issuer}</span>},{key:'status',title:'状态',render:row=><Status value={row.status}/>},{key:'updated',title:'最近更新',render:row=>date(row.updated_at)}]}/><DirectoryPaging page={page} offset={state.offset} onPrevious={state.previous} onNext={state.next}/></>}</ReadResult></Card><Alert>此处仅查看已授权的身份源。注册、信任配置和真实身份变更需独立复核，不从目录读取自动执行。</Alert></>;
}
function BindingWindow({userId,user,labels}:{userId:string;user?:HumanUser;labels:ReadonlyMap<string,AccountLabel>}){
 const read=useCallback((window:DirectoryWindow)=>securityDirectory.bindings(userId,window),[userId]),state=useDirectoryWindow(read);
 const [selectedId,setSelectedId]=useState('');
 const selected=state.data?.items.find(row=>row.id===selectedId);
 return <div className="detail-layout"><Card title="人员身份映射记录" actions={user&&<ManualIdentityBinding key={user.id} user={user}/>}><ReadResult state={state}>{page=><><Table rows={page.items} rowKey={row=>row.id} columns={[{key:'binding',title:'绑定',render:row=><button className="link-button security-metadata-text" onClick={()=>setSelectedId(row.id)}>{row.id}</button>},{key:'provider',title:'身份源平台 ID',render:row=><Id>{row.identity_provider_id}</Id>},{key:'subject',title:'来源内主体标识',render:row=><span className="security-metadata-text">{row.subject}</span>},{key:'status',title:'状态',render:row=><Status value={row.status}/>} ]}/><DirectoryPaging page={page} offset={state.offset} onPrevious={state.previous} onNext={state.next}/></>}</ReadResult></Card><Card title="绑定事实">{selected?<BindingFacts binding={selected} labels={labels}/>:<Empty title="选择绑定查看事实" description="仅查看所选人员的可读绑定；不会从姓名或手机号匹配身份。"/>}<Link href="/security/identity-providers">查看已授权身份源</Link><Alert>身份绑定记录与人员的平台用户记录使用不同稳定 ID。身份源详情需独立授权；存在冲突时保持隔离，不自动合并或重新绑定。</Alert></Card></div>;
}
function BindingFacts({binding,labels}:{binding:HumanIdentityBinding;labels:ReadonlyMap<string,AccountLabel>}){return <dl className="security-directory-facts"><dt>平台用户</dt><dd><AccountIdentity id={binding.platform_user_id} labels={labels}/></dd><dt>身份提供方</dt><dd><Id>{binding.identity_provider_id}</Id></dd><dt>来源内主体标识</dt><dd className="security-metadata-text">{binding.subject}</dd><dt>绑定状态</dt><dd><Status value={binding.status}/></dd><dt>创建时间</dt><dd>{date(binding.created_at)}</dd><dt>解绑时间</dt><dd>{date(binding.unbound_at)}</dd></dl>;}
export function HumanBindingDirectory(){
 const read=useCallback(()=>securityDirectory.users(),[]),state=useRuntimeRead(read);const [selected,setSelected]=useState('');
 const user=state.data?.find(row=>row.id===selected);
 const ids=!state.loading&&!state.error?(state.data??[]).filter(row=>row.principal_kind==='human').map(row=>row.id):[];const labels=useAccountLabels(ids,ids.length>0);
 return <><PageHeader title="渠道身份映射" description="按稳定平台用户查看可信来源内的绑定"/><SecurityNavigation active="identity-bindings"/><Card title="选择人员"><ReadResult state={state}>{users=>users.length?<Field label="平台用户"><Select value={user?.id??''} onChange={event=>setSelected(event.target.value)}><option value="">请选择已读取的人员</option>{users.map(row=><option key={row.id} value={row.id}>{accountName(row.id,labels)} · {row.id} · {adminDisplay(row.status)}</option>)}</Select></Field>:<Empty title="暂无可读人员"/>}</ReadResult></Card>{user?<BindingWindow key={user.id} userId={user.id} user={!state.loading&&!state.error?user:undefined} labels={labels}/>:<Alert>请先选择可读用户。尚未读取任何用户的身份绑定。</Alert>}</>;
}
export function HumanDirectory(){
 const read=useCallback(()=>securityDirectory.users(),[]),state=useRuntimeRead(read);const [query,setQuery]=useState(''),[filter,setFilter]=useState(''),[creating,setCreating]=useState(false),[created,setCreated]=useState<HumanUser>();
 const canCreate=useAccessGrant({action:'create',resource_type:'platform_user'});
 const ids=!state.loading&&!state.error?(state.data??[]).filter(row=>row.principal_kind==='human').map(row=>row.id):[];const labels=useAccountLabels(ids,ids.length>0);
 return <><PageHeader title="组织与安全" description="人员的稳定平台标识、生命周期和组织归属" actions={<Button disabled={!canCreate} onClick={()=>setCreating(true)}>新增用户</Button>}/><SecurityNavigation active="users"/>{created&&<Alert tone="green">已创建稳定平台用户：<Link href={'/security/users/'+created.id}><AccountIdentity id={created.id} labels={labels}/></Link> · {adminDisplay(created.status)}；尚未绑定外部身份或授予角色。</Alert>}<div className="detail-layout"><Card title="人员目录"><div className="filter-bar"><Input aria-label="搜索平台用户 ID" placeholder="稳定平台 ID" value={query} onChange={event=>setQuery(event.target.value)}/><Select aria-label="用户状态" value={filter} onChange={event=>setFilter(event.target.value)}><option value="">全部状态</option><option value="enabled">启用</option><option value="disabled">停用</option></Select><Button variant="secondary" onClick={state.reload}>刷新</Button></div><ReadResult state={state}>{users=><Table rows={users.filter(row=>row.id.includes(query.trim())&&(!filter||row.status===filter))} rowKey={row=>row.id} columns={[{key:'id',title:'平台用户',render:row=><Link href={'/security/users/'+row.id}><AccountIdentity id={row.id} labels={labels}/></Link>},{key:'kind',title:'主体类型',render:()=> '人员'},{key:'status',title:'状态',render:row=><Status value={row.status}/>},{key:'created',title:'创建时间',render:row=>date(row.created_at)},{key:'updated',title:'最近更新',render:row=>date(row.updated_at)}]}/>}</ReadResult></Card><Card title="角色与身份"><p>组织归属不自动授予业务角色；平台角色和业务角色独立管理。</p><div className="stack"><Link href="/security/platform-roles">管理平台角色</Link><Link href="/security/business-roles">管理业务角色</Link><Link href="/security/identity-bindings">查看身份映射</Link><Link href="/security/identity-providers">查看身份源</Link></div><Alert tone="amber">当前目录仅显示已授权的基本事实，不代表全部用户。选择用户后，可按独立资料权限查看和维护个人资料。</Alert></Card></div>{creating&&<HumanCommandDialog onClose={()=>{setCreating(false);state.reload();}} onSaved={row=>{setCreating(false);setCreated(row);state.reload();}}/>}</>;
}
function Memberships({userId}:{userId:string}){
 const read=useCallback(()=>securityDirectory.memberships(userId),[userId]),state=useRuntimeRead(read);
 return <Card title="组织归属"><ReadResult state={state}>{memberships=><><Table rows={memberships} rowKey={row=>row.id} columns={[{key:'unit',title:'组织单元 ID',render:row=><Id>{row.organization_unit_id}</Id>},{key:'type',title:'归属类型',render:row=>row.membership_type},{key:'primary',title:'主归属',render:row=>row.is_primary?'是':'否'},{key:'status',title:'记录状态',render:row=><Status value={row.status}/>},{key:'period',title:'有效区间',render:row=>date(row.effective_from)+' — '+(row.effective_to?date(row.effective_to):'无结束时间')}]}/><p className="muted">仅显示当前有权读取的关系。记录处于有效状态也不能单独证明当前权限有效；组织、节点及有效期仍由服务端验证。</p></>}</ReadResult></Card>;
}
export function HumanCommandDialog({user,onClose,onSaved}:{user?:HumanUser;onClose:()=>void;onSaved:(row:HumanUser)=>void}){
 const labels=useAccountLabels(user?.principal_kind==='human'?[user.id]:[],user?.principal_kind==='human');
 const [status,setStatus]=useState<HumanUser['status']>(user?.status??'enabled'),[confirmed,setConfirmed]=useState(false),[busy,setBusy]=useState(false),[uncertain,setUncertain]=useState(false),[error,setError]=useState('');
 const lock=useRef(false),live=useRef(true),generation=useRef(accessToken.sessionSnapshot());
 useEffect(()=>{live.current=true;return()=>{live.current=false;};},[]);
 const current=()=>live.current&&generation.current===accessToken.sessionSnapshot();
 async function submit(){
  if(lock.current||!confirmed||!current()||uncertain)return;
  if(!accessToken.read()){setError('会话已过期，请重新登录后读取用户事实');setConfirmed(false);return;}
  lock.current=true;setBusy(true);setError('');let retryable=false;
  try{const result=user?await securityDirectory.setUserStatus(user.id,status):await securityDirectory.createUser();if(current())onSaved(result);}
  catch(reason){if(!current())return;retryable=reason instanceof HttpResponseError&&[400,401,403,404,409,422].includes(reason.status);setUncertain(!retryable);setConfirmed(false);setError(retryable?'服务端拒绝本次用户操作，请重新核对权限、最后管理员保护和当前状态。':'未取得可验证的成功回执，操作结果待核实。请返回目录重新读取，勿重复创建或提交。');}
  finally{if(current())setBusy(false);if(retryable)lock.current=false;}
 }
 return <Modal open title={user?'变更用户状态':'新增人员'} dismissible={!busy} onClose={onClose}><div className="stack">{user?<><AccountIdentity id={user.id} labels={labels}/><p>当前状态：<Status value={user.status}/></p><Field label="目标用户状态"><Select disabled={busy||uncertain} value={status} onChange={event=>{setStatus(event.target.value as HumanUser['status']);setConfirmed(false);}}><option value="enabled">启用</option><option value="disabled">停用</option></Select></Field><Alert tone="amber">停用会阻止该人员后续访问；稳定平台 ID、历史任务和业务事实保留。服务端重新校验当前权限和最后管理员保护。</Alert></>:<Alert>创建一个新的稳定平台用户。此操作不设置姓名、手机号或邮箱，不绑定外部身份，也不自动分配角色或授予权限。</Alert>}<Checkbox label={user?'我已核对用户与启停影响':'我确认创建新的稳定平台用户'} checked={confirmed} disabled={busy||uncertain} onChange={event=>setConfirmed(event.target.checked)}/>{error&&<Alert tone="red">{adminError(error)}</Alert>}<footer className="modal-footer"><Button variant="secondary" disabled={busy} onClick={onClose}>{uncertain?'返回目录核实':'取消'}</Button><Button busy={busy} disabled={!confirmed||uncertain||!!user&&status===user.status} onClick={()=>void submit()}>确认提交</Button></footer></div></Modal>;
}
export function HumanDetail({id}:{id:string}){
 const read=useCallback(()=>securityDirectory.user(id),[id]),state=useRuntimeRead(read);const [editing,setEditing]=useState<HumanUser>(),[receipt,setReceipt]=useState<HumanUser>();
 const canUpdate=useAccessGrant({action:'update',resource_type:'platform_user',resource_id:id});
 const person=!state.loading&&!state.error&&state.data?.principal_kind==='human'?state.data:undefined;const labels=useAccountLabels(person?[person.id]:[],!!person);
 return <><PageHeader title="人员详情" actions={<Link className="button button-secondary" href="/security/users">返回用户目录</Link>}/><SecurityNavigation active="users"/>{receipt&&<Alert tone="green">用户状态已确认：<AccountIdentity id={receipt.id} labels={labels}/> · {adminDisplay(receipt.status)} · {date(receipt.updated_at)}</Alert>}<ReadResult state={state}>{user=><><Card title="稳定平台主体" actions={<Button disabled={!canUpdate} onClick={()=>setEditing(user)}>变更用户状态</Button>}><AccountIdentity id={user.id} labels={labels}/><Status value={user.status}/><p>主体类型：人员</p><p>创建：{date(user.created_at)} · 更新：{date(user.updated_at)}</p><Alert tone="amber">基本身份、个人资料、组织关系与身份绑定分别授权。</Alert></Card></>}</ReadResult><HumanProfilePanel userId={id} parentReadable={!!state.data} enabled={state.data?.status==='enabled'}/>{state.data&&<><Memberships userId={state.data.id}/><BindingWindow userId={state.data.id} user={person} labels={labels}/></>}{editing&&<HumanCommandDialog user={editing} onClose={()=>{setEditing(undefined);state.reload();}} onSaved={row=>{setEditing(undefined);setReceipt(row);state.reload();}}/>}</>;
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
  {command.kind==='move_unit'&&<><Field label="读取目标分支"><Select value={targetRoot} disabled={disabled} onChange={event=>{setTargetRoot(event.target.value);setTarget('');setConfirmed(false);}}><option value="">使用当前已读取的节点</option>{command.roots.map(row=><option key={row.id} value={row.id}>{row.name} · {row.id}</option>)}</Select></Field>{targetRoot&&targets.loading&&<Skeleton rows={1}/>} {targetRoot&&targets.error&&<ErrorState message={targets.error} onRetry={targets.reload}/>}<Field label="新的上级组织单元"><Select value={target} disabled={disabled||targetPending} onChange={event=>{setTarget(event.target.value);setConfirmed(false);}}><option value="">移动至组织根级</option>{moveCandidates.filter(row=>row.id!==command.unit.id).map(row=><option key={row.id} value={row.id}>{row.name} · {row.id}</option>)}</Select></Field><p className="muted">仅列出当前读取范围内的单元；其余节点未读取。服务端将重新验证同组织、循环与当前权限。</p></>}
  <Alert tone="amber">请核对对象及变更。停用或归档会影响当前组织范围，历史关系保留；权限与最后管理员保护由服务端再次校验。目录读取不会自动执行变更。</Alert>
  <Checkbox label="我已核对并确认以上组织变更" checked={confirmed} disabled={disabled} onChange={event=>setConfirmed(event.target.checked)}/>
  {error&&<Alert tone="red">{adminError(error)}</Alert>}<footer className="modal-footer"><Button variant="secondary" disabled={busy} onClick={onClose}>{uncertain?'返回目录核实':'取消'}</Button><Button busy={busy} disabled={!confirmed||uncertain||targetPending} onClick={()=>void submit()}>确认提交</Button></footer>
 </div></Modal>;
}
function UnitDetail({organization,root,roots,onCommand,onMetadata}:{organization:Organization;root:OrganizationUnit;roots:OrganizationUnit[];onCommand:(command:OrganizationCommand)=>void;onMetadata:(target:OrganizationMetadataTarget)=>void}){
 const read=useCallback(()=>securityDirectory.descendants(organization.id,root.id),[organization.id,root.id]),state=useRuntimeRead(read);const [selectedId,setSelectedId]=useState('');
 const visible=[root,...(state.data??[])],selected=visible.find(row=>row.id===selectedId)??root;
 const canUpdateMetadata=useAccessGrant({resource_type:'organization_unit',action:'update',resource_id:selected.id});
 return <><Card title="组织单元事实" actions={<Status value={selected.status}/>}><strong>{selected.name}</strong><dl className="security-directory-facts"><dt>稳定平台 ID</dt><dd><Id>{selected.id}</Id></dd><dt>编码</dt><dd>{selected.code}</dd><dt>父单元 ID</dt><dd>{selected.parent_id?<Id>{selected.parent_id}</Id>:'组织根级'}</dd><dt>排序值</dt><dd>{selected.sort_order}</dd><dt>最近更新</dt><dd>{date(selected.updated_at)}</dd></dl><div className="actions wrap"><Button variant="secondary" disabled={!canUpdateMetadata} onClick={()=>onMetadata({kind:'unit',id:selected.id,organizationId:organization.id})}>编辑单元资料</Button><Button variant="secondary" onClick={()=>onCommand({kind:'create_unit',organization,parent:selected})}>新增下级单元</Button><Button variant="secondary" onClick={()=>onCommand({kind:'unit_status',unit:selected})}>变更单元状态</Button><Button variant="secondary" disabled={state.loading||!!state.error} onClick={()=>onCommand({kind:'move_unit',unit:selected,candidates:Array.from(new Map([...roots,...visible].map(row=>[row.id,row])).values()),roots})}>移动单元</Button></div></Card><Card title="当前根节点的可读层级"><ReadResult state={state}>{descendants=><><Table rows={[root,...descendants]} rowKey={row=>row.id} columns={[{key:'name',title:'单元',render:row=><button className="link-button" onClick={()=>setSelectedId(row.id)}>{row.name}</button>},{key:'code',title:'编码',render:row=>row.code},{key:'parent',title:'父单元',render:row=>row.parent_id?(visible.find(parent=>parent.id===row.parent_id)?.name??'未读取的父单元'):'组织根级'},{key:'status',title:'状态',render:row=><Status value={row.status}/>} ]}/><Alert>当前层级经过逐节点授权过滤，可能缺少父节点或下级节点；不是完整组织树。组织归属不自动授予业务权限。</Alert></>}</ReadResult></Card></>;
}
function OrganizationUnits({organization,onCommand,onMetadata}:{organization:Organization;onCommand:(command:OrganizationCommand)=>void;onMetadata:(target:OrganizationMetadataTarget)=>void}){
 const read=useCallback((window:DirectoryWindow)=>securityDirectory.roots(organization.id,window),[organization.id]),state=useDirectoryWindow(read);const [selected,setSelected]=useState('');const root=state.data?.items.find(row=>row.id===selected);
 const canUpdateMetadata=useAccessGrant({resource_type:'organization',action:'update',resource_id:organization.id});
 return <div className="security-directory-org-grid"><Card title={organization.name+' · 根级单元'} actions={<Button variant="secondary" onClick={()=>onCommand({kind:'create_unit',organization,parent:null})}>新增根级单元</Button>}><Id>{organization.id}</Id><p>编码：{organization.code} · <Status value={organization.status}/></p><div className="actions wrap"><Button variant="secondary" disabled={!canUpdateMetadata} onClick={()=>onMetadata({kind:'organization',id:organization.id})}>编辑组织资料</Button><Button variant="secondary" onClick={()=>onCommand({kind:'organization_status',organization})}>变更组织状态</Button></div><ReadResult state={state}>{page=><><div className="organization-tree" role="group" aria-label="已授权根级单元">{page.items.map(row=><button key={row.id} className={'organization-tree-node '+(selected===row.id?'selected':'')} aria-pressed={selected===row.id} onClick={()=>setSelected(row.id)}><strong>{row.name}</strong><Status value={row.status}/></button>)}{!page.items.length&&<Empty title="本窗口无可见根级单元"/>}</div><DirectoryPaging page={page} offset={state.offset} onPrevious={state.previous} onNext={state.next}/></>}</ReadResult></Card><div className="stack">{root?<UnitDetail key={root.id} organization={organization} root={root} roots={state.data?.items??[]} onCommand={onCommand} onMetadata={onMetadata}/>:<Card title="组织单元"><Empty title="选择根级单元查看可读层级" description="尚未读取任何根节点的下级单元。"/></Card>}</div></div>;
}
export function OrganizationDirectory(){
 const read=useCallback((window:DirectoryWindow)=>securityDirectory.organizations(window),[]),state=useDirectoryWindow(read);const [selected,setSelected]=useState(''),[command,setCommand]=useState<OrganizationCommand>(),[notice,setNotice]=useState(''),[revision,setRevision]=useState(0),[metadata,setMetadata]=useState<OrganizationMetadataTarget>();
 const organization=state.data?.items.find(row=>row.id===selected);
 return <><PageHeader title="组织架构" description="按当前授权读取组织与层级，维护已有组织命令" actions={<><Link className="button button-secondary" href="/security/users">查看用户归属</Link><Button onClick={()=>setCommand({kind:'create_organization'})}>新增组织</Button></>}/><SecurityNavigation active="organizations"/>{notice&&<Alert tone="green">{notice}</Alert>}<Card title="组织目录"><ReadResult state={state}>{page=><><Table rows={page.items} rowKey={row=>row.id} columns={[{key:'name',title:'组织',render:row=><button className="link-button" onClick={()=>setSelected(row.id)}>{row.name}</button>},{key:'id',title:'稳定平台 ID',render:row=><Id>{row.id}</Id>},{key:'code',title:'编码',render:row=>row.code},{key:'status',title:'生命周期',render:row=><Status value={row.status}/>} ]}/><DirectoryPaging page={page} offset={state.offset} onPrevious={state.previous} onNext={state.next}/></>}</ReadResult></Card>{organization?<OrganizationUnits key={organization.id+':'+revision} organization={organization} onCommand={setCommand} onMetadata={target=>{setNotice('');setMetadata(target);}}/>:<Alert>请选择已读取的组织；未加载组织数量、成员总数或完整树。</Alert>}{command&&<OrganizationCommandDialog command={command} onClose={()=>{setCommand(undefined);state.reload();setRevision(value=>value+1);}} onSaved={row=>{setCommand(undefined);setNotice('服务端已确认 '+row.name+' · '+row.id+' · '+adminDisplay(row.status)+' · 更新 '+date(row.updated_at));state.reload();setRevision(value=>value+1);}}/>}{metadata&&<RealOrganizationMetadataEditor key={metadata.kind+':'+metadata.id} target={metadata} onClose={()=>{setMetadata(undefined);state.reload();setRevision(value=>value+1);}} onSaved={row=>{setMetadata(undefined);setNotice('资料保存已确认：'+row.name+' · '+row.id+' · 版本 '+row.revision+' · 编码 '+row.code+('sort_order' in row?' · 排序 '+row.sort_order:'')+' · 更新 '+date(row.updated_at));state.reload();setRevision(value=>value+1);}}/>}</>;
}
