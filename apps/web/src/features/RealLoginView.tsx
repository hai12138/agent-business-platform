import { useCallback,useEffect,useRef,useState } from 'react';
import { beginLoginRedirect,completeLoginRedirect,completeLogoutRedirect,loginPausedAfterLogout,oidcLogin } from '../data/oidc';
import { Alert,Button,Card } from '../ui/components';
import { navigate } from '../ui/router';

/** Preserve the formal login composition; only the identity provider collects credentials. */
export function RealLoginView(){
  const [entry]=useState(()=>{const params=new URLSearchParams(window.location.search);const callback=params.has('code')||params.has('error');return {callback,logoutCallback:!callback&&params.has('state'),logout:params.get('reason')==='logout'||loginPausedAfterLogout()||!callback&&params.has('state'),returnTo:params.get('returnTo')??'/dashboard'};});
  const {callback}=entry;
  const [logoutVerified,setLogoutVerified]=useState(false);
  const [error,setError]=useState(()=>new URLSearchParams(window.location.search).get('reason')==='session'?'请重新登录以验证平台会话。':'');
  const [phase,setPhase]=useState<'ready'|'redirecting'|'verifying'>(callback||entry.logoutCallback?'verifying':'ready');
  const entered=useRef(callback||entry.logoutCallback);
  const alive=useRef(true);
  const enter=useCallback(async()=>{
    if(entered.current)return;
    if(!oidcLogin){setError('企业登录尚未配置，请联系部署管理员。');return;}
    entered.current=true;setPhase('redirecting');setError('');
    try{const target=await beginLoginRedirect(entry.returnTo);if(alive.current)window.location.replace(target);}
    catch{if(alive.current){setError('无法开始企业认证，请联系管理员。');setPhase('ready');entered.current=false;}}
  },[entry.returnTo]);
  useEffect(()=>{alive.current=true;return()=>{alive.current=false;};},[]);
  useEffect(()=>{
    if(entry.logoutCallback){
      try{completeLogoutRedirect();setLogoutVerified(true);}
      catch{setError('无法确认企业登录状态已退出。重新登录会要求再次输入账号和密码。');}
      setPhase('ready');entered.current=false;return;
    }
    if(callback){
      let active=true;
      // Invoke immediately so callback URL scrubbing still precedes the first await.
      void (async()=>{
        try{const result=await completeLoginRedirect();if(active)navigate(result.returnTo,true);}
        catch{if(active){setError('企业认证校验失败，请重新登录或联系管理员。');setPhase('ready');entered.current=false;}}
      })();
      return()=>{active=false;};
    }
    if(!entry.logout)void enter();
  },[callback,entry.logout,entry.logoutCallback,enter]);
  return <main className="auth-layout f9-login"><section className="auth-brand"><div className="brand"><img src="/assets/logo.png" alt=""/>Agent业务产出平台</div><h2>从企业资源出发，<br/>让业务可靠运行。</h2><p className="muted">统一企业资源与 Business，<br/>将 Published Business Capability 装配为可治理的 Agent 服务。</p><p className="auth-points">企业登录 · 资源授权 · 版本可追溯</p></section><section className="auth-form"><Card><h1>{entry.logout?(logoutVerified?'已退出登录':'平台会话已退出'):'欢迎登录'}</h1><p className="muted">企业统一身份认证 · Agent业务产出平台</p><form className="form-layout" onSubmit={event=>{event.preventDefault();void enter();}}><p>{entry.logout?(logoutVerified?'企业身份服务已完成本次注销。重新登录可输入其他账号。':'本地平台会话已清除；企业身份服务的注销尚未确认。重新登录时可输入其他账号。'):'正在打开账号和密码登录页。认证成功并验证平台身份后，将返回工作台。'}</p><small className="muted">账号和密码由企业身份服务验证；可访问的资源由当前平台权限决定。</small>{error&&<Alert tone="red">{error}</Alert>}<Button type="submit" busy={phase!=='ready'}>{phase==='verifying'?'正在验证登录…':phase==='redirecting'?'正在前往登录…':entry.logout?'重新登录':'重试登录'}</Button><small className="muted">账号异常或无访问权限，请联系企业管理员。<br/>通常点击退出即可完成注销；页面刷新或登录状态变化后，企业身份服务可能要求再次确认。同一统一登录会话关联的应用可能同时退出。</small></form></Card></section></main>;
}
