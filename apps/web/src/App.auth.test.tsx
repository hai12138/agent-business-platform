import { beforeEach,expect,it,vi } from 'vitest';
import { App } from './App';
import { VerifiedIdentityGate } from './ui/VerifiedIdentityGate';
const h=vi.hoisted(()=>({real:true,location:'/dashboard'}));
vi.mock('./data/oidc',async original=>({...await original<typeof import('./data/oidc')>(),get realAccessEnabled(){return h.real;}}));
vi.mock('./ui/router',async original=>({...await original<typeof import('./ui/router')>(),useLocation:()=>h.location}));
beforeEach(()=>{h.real=true;h.location='/dashboard';});
it.each(['/','/dashboard','/portal','/h5','/my-work','/settings/models','/settings/integration-identities','/security/platform-roles','/not-a-product-page'])('puts real route %s behind Human verification before route dispatch',path=>{
  h.location=path;expect(App().type).toBe(VerifiedIdentityGate);
});
it.each(['/login','/login?code=synthetic&state=synthetic','/login?error=access_denied','/design-system'])('allows login and the existing DEV design sandbox %s without a redirect loop',path=>{
  h.location=path;expect(App().type).not.toBe(VerifiedIdentityGate);
});
it('preserves preview route dispatch without requiring real identity',()=>{
  h.real=false;expect(App().type).not.toBe(VerifiedIdentityGate);
});
