import {useCallback,useEffect,useState,useSyncExternalStore} from 'react';
import {accessToken} from '../data/access';
import {directoryCanContinue,securityDirectory,type HumanUser} from '../data/security-directory';
import {Alert,Button,Checkbox,ErrorState,Field,Input,Modal,Select,Skeleton} from '../ui/components';
import {useAccessGrant} from '../ui/access';
import {useRuntimeRead} from './RuntimeInteraction';
import {manualIdentityBinding,type ManualIdentityBindingController} from './manual-identity-binding';

export function ManualIdentityBinding({user}:{user:HumanUser}){
 const generation=useSyncExternalStore(accessToken.subscribe,accessToken.sessionSnapshot,accessToken.sessionSnapshot);
 const [open,setOpen]=useState(false),controller=manualIdentityBinding(user);
 const state=useSyncExternalStore(controller.subscribe,controller.snapshot,controller.snapshot);
 const canCreate=useAccessGrant({action:'create',resource_type:'identity_binding'});
 useEffect(()=>{void controller.load();},[controller]);
 const recovery=['unknown','verifying','succeeded','verified'].includes(state.phase);
 return <><Button variant="secondary" disabled={!recovery&&(!canCreate||user.status!=='enabled')} onClick={()=>setOpen(true)}>{recovery?'查看绑定核实状态':'人工核对后绑定'}</Button>{open&&<ManualIdentityBindingDialog key={generation+':'+user.id} controller={controller} canCreate={canCreate} onClose={()=>setOpen(false)}/>}</>;
}
export function ManualIdentityBindingDialog({controller,canCreate,onClose}:{controller:ManualIdentityBindingController;canCreate:boolean;onClose:()=>void}){
 const state=useSyncExternalStore(controller.subscribe,controller.snapshot,controller.snapshot);
 const [offsets,setOffsets]=useState([0]),offset=offsets[offsets.length-1];
 const read=useCallback(()=>securityDirectory.providers({limit:50,offset}),[offset]),providers=useRuntimeRead(read);
 useEffect(()=>{void controller.load();},[controller]);
 const busy=state.phase==='sending'||state.phase==='verifying',editable=state.phase==='editing';
 const source=state.provider,ready=!providers.loading&&!providers.error&&providers.data!==undefined;
 return <Modal open title="人工核对外部账号后绑定" dismissible={!busy} onClose={onClose}><div className="stack">
  <Alert tone="amber">由操作者核对外部账号。请在正常身份管理页面核实精确 subject；此页面不提供机器身份核验，不从姓名、手机号或账号标签推导身份。</Alert>
  <Field label="目标平台用户（Human）"><code className="security-stable-id">{controller.user.id}</code></Field>
  {editable?<>{providers.loading&&<Skeleton rows={1}/>} {providers.error&&<ErrorState message={providers.error} onRetry={providers.reload}/>}<Field label="已注册身份源" required><Select aria-label="已注册身份源" disabled={!ready} value={source?.id??''} onChange={event=>controller.select(providers.data?.items.find(row=>row.id===event.target.value&&row.status==='enabled'))}><option value="">请选择已读取且启用的身份源</option>{providers.data?.items.filter(row=>row.status==='enabled').map(row=><option key={row.id} value={row.id}>{row.name} · {row.id}</option>)}</Select></Field><div className="pagination"><Button variant="secondary" disabled={offsets.length===1||!ready} onClick={()=>{controller.select(undefined);setOffsets(values=>values.slice(0,-1));}}>上一窗口</Button><Button variant="secondary" disabled={!ready||!providers.data||!directoryCanContinue(providers.data)} onClick={()=>{controller.select(undefined);setOffsets(values=>[...values,providers.data!.next_offset!]);}}>下一窗口</Button></div><p className="muted">仅列出当前可读的启用身份源，不代表源全量记录。</p></>:null}
  {source&&<dl className="security-directory-facts"><dt>身份源平台 ID</dt><dd><code className="security-stable-id">{source.id}</code></dd><dt>签发方 issuer（只读）</dt><dd className="security-metadata-text">{source.issuer}</dd></dl>}
  <Field label="来源内主体标识 subject" required hint="逐字核对，不输入密码、验证码或访问令牌。"><Input aria-label="来源内主体标识 subject" autoComplete="off" disabled={!editable} value={state.subject} onChange={event=>controller.subject(event.target.value)}/></Field>
  {editable&&<Checkbox label="我已在身份管理页面人工核对以上平台用户、身份源和精确 subject，确认绑定" checked={state.confirmed} disabled={!source||!state.subject.trim()||!canCreate||!ready} onChange={event=>controller.confirm(event.target.checked)}/>}
  {state.phase==='loading'&&<Skeleton rows={1}/>} {state.phase==='unavailable'&&<Button variant="secondary" onClick={()=>void controller.load()}>重新核实当前操作者</Button>} {state.message&&<Alert tone={state.phase==='succeeded'||state.phase==='verified'?'green':'amber'}>{state.message}</Alert>}
  {state.binding&&<p>当前匹配绑定 ID：<code className="security-stable-id">{state.binding.id}</code></p>}
  <footer className="modal-footer"><Button variant="secondary" disabled={busy} onClick={onClose}>关闭</Button>{state.phase==='unknown'||state.phase==='verifying'?<Button busy={state.phase==='verifying'} onClick={()=>void controller.verify()}>仅读取核实绑定</Button>:editable||state.phase==='sending'?<Button busy={state.phase==='sending'} disabled={!state.confirmed||!canCreate||!ready||!source||!state.subject.trim()} onClick={()=>void controller.submit()}>确认绑定到平台用户</Button>:null}</footer>
 </div></Modal>;
}
