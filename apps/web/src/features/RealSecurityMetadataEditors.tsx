import {useCallback,useEffect,useRef,useState,useSyncExternalStore,type ReactNode} from 'react';
import {accessToken} from '../data/access';
import {adminDisplay} from '../data/admin-display';
import {HttpResponseError} from '../data/contracts';
import {normalizeHumanProfile,normalizeOrganizationMetadata,normalizeUnitMetadata,securityMetadata,type HumanProfile,type HumanProfileSnapshot,type OrganizationMetadata,type OrganizationUnitMetadata} from '../data/security-metadata';
import {useAccessGrant} from '../ui/access';
import {Alert,Button,Card,Checkbox,Empty,ErrorState,Field,Input,Modal,Skeleton,Table} from '../ui/components';
import {useRuntimeRead} from './RuntimeInteraction';

type Revision={revision:number};
type Phase='ready'|'conflict'|'unknown';
export type OrganizationMetadataTarget={kind:'organization';id:string}|{kind:'unit';id:string;organizationId:string};
const emptyProfile:HumanProfile={name:'',username:'',phone:'',email:null};
function message(reason:unknown){return reason instanceof HttpResponseError?'服务请求失败（'+reason.status+'）':'未能读取有效资料，请重试或重新登录。';}
function maskPhone(value:string){return value.slice(0,3)+'••••'+value.slice(-2);}
function maskEmail(value:string|null){if(!value)return '未填写';const at=value.indexOf('@');return value.slice(0,1)+'•••'+value.slice(at);}
function stamp(value:string|null){return value===null?'未建立':new Date(value).toLocaleString('zh-CN',{hour12:false});}

/** Two governed editors share draft mechanics only; each supplies its own typed command. */
function useMetadataDraft<S extends Revision,D>({identity,load,draftOf,normalize,save,onSaved}:{identity:string;load:()=>Promise<S>;draftOf:(snapshot:S)=>D;normalize:(draft:D)=>D;save:(revision:number,draft:D)=>Promise<S>;onSaved:(snapshot:S)=>void}){
 const generation=useSyncExternalStore(accessToken.subscribe,accessToken.sessionSnapshot,accessToken.sessionSnapshot),initialGeneration=useRef(generation),live=useRef(true),lock=useRef(false),phaseRef=useRef<Phase>('ready'),sequence=useRef(0),errorFocus=useRef<HTMLDivElement>(null);
 const [base,setBase]=useState<S>(),[draft,setDraft]=useState<D>(),[latest,setLatest]=useState<S>(),[loading,setLoading]=useState(true),[busy,setBusy]=useState(false),[reading,setReading]=useState(false),[phase,setPhase]=useState<Phase>('ready'),[error,setError]=useState(''),[errorCount,setErrorCount]=useState(0),[confirmed,setConfirmed]=useState(false),[reviewed,setReviewed]=useState(false);
 const current=()=>live.current&&initialGeneration.current===accessToken.sessionSnapshot();
 const fail=(value:string)=>{setError(value);setErrorCount(count=>count+1);};
 useEffect(()=>{live.current=true;return()=>{live.current=false;};},[]);
 useEffect(()=>{errorFocus.current?.focus();errorFocus.current?.scrollIntoView({block:'nearest'});},[errorCount]);
 useEffect(()=>{
  let active=true;void load().then(value=>{if(active&&current()){setBase(value);setDraft(draftOf(value));setLoading(false);}},reason=>{if(active&&current()){fail(message(reason));setLoading(false);}});return()=>{active=false;};
  // A refresh of the same target must never replace a reviewed base or an unsaved draft.
 },[identity]);
 function change(patch:Partial<D>){if(lock.current||phaseRef.current==='unknown')return;setDraft(value=>value===undefined?value:{...value,...patch});setConfirmed(false);setReviewed(false);}
 async function submit(allowed:boolean){
  if(lock.current||phaseRef.current!=='ready'||!base||!draft||!confirmed||!allowed||!current())return;
  if(!accessToken.read()){fail('会话已过期；草稿未提交，请关闭后重新登录。');setConfirmed(false);return;}
  if(base.revision>=1_000_000_000){fail('当前资料版本已达到支持上限；草稿未提交，请联系平台维护人员。');setConfirmed(false);return;}
  let proposed:D;try{proposed=normalize(draft);}catch{fail('请检查必填字段、长度与格式；草稿已保留，尚未提交。');setConfirmed(false);return;}
  lock.current=true;setBusy(true);setError('');
  try{const result=await save(base.revision,proposed);if(current())onSaved(result);}
  catch(reason){
   if(!current())return;setConfirmed(false);
   if(reason instanceof HttpResponseError&&[400,401,403,404,409,422].includes(reason.status)){
    if(reason.status===409){phaseRef.current='conflict';setPhase('conflict');setLatest(undefined);setReviewed(false);fail('服务端拒绝保存（409）。请核对版本、当前状态或字段冲突；草稿已保留。读取最新版本后再明确决定如何处理。');}
    else fail('服务端拒绝保存（'+reason.status+'）；草稿已保留，请核对当前权限与输入。');
   }else{phaseRef.current='unknown';setPhase('unknown');fail('未取得可验证的保存回执，结果待核实。仅可重新读取当前事实，不会重复提交。');}
  }finally{lock.current=false;if(current())setBusy(false);}
 }
 async function readLatest(){
  if(lock.current||reading||!current())return;const request=++sequence.current;setReading(true);setError('');setReviewed(false);
  try{const value=await load();if(current()&&request===sequence.current)setLatest(value);}
  catch(reason){if(current()&&request===sequence.current){setLatest(undefined);fail(message(reason)+' 草稿与原版本仍保留。');}}
  finally{if(current()&&request===sequence.current)setReading(false);}
 }
 function rebase(){if(!reviewed||!latest||phaseRef.current!=='conflict'||lock.current)return;setBase(latest);setLatest(undefined);setConfirmed(false);setReviewed(false);phaseRef.current='ready';setPhase('ready');setError('');}
 return {base,draft,latest,loading,busy,reading,phase,error,errorFocus,confirmed,setConfirmed,reviewed,setReviewed,sessionCurrent:generation===initialGeneration.current,change,submit,readLatest,rebase};
}

function DraftFeedback({editor,comparison}:{editor:ReturnType<typeof useMetadataDraft<Revision,unknown>>;comparison?:ReactNode}){
 return <>{editor.error&&<div ref={editor.errorFocus} tabIndex={-1}><Alert tone="red">{editor.error}</Alert></div>}{!editor.sessionCurrent&&<Alert tone="amber">登录身份已变化，请关闭后重新读取；原草稿不会提交到新会话。</Alert>}{editor.phase!=='ready'&&<div className="stack"><Button variant="secondary" busy={editor.reading} disabled={!editor.sessionCurrent||editor.busy} onClick={()=>void editor.readLatest()}>{editor.phase==='unknown'?'读取当前事实核实':'读取最新版本'}</Button>{editor.latest&&<><Alert tone="amber">原版本 {editor.base?.revision} · 最新读取版本 {editor.latest.revision}。{editor.phase==='unknown'?'这是当前事实，不能据此确认刚才的请求已成功。':'读取不会替换草稿或自动重试。'}</Alert>{comparison}{editor.phase==='conflict'&&<><Checkbox label="我已核对草稿与最新版本，保留草稿开始新一轮审核" checked={editor.reviewed} onChange={event=>editor.setReviewed(event.target.checked)}/><Button variant="secondary" disabled={!editor.reviewed||editor.reading||!editor.sessionCurrent} onClick={editor.rebase}>使用最新版本作为基线，保留草稿</Button></>}</>}</div>}</>;
}
function Differences({rows}:{rows:{label:string;base:string;draft:string;latest:string}[]}){return <Table caption="原值、草稿与最新读取值" rows={rows} rowKey={row=>row.label} columns={[{key:'field',title:'字段',render:row=>row.label},{key:'base',title:'原值',render:row=>row.base},{key:'draft',title:'草稿',render:row=>row.draft},{key:'latest',title:'最新读取值',render:row=>row.latest}]}/>;}

export function RealHumanProfileEditor({userId,onClose,onSaved}:{userId:string;onClose:()=>void;onSaved:(snapshot:HumanProfileSnapshot)=>void}){
 const editor=useMetadataDraft({identity:userId,load:()=>securityMetadata.profile(userId),draftOf:(snapshot:HumanProfileSnapshot)=>({...snapshot.profile??emptyProfile}),normalize:normalizeHumanProfile,save:(revision,draft)=>securityMetadata.saveProfile(userId,revision,draft),onSaved});
 const allowed=useAccessGrant({resource_type:'platform_user_profile',action:'update',resource_id:userId});
 const labels:{key:keyof HumanProfile;label:string}[]=[{key:'name',label:'姓名'},{key:'username',label:'本地用户名'},{key:'phone',label:'手机号'},{key:'email',label:'邮箱'}];
 const comparison=editor.latest&&editor.draft?<Differences rows={labels.map(({key,label})=>({label,base:editor.base?.profile?.[key]??'未填写',draft:editor.draft![key]??'未填写',latest:editor.latest!.profile?.[key]??'未填写'}))}/>:undefined;
 return <Modal open title="编辑人员资料" width={760} dismissible={!editor.busy} onClose={onClose}><div className="stack"><p>平台用户 ID：<code className="security-stable-id">{userId}</code></p><Alert>姓名、用户名和联系方式是平台资料。用户名仅为本地别名；保存不更改登录身份、部门归属、账号状态、角色或绑定。</Alert>{editor.loading?<Skeleton/>:editor.draft?<><p>资料版本：{editor.base?.revision} · {editor.base?.profile?'已建立资料':'尚无资料，保存将建立独立资料'}</p><fieldset disabled={!allowed||editor.busy||editor.phase==='unknown'||!editor.sessionCurrent} className="form-layout"><div className="grid-2"><Field label="姓名" required><Input required value={editor.draft.name} onChange={event=>editor.change({name:event.target.value})}/></Field><Field label="本地用户名" required hint="大小写敏感，不作为登录或外部身份标识"><Input required value={editor.draft.username} onChange={event=>editor.change({username:event.target.value})}/></Field><Field label="手机号" required hint="可选 +，后接 7–15 位数字"><Input required type="tel" value={editor.draft.phone} onChange={event=>editor.change({phone:event.target.value})}/></Field><Field label="邮箱"><Input type="email" value={editor.draft.email??''} onChange={event=>editor.change({email:event.target.value||null})}/></Field></div></fieldset>{!allowed&&<Alert tone="amber">此资料需要独立的资料更新许可；基本用户权限不会自动授予资料权限。</Alert>}</>:null}<DraftFeedback editor={editor} comparison={comparison}/>{editor.draft&&<Checkbox label="我已核对资料与当前版本，确认保存" checked={editor.confirmed} disabled={!allowed||editor.busy||editor.phase!=='ready'||!editor.sessionCurrent} onChange={event=>editor.setConfirmed(event.target.checked)}/>}<footer className="modal-footer"><Button variant="secondary" disabled={editor.busy} onClick={onClose}>{editor.phase==='unknown'?'返回详情':'取消'}</Button><Button busy={editor.busy} disabled={!editor.confirmed||!allowed||editor.phase!=='ready'||!editor.sessionCurrent||!editor.draft} onClick={()=>void editor.submit(allowed)}>保存资料</Button></footer></div></Modal>;
}

export function HumanProfilePanel({userId,parentReadable,enabled}:{userId:string;parentReadable:boolean;enabled:boolean}){
 const canRead=useAccessGrant({resource_type:'platform_user_profile',action:'read',resource_id:userId}),canUpdate=useAccessGrant({resource_type:'platform_user_profile',action:'update',resource_id:userId});
 const read=useCallback(()=>canRead&&parentReadable?securityMetadata.profile(userId):Promise.resolve(null),[canRead,parentReadable,userId]),state=useRuntimeRead(read);
 const [editing,setEditing]=useState(false),[receipt,setReceipt]=useState<HumanProfileSnapshot>();
 return <><Card title="人员资料" actions={<Button variant="secondary" disabled={!canRead||!canUpdate||!parentReadable||!enabled||state.loading||!state.data} onClick={()=>{setReceipt(undefined);setEditing(true);}}>编辑资料</Button>}>{receipt&&<Alert tone="green">资料保存已确认：{receipt.platform_user_id} · 版本 {receipt.revision} · {stamp(receipt.updated_at)}；已应用姓名、本地用户名、手机号和邮箱。</Alert>}{!parentReadable?<Alert>读取所选人员的基本事实后显示资料。</Alert>:!canRead?<Alert tone="amber">资料需要独立读取许可；当前基本用户权限不包含个人资料。</Alert>:state.loading?<Skeleton/>:state.error?<ErrorState message={state.error} onRetry={state.reload}/>:state.data?.profile?<dl className="security-directory-facts"><dt>姓名</dt><dd>{state.data.profile.name}</dd><dt>本地用户名</dt><dd>{state.data.profile.username}</dd><dt>手机号</dt><dd>{maskPhone(state.data.profile.phone)}</dd><dt>邮箱</dt><dd>{maskEmail(state.data.profile.email)}</dd><dt>资料版本</dt><dd>{state.data.revision}</dd><dt>资料更新时间</dt><dd>{stamp(state.data.updated_at)}</dd></dl>:<Empty title="尚未建立资料" description="稳定人员身份仍有效；资料缺失不阻断既有访问。"/>}{parentReadable&&!enabled&&<Alert tone="amber">该人员已停用，可按权限查看资料；重新启用前不能保存资料。</Alert>}</Card>{editing&&<RealHumanProfileEditor key={userId} userId={userId} onClose={()=>{setEditing(false);state.reload();}} onSaved={row=>{setEditing(false);setReceipt(row);state.reload();}}/>}</>;
}

type MetadataDraft={name:string;code:string;sort_order:number};
export function RealOrganizationMetadataEditor({target,onClose,onSaved}:{target:OrganizationMetadataTarget;onClose:()=>void;onSaved:(snapshot:OrganizationMetadata|OrganizationUnitMetadata)=>void}){
 const editor=useMetadataDraft<OrganizationMetadata|OrganizationUnitMetadata,MetadataDraft>({identity:target.kind+':'+target.id,load:()=>target.kind==='organization'?securityMetadata.organization(target.id):securityMetadata.unit(target.id,target.organizationId),draftOf:snapshot=>({name:snapshot.name,code:snapshot.code,sort_order:'sort_order' in snapshot?snapshot.sort_order:0}),normalize:draft=>target.kind==='unit'?normalizeUnitMetadata(draft):{...normalizeOrganizationMetadata({name:draft.name,code:draft.code}),sort_order:0},save:(revision,draft)=>target.kind==='organization'?securityMetadata.saveOrganization(target.id,revision,{name:draft.name,code:draft.code}):securityMetadata.saveUnit(target.id,target.organizationId,revision,draft),onSaved});
 const allowed=useAccessGrant({resource_type:target.kind==='organization'?'organization':'organization_unit',action:'update',resource_id:target.id});
 const rows=editor.latest&&editor.draft?['name','code',...target.kind==='unit'?['sort_order']:[]].map(key=>{const field=key as keyof MetadataDraft;const value=(snapshot:OrganizationMetadata|OrganizationUnitMetadata|undefined)=>snapshot?(field==='sort_order'&&'sort_order' in snapshot?String(snapshot.sort_order):field==='sort_order'?'—':snapshot[field]):'—';return {label:field==='name'?'名称':field==='code'?'编码':'排序值',base:value(editor.base),draft:String(editor.draft![field]),latest:value(editor.latest)};}):[];
 return <Modal open title={target.kind==='organization'?'编辑组织资料':'编辑组织单元资料'} width={760} dismissible={!editor.busy} onClose={onClose}><div className="stack"><p>稳定平台 ID：<code className="security-stable-id">{target.id}</code></p><Alert>仅更新名称、编码{target.kind==='unit'?'和排序值':''}。生命周期、组织归属及上级移动使用各自的独立操作；外部来源导入仍需来源权属与差异审核。</Alert>{editor.loading?<Skeleton/>:editor.draft?<><p>读取版本：{editor.base?.revision} · 当前状态：{adminDisplay(editor.base?.status)}</p><fieldset disabled={!allowed||editor.busy||editor.phase==='unknown'||!editor.sessionCurrent} className="form-layout"><div className="grid-2"><Field label="名称" required><Input required value={editor.draft.name} onChange={event=>editor.change({name:event.target.value})}/></Field><Field label="编码" required><Input required value={editor.draft.code} onChange={event=>editor.change({code:event.target.value})}/></Field>{target.kind==='unit'&&<Field label="排序值" required><Input type="number" min={-2147483648} max={2147483647} step={1} value={Number.isFinite(editor.draft.sort_order)?editor.draft.sort_order:''} onChange={event=>editor.change({sort_order:event.target.value===''?NaN:Number(event.target.value)})}/></Field>}</div></fieldset>{!allowed&&<Alert tone="amber">当前未取得此组织资源的更新许可。</Alert>}</>:null}<DraftFeedback editor={editor} comparison={rows.length?<Differences rows={rows}/>:undefined}/>{editor.draft&&<Checkbox label="我已核对组织资料与当前版本，确认保存" checked={editor.confirmed} disabled={!allowed||editor.busy||editor.phase!=='ready'||!editor.sessionCurrent} onChange={event=>editor.setConfirmed(event.target.checked)}/>}<footer className="modal-footer"><Button variant="secondary" disabled={editor.busy} onClick={onClose}>{editor.phase==='unknown'?'返回详情':'取消'}</Button><Button busy={editor.busy} disabled={!editor.confirmed||!allowed||editor.phase!=='ready'||!editor.sessionCurrent||!editor.draft} onClick={()=>void editor.submit(allowed)}>保存组织资料</Button></footer></div></Modal>;
}
