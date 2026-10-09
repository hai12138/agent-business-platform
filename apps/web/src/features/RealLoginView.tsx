import { useEffect,useRef,useState } from 'react';
import { beginLoginRedirect,completeLoginRedirect,oidcLogin } from '../data/oidc';
import { Alert,Button,Card } from '../ui/components';
import { navigate } from '../ui/router';

/** Preserve the formal login composition; only the identity provider collects credentials. */
export function RealLoginView(){
  const [callback]=useState(()=>new URLSearchParams(window.location.search).has('code')||new URLSearchParams(window.location.search).has('error'));
  const [error,setError]=useState(()=>new URLSearchParams(window.location.search).get('reason')==='session'?'请重新登录以验证平台会话。':'');
  const [phase,setPhase]=useState<'ready'|'redirecting'|'verifying'>(callback?'verifying':'ready');
  const entered=useRef(callback);
  useEffect(()=>{if(!callback)return;let active=true;void completeLoginRedirect().then(result=>{if(active)navigate(result.returnTo,true);}).catch(()=>{if(active){setError('企业认证校验失败，请重新登录或联系管理员。');setPhase('ready');entered.current=false;}});return()=>{active=false;};},[callback]);
  async function enter(){
    if(entered.current)return;
    if(!oidcLogin){setError('企业登录尚未配置，请联系部署管理员。');return;}
    entered.current=true;setPhase('redirecting');setError('');
    try{window.location.assign(await beginLoginRedirect(new URLSearchParams(window.location.search).get('returnTo')??'/dashboard'));}
    catch{setError('无法开始企业认证，请联系管理员。');setPhase('ready');entered.current=false;}
  }
  return <main className="auth-layout f9-login"><section className="auth-brand"><div className="brand"><img src="/assets/logo.png" alt=""/>Agent业务产出平台</div><h2>从企业资源出发，<br/>让业务可靠运行。</h2><p className="muted">统一企业资源与 Business，<br/>将 Published Business Capability 装配为可治理的 Agent 服务。</p><p className="auth-points">企业登录 · 资源授权 · 版本可追溯</p></section><section className="auth-form"><Card><h1>欢迎登录</h1><p className="muted">企业统一身份认证 · Agent业务产出平台</p><form className="form-layout" onSubmit={event=>{event.preventDefault();void enter();}}><p>点击下方按钮前往企业认证页，在那里输入账号和密码。认证成功并验证平台身份后，将返回工作台。</p><small className="muted">平台不收集密码。已有企业登录状态时，可能直接返回平台；可访问的资源由当前平台权限决定。</small>{error&&<Alert tone="red">{error}</Alert>}<Button type="submit" busy={phase!=='ready'}>{phase==='verifying'?'正在验证登录…':phase==='redirecting'?'正在前往登录…':'前往登录'}</Button><small className="muted">账号异常或无访问权限，请联系企业管理员。<br/>退出平台会话不会退出企业统一登录。</small></form></Card></section></main>;
}
