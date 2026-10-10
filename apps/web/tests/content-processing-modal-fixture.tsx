/** Actual processing component/client/Modal; browser harness supplies synthetic HTTP only. */
import {createRoot} from 'react-dom/client';
import {accessToken} from '../src/data/access';
import type {ContentIntent} from '../src/data/content';
import {ContentProcessingStatus} from '../src/features/ContentProcessingStatus';
import '../src/styles.css';
import '../src/ui/foundation.css';
import '../src/ui/motion.css';
import '../src/ui/workspaces.css';
import '../src/ui/responsive.css';

accessToken.accept('synthetic-processing-modal',3600);
const intent={id:'22222222-2222-4222-8222-222222222222',current:true,generation:{
  asset_id:'11111111-1111-4111-8111-111111111111',id:'33333333-3333-4333-8333-333333333333',revision:1,
}} as ContentIntent;
createRoot(document.getElementById('root')!).render(<main style={{padding:16}}>
  <ContentProcessingStatus intent={intent} disabled={false} onDenied={()=>{throw new Error('Unexpected denial');}}/>
</main>);
