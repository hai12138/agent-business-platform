import { useCallback,useEffect,useRef,useState } from 'react';
import { beginLoginRedirect,beginLogoutRedirect,completeLoginRedirect,completeLogoutRedirect,loginPausedAfterLogout,LoginError,oidcLogin,onLoginRetry,type LoginFailureReason } from '../data/oidc';
import { Alert,Button,Card } from '../ui/components';
import { navigate } from '../ui/router';
import { access } from '../data/access';
import { NO_RETURN_TO,landingFor } from '../data/landing';

const RETRY_MESSAGE='平台正在启动或暂时不可用，正在重试…';
const LOGIN_FAILURE_MESSAGES:Record<LoginFailureReason,string>={
  callback_expired:'登录已超时，或在其他页面重新发起了登录/退出，请重新登录。',
  provider_rejected:'企业身份服务拒绝了本次登录（账号可能已被禁用），请重新登录或联系管理员。',
  provider_unreachable:'无法连接企业身份服务，请检查网络或联系管理员。',
  exchange_rejected:'登录凭证已失效，请重新登录。',
  identity_provider_unavailable:'平台暂时无法向企业身份服务核验登录（可能是证书或网络问题），请联系管理员。',
  account_not_provisioned:'该账号尚未在平台开通或已停用。请联系管理员开通，或切换其他账号登录。',
  not_human:'该账号不是人员账号，不能登录平台，请切换账号。',
  platform_unavailable:'平台服务暂时不可用，请稍后重试或联系管理员。',
  session_rejected:'企业认证校验失败，请重新登录或联系管理员。',
  unknown:'企业认证校验失败，请重新登录或联系管理员。',
};

/** Preserve the formal login composition; only the identity provider collects credentials. */
export function RealLoginView(){
  const [entry]=useState(()=>{const params=new URLSearchParams(window.location.search);const callback=params.has('code')||params.has('error');return {callback,logoutCallback:!callback&&params.has('state'),logout:params.get('reason')==='logout'||loginPausedAfterLogout()||!callback&&params.has('state'),returnTo:params.get('returnTo')??NO_RETURN_TO};});
  const {callback}=entry;
  const [logoutVerified,setLogoutVerified]=useState(false);
  const [error,setError]=useState('');
  const [loginReason,setLoginReason]=useState<LoginFailureReason>();
  const [phase,setPhase]=useState<'ready'|'redirecting'|'verifying'>(callback||entry.logoutCallback?'verifying':'ready');
  const entered=useRef(callback||entry.logoutCallback);
  const alive=useRef(true);
  const enter=useCallback(async()=>{
    if(entered.current)return;
    if(!oidcLogin){setError('企业登录尚未配置，请联系部署管理员。');return;}
    entered.current=true;setPhase('redirecting');setError('');
    try{const target=await beginLoginRedirect(entry.returnTo,entry.logout||loginReason!==undefined);if(alive.current)window.location.replace(target);}
    catch{if(alive.current){setError('无法开始企业认证，请联系管理员。');setPhase('ready');entered.current=false;}}
  },[entry.returnTo,entry.logout,loginReason]);
  const switchAccount=()=>{try{beginLogoutRedirect();}catch{setError('无法退出企业登录，请关闭浏览器后重试。');}};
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
        try{const result=await completeLoginRedirect();const target=await landingFor(result.returnTo,request=>access.decide(request));if(active)navigate(target,true);}
        catch(cause){if(active){setLoginReason(cause instanceof LoginError?cause.reason:'unknown');setError('');setPhase('ready');entered.current=false;}}
      })();
      return()=>{active=false;};
    }
    if(!entry.logout)void enter();
  },[callback,entry.logout,entry.logoutCallback,enter]);
  const [retrying,setRetrying]=useState(false);
  useEffect(()=>onLoginRetry(setRetrying),[]);
  const message=retrying?RETRY_MESSAGE:error||(loginReason?LOGIN_FAILURE_MESSAGES[loginReason]:'');
  return <main className="auth-layout f9-login"><section className="auth-brand"><div className="brand"><img src="/assets/logo.png" alt=""/>Agent业务产出平台</div><h2>从企业资源出发，<br/>让业务可靠运行。</h2><p className="muted">统一企业资源与业务，<br/>将已发布业务能力装配为可治理的智能体服务。</p><p className="auth-points">企业登录 · 资源授权 · 版本可追溯</p></section><section className="auth-form"><Card><h1>{entry.logout?(logoutVerified?'已退出登录':'平台会话已退出'):'欢迎登录'}</h1><p className="muted">企业统一身份认证 · Agent业务产出平台</p><form className="form-layout" onSubmit={event=>{event.preventDefault();void enter();}}><p>{entry.logout?(logoutVerified?'企业身份服务已完成本次注销。重新登录可输入其他账号。':'本地平台会话已清除；企业身份服务的注销尚未确认。重新登录时可输入其他账号。'):'正在恢复企业登录。已有有效登录时将自动返回；需要认证时会显示企业登录页。'}</p>{message&&<Alert tone="red">{message}</Alert>}<Button type="submit" busy={phase!=='ready'}>{phase==='verifying'?'正在验证登录…':phase==='redirecting'?'正在前往登录…':entry.logout||loginReason!==undefined?'重新登录':'重试登录'}</Button>{loginReason!==undefined&&<Button variant="secondary" onClick={switchAccount}>切换账号</Button>}{loginReason!==undefined&&<small className="muted">重新登录需要重新输入账号和密码，可以输入其他账号。</small>}<small className="muted">账号异常或无访问权限，请联系企业管理员。<br/>通常点击退出即可完成注销；页面刷新或登录状态变化后，企业身份服务可能要求再次确认。同一统一登录会话关联的应用可能同时退出。</small></form></Card></section></main>;
}
