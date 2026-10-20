import { useEffect,useLayoutEffect,useRef,useState,useSyncExternalStore,type ReactNode } from 'react';
import { access,accessToken } from '../data/access';
import { beginLogoutRedirect,endPlatformSession } from '../data/oidc';
import { navigate,useLocation } from './router';
import { Alert,Button } from './components';
import { SessionRecoveryContext } from './session-recovery-context';
import { installSessionInteractionGuard } from './session-interaction';

/** Login UX only. Every resource/action still requires its server-side permission checks. */
export function VerifiedIdentityGate({children}:{children:ReactNode}){
  const location=useLocation();
  const generation=useSyncExternalStore(accessToken.subscribe,accessToken.sessionSnapshot,accessToken.sessionSnapshot);
  const availability=useSyncExternalStore(accessToken.subscribe,accessToken.availabilitySnapshot,accessToken.availabilitySnapshot);
  const [verified,setVerified]=useState<number>();
  const known=useRef<{generation:number;subject:string}|undefined>(undefined);
  const paused=()=>generation===accessToken.sessionSnapshot()&&(!accessToken.isAvailable()||!accessToken.read());
  useLayoutEffect(()=>{
    if(verified===generation)return installSessionInteractionGuard(paused);
  },[generation,verified]);
  useEffect(()=>{
    let active=true;
    const current=()=>active&&generation===accessToken.sessionSnapshot();
    const retained=()=>known.current?.generation===generation;
    const available=(credential=accessToken.credentialSnapshot())=>{
      if(!current()||credential!==accessToken.credentialSnapshot())return;
      const epoch=accessToken.availabilitySnapshot(),ready=accessToken.checkAvailability()&&!!accessToken.read();
      // Expiry notifications can synchronously replace the credential or identity.
      if(current()&&credential===accessToken.credentialSnapshot()&&epoch===accessToken.availabilitySnapshot())return ready;
    };
    const deny=()=>{if(current()){endPlatformSession();if(accessToken.sessionSnapshot()===generation+1&&!accessToken.read())navigate('/login?reason=session&returnTo='+encodeURIComponent(location),true);}};
    const unavailable=(credential:number)=>{
      const ready=available(credential);if(ready===undefined)return;
      if(!retained())deny();
      else if(ready)accessToken.invalidate();
      // Natural expiry may still have a bounded same-Human candidate in flight.
    };
    const verify=(retry=true)=>{
      const credential=accessToken.credentialSnapshot();
      const stale=()=>{
        if(credential===accessToken.credentialSnapshot())return false;
        if(!retained()){
          const ready=available();if(ready===undefined)return true;
          if(!ready)deny();
          else if(retry)verify(false);
        }
        return true;
      };
      void access.session().then(session=>{
        if(!current()||stale())return;
        if(session.subject_type!=='human'||retained()&&session.subject_id!==known.current?.subject){deny();return;}
        const ready=available(credential);if(ready===undefined)return;
        if(!ready){unavailable(credential);return;}
        known.current={generation,subject:session.subject_id};setVerified(generation);
      }).catch(()=>{if(current()&&!stale())unavailable(credential);});
    };
    const ready=available();
    if(ready===false){if(!retained())deny();}
    else if(ready)verify();
    return()=>{active=false;};
  },[generation,location,availability]);
  if(verified!==generation)return <main role="status" aria-live="polite">正在验证企业登录…</main>;
  const relogin=()=>{
    if(availability!==accessToken.availabilitySnapshot()||!paused())return;endPlatformSession();
    if(accessToken.sessionSnapshot()===generation+1&&!accessToken.read())navigate('/login?reason=session&returnTo='+encodeURIComponent(location),true);
  };
  const logout=()=>{
    if(availability!==accessToken.availabilitySnapshot()||!paused())return;
    try{beginLogoutRedirect();}catch{if(accessToken.sessionSnapshot()===generation+1&&!accessToken.read())navigate('/login?reason=logout',true);}
  };
  const notice=paused()?<div data-session-recovery><Alert tone="amber" title="登录状态已失效">
    <p>请先复制未保存的内容。重新登录或退出会离开当前页，未保存内容会丢失。</p>
    <div className="actions"><Button onClick={relogin}>已处理输入，重新登录</Button><Button variant="secondary" onClick={logout}>退出平台会话</Button></div>
  </Alert></div>:null;
  return <SessionRecoveryContext.Provider key={generation} value={{notice,blocked:paused}}>{notice}{children}</SessionRecoveryContext.Provider>;
}
