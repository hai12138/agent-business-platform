/** Production components with synthetic loopback HTTP and a new browser profile only. */
import {createRoot} from 'react-dom/client';
import {accessToken} from '../src/data/access';
import {useLocation} from '../src/ui/router';
import {DirectoryPaging,RealSecurityDirectories,type SecurityDirectoryView} from '../src/features/RealSecurityDirectories';
import '../src/styles.css';
import '../src/ui/foundation.css';
import '../src/ui/motion.css';
import '../src/ui/workspaces.css';
import '../src/ui/responsive.css';
accessToken.accept('synthetic-security-directory',3600);
Object.assign(window,{securityDirectoryFixture:{replaceSession:()=>accessToken.accept('synthetic-replacement',3600),shortSession:()=>accessToken.accept('synthetic-short',2),expired:()=>!accessToken.read()}});
function Fixture(){
 const location=useLocation(),path=location.split('?')[0],id=path.startsWith('/security/users/')?path.split('/').at(-1):undefined;
 const view:SecurityDirectoryView=id?'user':path==='/security/organizations'?'organizations':path==='/security/identity-providers'?'providers':path==='/security/identity-bindings'?'bindings':'users';
 return <main style={{padding:20}}>{location.includes('horizon')?<DirectoryPaging page={{items:Array.from({length:50},(_,index)=>index),next_offset:10050}} offset={10000} onPrevious={()=>undefined} onNext={()=>{throw new Error('A horizon must never be requested');}}/>:<RealSecurityDirectories view={view} id={id}/>}</main>;
}
createRoot(document.getElementById('root')!).render(<Fixture/>);
