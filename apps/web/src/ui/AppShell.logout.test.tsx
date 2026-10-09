import { Children,isValidElement,type ReactElement,type ReactNode } from 'react';
import { beforeEach,expect,it,vi } from 'vitest';
import { AppShell } from './AppShell';
import { Dropdown } from './components';
const h=vi.hoisted(()=>({real:true,begin:vi.fn(),preview:vi.fn(),navigate:vi.fn()}));
vi.mock('react',async original=>({...await original<typeof import('react')>(),useState:(value:unknown)=>[value,vi.fn()],useEffect:vi.fn(),useSyncExternalStore:(_subscribe:unknown,snapshot:()=>unknown)=>snapshot()}));
vi.mock('../data/oidc',()=>({get realAccessEnabled(){return h.real;},beginLogoutRedirect:h.begin}));
vi.mock('../data/session',()=>({previewSession:{signOut:h.preview}}));
vi.mock('./session',()=>({usePreviewActorId:()=>''}));
vi.mock('./router',async original=>({...await original<typeof import('./router')>(),useLocation:()=>'/dashboard',navigate:h.navigate}));
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[]{return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...elements(child.props.children as ReactNode)]:[]);}
function exit(){const dropdown=elements(AppShell({children:'content'})).find(node=>node.type===Dropdown)!;(dropdown.props.items as {action:()=>void}[]).at(-1)!.action();}
beforeEach(()=>{h.real=true;vi.clearAllMocks();vi.stubGlobal('window',{location:{replace:vi.fn()}});});
it('exits through native logout without depending on preview storage',()=>{
  h.preview.mockImplementation(()=>{throw Error('preview storage unavailable');});h.begin.mockReturnValue('https://identity.example/logout');
  exit();expect(h.preview).not.toHaveBeenCalled();expect(h.begin).toHaveBeenCalledOnce();expect(window.location.replace).toHaveBeenCalledWith('https://identity.example/logout');
});
it('leaves failed provider initiation at a local logout state without claiming completion',()=>{
  h.begin.mockImplementation(()=>{throw Error('private error');});exit();
  expect(h.navigate).toHaveBeenCalledWith('/login?reason=logout',true);expect(window.location.replace).not.toHaveBeenCalled();
});
it('retains local preview exit without starting real IdP logout',()=>{
  h.real=false;h.preview.mockImplementation(()=>{});exit();expect(h.preview).toHaveBeenCalledOnce();expect(h.begin).not.toHaveBeenCalled();expect(h.navigate).toHaveBeenCalledWith('/login',true);
});
