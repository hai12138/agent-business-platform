import { useEffect,useState,useSyncExternalStore,type ReactNode } from 'react';
import { access,accessToken } from '../data/access';
import { endPlatformSession } from '../data/oidc';
import { navigate,useLocation } from './router';

/** Login UX only. Every resource/action still requires its server-side permission checks. */
export function VerifiedIdentityGate({children}:{children:ReactNode}){
  const location=useLocation();
  const generation=useSyncExternalStore(accessToken.subscribe,accessToken.sessionSnapshot,accessToken.sessionSnapshot);
  const [verified,setVerified]=useState<number>();
  useEffect(()=>{
    let active=true;
    const current=()=>active&&generation===accessToken.sessionSnapshot();
    const deny=()=>{if(current()){endPlatformSession();navigate('/login?reason=session&returnTo='+encodeURIComponent(location),true);}};
    if(!accessToken.read())deny();
    else void access.session().then(session=>{
      if(!current())return;
      if(session.subject_type!=='human'||!accessToken.read()){deny();return;}
      setVerified(generation);
    }).catch(deny);
    const expiry=setInterval(()=>{if(current()&&!accessToken.read())deny();},1000);
    return()=>{active=false;clearInterval(expiry);};
  },[generation,location]);
  if(!accessToken.read()||verified!==generation)return <main role="status" aria-live="polite">正在验证企业登录…</main>;
  return children;
}
