/** Synthetic HTTP browser fixture; production role UI and services, no real authentication. */
import {createRoot} from 'react-dom/client';
import {useEffect,useState} from 'react';
import {accessToken} from '../src/data/access';
import type {RecordModel} from '../src/data/contracts';
import {platform} from '../src/data/service';
import {RealRoles} from '../src/features/RealRoleViews';
import {GranularRolePolicyEditor} from '../src/features/GranularRolePolicyEditor';
import '../src/styles.css';
import '../src/ui/foundation.css';
import '../src/ui/motion.css';
import '../src/ui/workspaces.css';
import '../src/ui/responsive.css';

accessToken.accept('synthetic-granular-browser-session',3600);
const fixture={
  replaceSession:()=>accessToken.accept('synthetic-granular-replacement-session',3600),
  refreshRole:async()=>{},
};
Object.assign(window,{securityGranularFixture:fixture});
/** A new directory response yields a new object with the same stable role ID. */
function SameRoleRefresh(){
  const [role,setRole]=useState<RecordModel|null>(null);
  useEffect(()=>{
    let active=true;
    fixture.refreshRole=async()=>{const rows=await platform.list('platform-roles');if(active)setRole(rows[0]??null);};
    void fixture.refreshRole();
    return()=>{active=false;};
  },[]);
  return role?<GranularRolePolicyEditor role={role} onClose={()=>setRole(null)} onSaved={()=>{throw new Error('Same-ID refresh conflict must never save');}}/>:null;
}
createRoot(document.getElementById('root')!).render(<main style={{padding:16}}>{new URLSearchParams(location.search).get('fixture')==='same-role-refresh'?<SameRoleRefresh/>:<RealRoles business={false}/>}</main>);
