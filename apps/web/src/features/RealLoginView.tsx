import { useEffect,useState } from 'react';
import { completeLoginRedirect,oidcLogin } from '../data/oidc';
import { Alert,Button,Card,Field,Input } from '../ui/components';
import { navigate } from '../ui/router';

/** Same formal login composition; credentials are entered only at the trusted provider. */
export function RealLoginView(){
  const [callback]=useState(()=>new URLSearchParams(window.location.search).has('code')||new URLSearchParams(window.location.search).has('error'));
  const [error,setError]=useState('');const [busy,setBusy]=useState(callback);
  useEffect(()=>{if(!callback)return;let active=true;void completeLoginRedirect().then(result=>{if(active)navigate(result.returnTo);}).catch(()=>{if(active){setError('企业认证校验失败，请重新登录或联系管理员。');setBusy(false);}});return()=>{active=false;};},[callback]);
  async function enter(){if(!oidcLogin){setError('企业登录尚未配置，请联系部署管理员。');return;}setBusy(true);setError('');try{window.location.assign(await oidcLogin.begin(new URLSearchParams(window.location.search).get('returnTo')??'/dashboard'));}catch{setError('无法开始企业认证，请联系管理员。');setBusy(false);}}
  return <main className="auth-layout f9-login"><section className="auth-brand"><div className="brand"><img src="/assets/logo.png" alt=""/>Agent业务产出平台</div><h2>从企业资源出发，<br/>让业务可靠运行。</h2><p className="muted">统一企业资源与 Business，<br/>将 Published Business Capability 装配为可治理的 Agent 服务。</p><p className="auth-points">企业登录 · 资源授权 · 版本可追溯</p></section><section className="auth-form"><Card><h1>欢迎登录</h1><p className="muted">企业身份认证 · 管理平台</p><form className="form-layout" onSubmit={event=>{event.preventDefault();void enter();}}><Field label="账号"><Input readOnly autoComplete="off" value="" placeholder="在企业登录页输入账号"/></Field><Field label="密码"><Input type="password" readOnly value="" placeholder="由企业身份提供方安全验证"/></Field><small className="muted">平台不收集密码。身份认证成功后，根据当前平台权限访问资源。</small>{error&&<Alert tone="red">{error}</Alert>}<Button type="submit" busy={busy}>登录并进入工作台</Button><Button variant="secondary" disabled={busy} onClick={()=>void enter()}>使用企业单点登录</Button><small className="muted">账号异常或无访问权限，请联系企业管理员。<br/>继续使用代表遵守企业的数据访问与安全要求。</small></form></Card></section></main>;
}
