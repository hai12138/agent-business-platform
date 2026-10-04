/** Test-only external IdP credential. HTTP/authorization/content/PG remain real. */
import {createRoot} from 'react-dom/client';
import {App} from '../src/App';
import {accessToken} from '../src/data/access';
import '../src/styles.css';
import '../src/ui/foundation.css';
import '../src/ui/motion.css';
import '../src/ui/workspaces.css';
import '../src/ui/responsive.css';
accessToken.accept('reader-token',3600);
createRoot(document.getElementById('root')!).render(<App/>);
