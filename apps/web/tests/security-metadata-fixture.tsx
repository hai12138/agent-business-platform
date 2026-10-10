/** Production pages and clients; exclusively synthetic loopback data in a fresh browser context. */
import {createRoot} from 'react-dom/client';
import {accessToken} from '../src/data/access';
import {useLocation} from '../src/ui/router';
import {RealSecurityDirectories} from '../src/features/RealSecurityDirectories';
import '../src/styles.css';
import '../src/ui/foundation.css';
import '../src/ui/motion.css';
import '../src/ui/workspaces.css';
import '../src/ui/responsive.css';
accessToken.accept('synthetic-security-metadata',3600);
Object.assign(window,{securityMetadataFixture:{replaceSession:()=>accessToken.accept('synthetic-replacement',3600),shortSession:()=>accessToken.accept('synthetic-short',1),expired:()=>!accessToken.read()}});
function Fixture(){
 const path=useLocation().split('?')[0],id=path.startsWith('/security/users/')?path.split('/').at(-1):undefined;
 return <main style={{padding:20}}><RealSecurityDirectories view={id?'user':path==='/security/organizations'?'organizations':'users'} id={id}/></main>;
}
createRoot(document.getElementById('root')!).render(<Fixture/>);
