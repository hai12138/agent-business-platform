import { useEffect, useState } from 'react';
import { useRecords } from '../data/hooks';
import { previewSession } from '../data/session';
import { Alert,Button,Card,Field,Input,Modal } from '../ui/components';
import { navigate } from '../ui/router';
import { isProductRoute } from '../ui/product-routes';
import './user-session.css';
import { realAccessEnabled } from '../data/oidc';
import { RealLoginView } from './RealLoginView';
const failure='账号或会话校验失败，请重新输入或联系管理员。';
function loginReturnPath(value:string|null){
  if(!value?.startsWith('/')||value.startsWith('//'))return '/dashboard';
  try{const target=new URL(value,window.location.origin);return target.origin===window.location.origin&&target.pathname!=='/login'&&isProductRoute(target.pathname)?target.pathname+target.search:'/dashboard';}catch{return '/dashboard';}
}
export function LoginView(){return realAccessEnabled?<RealLoginView/>:<PreviewLoginView/>;}
function PreviewLoginView(){
  const users=useRecords('users');const providers=useRecords('providers');const state=new URLSearchParams(window.location.search).get('state');
  const [account,setAccount]=useState('');const [error,setError]=useState(state==='failed'?failure:'');const [expired,setExpired]=useState(state==='expired');const [sso,setSso]=useState(false);const [busy,setBusy]=useState(false);
  useEffect(()=>{if(expired)previewSession.signOut();},[expired]);
  const provider=providers.rows.find(row=>row.status==='enabled');const returnPath=loginReturnPath(new URLSearchParams(window.location.search).get('returnTo'));
  async function enter(){setBusy(true);setError('');try{await previewSession.signIn(account);navigate(returnPath);}catch(reason){setError(reason instanceof Error?reason.message:failure);}finally{setBusy(false);}}
  return <main className="auth-layout f9-login"><section className="auth-brand"><div className="brand"><img src="/assets/logo.png" alt=""/>Agent业务产出平台</div><h2>从企业资源出发，<br/>让业务可靠运行。</h2><p className="muted">统一企业资源与 Business，<br/>将 Published Business Capability 装配为可治理的 Agent 服务。</p><p className="auth-points">企业登录 · 资源授权 · 版本可追溯</p></section><section className="auth-form"><Card><h1>欢迎登录</h1><p className="muted">{error?'登录失败 · 请核对凭据后重试':'示例企业 · 管理平台'}</p><form className="form-layout" onSubmit={e=>{e.preventDefault();void enter();}}><Field label="账号" required><Input autoComplete="off" required value={account} placeholder="请输入预览账号" onChange={e=>setAccount(e.target.value)} /></Field><Field label="密码" error={error||undefined}><Input type="password" readOnly value="" placeholder="请输入内容" aria-describedby="preview-credentials"/></Field><small id="preview-credentials" className="muted">仅预览，不收集真实密码。演示账号：{users.rows.filter(row=>row.status==='enabled').map(row=>String(row.fields.username??'')).filter(Boolean).join(' / ')}</small>{users.error&&<Alert tone="red">{users.error}</Alert>}{error?<Button key="return-login" onClick={event=>{event.preventDefault();setError('');}}>返回重新登录</Button>:<Button key="submit-login" type="submit" busy={busy} disabled={!account.trim()}>登录并进入工作台</Button>}<Button variant="secondary" onClick={()=>setSso(true)}>使用企业单点登录</Button><Button variant="secondary" onClick={()=>error?setExpired(true):setError(failure)}>查看登录失败示例</Button><small className="muted">账号异常或无访问权限，请联系企业管理员。<br/>继续使用代表遵守企业的数据访问与安全要求。</small></form></Card></section>
  <Modal width={680} dismissible={false} open={expired} title="登录已过期" onClose={()=>setExpired(false)}><div className="session-expired"><Alert tone="amber" title="会话已过期，需要重新认证">当前身份已失效，已暂停受保护操作。未保存内容不得假定已经持久化；已保存草稿与业务事实保持不变。</Alert><p>原操作：{returnPath==='/dashboard'?'未提供返回上下文':returnPath}</p><p>重新认证后重新计算 Platform User、Effective Permission、Task State 与资源版本</p><small className="muted">合成预览 · 不操作真实账户或生产资源。</small><div className="actions"><Button onClick={()=>{previewSession.signOut();setExpired(false);}}>重新登录</Button><Button variant="secondary" onClick={()=>{previewSession.signOut();setExpired(false);}}>退出当前会话</Button></div></div></Modal>
  <Modal width={680} dismissible={false} open={sso} title="企业单点登录" onClose={()=>setSso(false)}><div className="session-sso"><Alert title="使用已配置的企业身份提供方">{provider?provider.name+' · OIDC · 已配置。':'身份提供方信息尚未取得。'}此处演示身份回调成功与失败，不向真实身份系统发送账号信息。</Alert><p>真实认证需匹配 issuer、audience、state 与回调来源；本地预览不构造真实 OIDC 回调。</p><p>SSO 只完成身份认证；进入平台后仍按 Control Plane Permission / Business Permission 实时授权</p><small className="muted">合成预览 · 不采集密码、refresh token 或真实凭据。</small><div className="actions"><Button busy={busy} disabled={!account.trim()||!provider} onClick={()=>void enter()}>演示认证成功</Button><Button variant="secondary" onClick={()=>{setSso(false);setError(failure);}}>查看认证失败</Button></div></div></Modal></main>;
}
