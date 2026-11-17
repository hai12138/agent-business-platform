import { Children,isValidElement,type ReactElement,type ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach,beforeEach,expect,it,vi } from 'vitest';
import { RealLoginView } from './RealLoginView';
import { Button } from '../ui/components';
const h=vi.hoisted(()=>({slots:[] as unknown[],cursor:0,effects:[] as (()=>void|(()=>void))[],begin:vi.fn(),complete:vi.fn(),navigate:vi.fn(),logout:vi.fn(),logoutRedirect:vi.fn(),paused:false,enabled:true,LoginError:class LoginError extends Error{constructor(public reason:string){super('企业认证校验失败，请重新登录');this.name='LoginError';}}}));
vi.mock('react',async original=>({...await original<typeof import('react')>(),
  useState:(initial:unknown)=>{const i=h.cursor++;if(!(i in h.slots))h.slots[i]=typeof initial==='function'?initial():initial;return [h.slots[i],(value:unknown)=>{h.slots[i]=value;}];},
  useRef:(initial:unknown)=>{const i=h.cursor++;if(!(i in h.slots))h.slots[i]={current:initial};return h.slots[i];},
  useCallback:(callback:unknown)=>callback,
  useEffect:(effect:()=>void|(()=>void))=>{h.effects.push(effect);},
}));
vi.mock('../data/oidc',()=>({get oidcLogin(){return h.enabled?{}:undefined;},beginLoginRedirect:h.begin,onLoginRetry:()=>()=>undefined,beginLogoutRedirect:h.logoutRedirect,completeLoginRedirect:h.complete,completeLogoutRedirect:h.logout,loginPausedAfterLogout:()=>h.paused,LoginError:h.LoginError}));
vi.mock('../ui/router',async original=>({...await original<typeof import('../ui/router')>(),navigate:h.navigate}));
function deferred<T>(){let resolve!:(value:T)=>void;const promise=new Promise<T>(done=>{resolve=done;});return {promise,resolve};}
function view(){h.cursor=0;h.effects=[];return RealLoginView();}
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[]{return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...elements(child.props.children as ReactNode)]:[]);}
function mount(){const cleanups=h.effects.map(effect=>effect());return ()=>cleanups.forEach(cleanup=>cleanup?.());}
function submit(element:ReactNode){const form=elements(element).find(node=>node.type==='form');if(!form)throw new Error('Login form missing');(form.props.onSubmit as (event:{preventDefault:()=>void})=>void)({preventDefault:vi.fn()});}
beforeEach(()=>{h.slots=[];h.cursor=0;h.effects=[];h.enabled=true;h.paused=false;vi.clearAllMocks();vi.stubGlobal('window',{location:{search:'',replace:vi.fn()}});});
afterEach(()=>vi.unstubAllGlobals());

it('renders one clear provider-login action without fake credential fields in the formal layout',()=>{
  const element=view(),html=renderToStaticMarkup(element);
  expect(html).toContain('auth-layout f9-login');expect(html).toContain('auth-brand');expect(html).toContain('auth-form');
  expect(html).not.toContain('<input');expect(html).not.toContain('登录并进入工作台');expect(html).toContain('正在恢复企业登录');
  const buttons=elements(element).filter(node=>node.type===Button);expect(buttons).toHaveLength(1);expect(buttons[0].props.children).toBe('重试登录');
});
it('only begins once for repeated click/submit and does not navigate to the workbench early',async()=>{
  const pending=deferred<string>();h.begin.mockReturnValue(pending.promise);window.location.search='?returnTo=%2Fsettings%2Fmodels';
  const element=view();submit(element);submit(element);expect(h.begin).toHaveBeenCalledExactlyOnceWith('/settings/models',false);
  const busy=view();expect(renderToStaticMarkup(busy)).toContain('正在前往登录');expect(elements(busy).find(node=>node.type===Button)?.props.busy).toBe(true);
  expect(window.location.replace).not.toHaveBeenCalled();expect(h.navigate).not.toHaveBeenCalled();
  pending.resolve('https://identity.example/authorize');await Promise.resolve();
  expect(window.location.replace).toHaveBeenCalledExactlyOnceWith('https://identity.example/authorize');submit(view());expect(h.begin).toHaveBeenCalledOnce();
});
it('allows retry after initiation failure without reflecting sensitive provider errors',async()=>{
  h.begin.mockRejectedValueOnce(new Error('private-provider-detail')).mockResolvedValueOnce('https://identity.example/authorize');
  submit(view());await Promise.resolve();const retry=view(),html=renderToStaticMarkup(retry);
  expect(html).toContain('无法开始企业认证');expect(html).not.toContain('private-provider-detail');expect(elements(retry).find(node=>node.type===Button)?.props.busy).toBe(false);
  submit(retry);await Promise.resolve();expect(h.begin).toHaveBeenCalledTimes(2);expect(window.location.replace).toHaveBeenCalledOnce();
});
it('does not navigate with missing identity configuration',()=>{
  h.enabled=false;submit(view());expect(renderToStaticMarkup(view())).toContain('企业登录尚未配置');expect(h.begin).not.toHaveBeenCalled();expect(window.location.replace).not.toHaveBeenCalled();
});
it('waits for a verified callback before replacing login with the requested product route',async()=>{
  window.location.search='?code=synthetic&state=synthetic';const pending=deferred<{returnTo:string}>();h.complete.mockReturnValue(pending.promise);
  expect(renderToStaticMarkup(view())).toContain('正在验证登录');mount();submit(view());expect(h.begin).not.toHaveBeenCalled();expect(h.navigate).not.toHaveBeenCalled();
  pending.resolve({returnTo:'/settings/models'});await Promise.resolve();expect(h.navigate).toHaveBeenCalledExactlyOnceWith('/settings/models',true);
});
it('returns provider cancellation to a retryable login and ignores a callback after unmount',async()=>{
  window.location.search='?error=access_denied';h.complete.mockRejectedValueOnce(new Error('private-provider-detail'));
  view();mount();await Promise.resolve();await Promise.resolve();
  const retry=view();expect(renderToStaticMarkup(retry)).toContain('企业认证校验失败');expect(renderToStaticMarkup(retry)).not.toContain('private-provider-detail');expect(elements(retry).find(node=>node.type===Button)?.props.busy).toBe(false);expect(h.navigate).not.toHaveBeenCalled();
  h.slots=[];const pending=deferred<{returnTo:string}>();h.complete.mockReturnValue(pending.promise);view();const cleanup=mount();cleanup();pending.resolve({returnTo:'/dashboard'});await Promise.resolve();expect(h.navigate).not.toHaveBeenCalled();
});


it('starts PKCE automatically once across StrictMode effect replay and uses replacement navigation',async()=>{
  const pending=deferred<string>();h.begin.mockReturnValue(pending.promise);
  view();const cleanup=mount();cleanup();mount();
  expect(h.begin).toHaveBeenCalledExactlyOnceWith('/dashboard',false);
  pending.resolve('https://identity.example/authorize');await Promise.resolve();
  expect(window.location.replace).toHaveBeenCalledExactlyOnceWith('https://identity.example/authorize');
});
it('keeps explicit platform logout stable until the Human chooses to sign in again',async()=>{
  window.location.search='?reason=logout';h.begin.mockResolvedValue('https://identity.example/authorize');
  const element=view();mount();expect(h.begin).not.toHaveBeenCalled();
  expect(renderToStaticMarkup(element)).toContain('平台会话已退出');
  submit(element);await Promise.resolve();expect(h.begin).toHaveBeenCalledOnce();
});
it('does not navigate when the login view leaves before PKCE preparation finishes',async()=>{
  const pending=deferred<string>();h.begin.mockReturnValue(pending.promise);
  view();const cleanup=mount();cleanup();pending.resolve('https://identity.example/authorize');await Promise.resolve();
  expect(window.location.replace).not.toHaveBeenCalled();
});
it('does not automatically retry a failed callback or cancelled provider session',async()=>{
  window.location.search='?error=access_denied';h.complete.mockRejectedValue(new Error('private'));
  view();mount();await Promise.resolve();await Promise.resolve();view();mount();
  expect(h.begin).not.toHaveBeenCalled();expect(window.location.replace).not.toHaveBeenCalled();
});
it('contains a synchronous callback failure and keeps immediate callback handling and explicit retry',()=>{
  window.location.search='?code=synthetic&state=synthetic';h.complete.mockImplementation(()=>{throw new Error('private history failure');});
  view();expect(()=>mount()).not.toThrow();expect(h.complete).toHaveBeenCalledOnce();
  const markup=renderToStaticMarkup(view());expect(markup).toContain('企业认证校验失败');expect(markup).not.toContain('private history failure');
  expect(h.navigate).not.toHaveBeenCalled();expect(h.begin).not.toHaveBeenCalled();expect(window.location.replace).not.toHaveBeenCalled();
});

it('does not auto-login on a fresh tab after another tab logged out',()=>{
  h.paused=true;const element=view();mount();expect(h.begin).not.toHaveBeenCalled();expect(renderToStaticMarkup(element)).toContain('平台会话已退出');
  expect(renderToStaticMarkup(element)).toContain('注销尚未确认');
});
it.each([true,false])('contains a logout callback and keeps explicit account selection (verified=%s)',verified=>{
  window.location.search='?state=synthetic';h.logout.mockImplementation(()=>{if(!verified)throw Error('private logout detail');});
  view();mount();const markup=renderToStaticMarkup(view());
  expect(h.logout).toHaveBeenCalledOnce();expect(h.complete).not.toHaveBeenCalled();expect(h.begin).not.toHaveBeenCalled();expect(h.navigate).not.toHaveBeenCalled();
  expect(markup).toContain(verified?'已退出登录':'无法确认企业登录状态已退出');expect(markup).not.toContain('private logout detail');
});

it('restores a refreshed product page without claiming a session error or forcing new credentials',()=>{
  window.location.search='?reason=session&returnTo=%2Fsettings%2Fmodels';h.begin.mockReturnValue(new Promise(()=>{}));
  const element=view();mount();expect(h.begin).toHaveBeenCalledExactlyOnceWith('/settings/models',false);
  const html=renderToStaticMarkup(element);expect(html).toContain('已有有效登录时将自动返回');expect(html).not.toContain('请重新登录以验证平台会话');
});
it.each(['?reason=logout','?state=synthetic',''])('retains captured logout intent after another tab clears pause (%s)',search=>{
  window.location.search=search;h.paused=true;h.begin.mockReturnValue(new Promise(()=>{}));const element=view();mount();h.paused=false;
  submit(view());expect(h.begin).toHaveBeenCalledExactlyOnceWith('/dashboard',true);expect(renderToStaticMarkup(element)).toContain('平台会话已退出');
});
it('refreshing or returning to the explicit logout route does not auto-start SSO',()=>{
  h.begin.mockReturnValue(new Promise(()=>{}));for(let page=0;page<3;page++){h.slots=[];window.location.search='?reason=logout';view();const cleanup=mount();cleanup();}
  expect(h.begin).not.toHaveBeenCalled();expect(window.location.replace).not.toHaveBeenCalled();
});

it.each([
  ['callback_expired','登录已超时，或在其他页面重新发起了登录/退出，请重新登录。'],
  ['provider_rejected','企业身份服务拒绝了本次登录（账号可能已被禁用），请重新登录或联系管理员。'],
  ['provider_unreachable','无法连接企业身份服务，请检查网络或联系管理员。'],
  ['exchange_rejected','登录凭证已失效，请重新登录。'],
  ['identity_provider_unavailable','平台暂时无法向企业身份服务核验登录（可能是证书或网络问题），请联系管理员。'],
  ['account_not_provisioned','该账号尚未在平台开通或已停用。请联系管理员开通，或切换其他账号登录。'],
  ['not_human','该账号不是人员账号，不能登录平台，请切换账号。'],
  ['platform_unavailable','平台服务暂时不可用，请稍后重试或联系管理员。'],
  ['session_rejected','企业认证校验失败，请重新登录或联系管理员。'],
  ['unknown','企业认证校验失败，请重新登录或联系管理员。'],
] as const)('shows the specific safe message for login failure %s',async(reason,message)=>{
  window.location.search='?code=synthetic&state=synthetic';h.complete.mockRejectedValue(new h.LoginError(reason));
  view();mount();await Promise.resolve();await Promise.resolve();
  const markup=renderToStaticMarkup(view());expect(markup).toContain(message);expect(markup).not.toContain('private');
});
it('retries a failed callback with forced provider login and offers account switching',async()=>{
  window.location.search='?code=synthetic&state=synthetic';h.complete.mockRejectedValue(new h.LoginError('provider_rejected'));h.begin.mockResolvedValue('https://identity.example/authorize');
  view();mount();await Promise.resolve();await Promise.resolve();
  const retry=view(),buttons=elements(retry).filter(node=>node.type===Button);
  expect(buttons[0].props.children).toBe('重新登录');expect(buttons.map(node=>node.props.children)).toContain('切换账号');
  expect(renderToStaticMarkup(retry)).toContain('重新登录需要重新输入账号和密码，可以输入其他账号。');
  submit(retry);await Promise.resolve();expect(h.begin).toHaveBeenCalledWith('/dashboard',true);
});
it('switches account through provider logout and reports a failed logout',async()=>{
  window.location.search='?code=synthetic&state=synthetic';h.complete.mockRejectedValue(new h.LoginError('account_not_provisioned'));
  view();mount();await Promise.resolve();await Promise.resolve();
  const retry=view(),switchButton=elements(retry).find(node=>node.type===Button&&node.props.children==='切换账号');
  expect(switchButton).toBeDefined();
  (switchButton!.props.onClick as ()=>void)();expect(h.logoutRedirect).toHaveBeenCalledOnce();expect(h.begin).not.toHaveBeenCalled();
  h.logoutRedirect.mockImplementation(()=>{throw new Error('private logout detail');});
  (switchButton!.props.onClick as ()=>void)();
  const markup=renderToStaticMarkup(view());expect(markup).toContain('无法退出企业登录，请关闭浏览器后重试。');expect(markup).not.toContain('private logout detail');
});
it('retains explicit account-switch intent through failed callback after another tab resumes',async()=>{
  const {OidcLogin}=await vi.importActual<typeof import('../data/oidc')>('../data/oidc');
  const {AccessService,MemoryAccessToken}=await import('../data/access');
  const config={issuer:'https://identity.example/realms/company',clientId:'platform-web',redirectUri:'https://platform.example/login'};
  const storage=()=>{const m=new Map<string,string>();return {getItem:(k:string)=>m.get(k)??null,setItem:(k:string,v:string)=>{m.set(k,v);},removeItem:(k:string)=>{m.delete(k);}};};
  const shared=storage(),savedA=storage();
  const fixture=(saved=storage())=>{const transport=vi.fn<typeof fetch>(),token=new MemoryAccessToken();return {transport,token,login:new OidcLogin(config,saved,new AccessService('/api',transport,token),transport,Date.now,shared)};};
  const a=fixture(savedA),b=fixture();a.login.beginLogout();
  const forced=new URL(await a.login.begin('/dashboard',true));expect(forced.searchParams.get('prompt')).toBe('login');
  const other=new URL(await b.login.begin('/dashboard'));
  b.transport.mockResolvedValueOnce(Response.json({access_token:'synthetic-review-bearer',expires_in:60,token_type:'Bearer'})).mockResolvedValueOnce(Response.json({subject_id:'e58e07e9-3097-4526-a888-1eccd6e6c406',subject_type:'human',policy_version:2}));
  await b.login.complete(config.redirectUri+'?'+new URLSearchParams({code:'synthetic-review-code',state:other.searchParams.get('state')!,iss:config.issuer}));
  const returned=fixture(savedA);
  window.location.search='?'+new URLSearchParams({error:'access_denied',state:forced.searchParams.get('state')!,iss:config.issuer});
  h.paused=returned.login.loginPaused();expect(h.paused).toBe(false);
  h.complete.mockImplementation(()=>returned.login.complete(config.redirectUri+window.location.search));
  h.begin.mockImplementation((path:string,force:boolean)=>returned.login.begin(path,force));
  view();mount();await vi.waitFor(()=>expect(renderToStaticMarkup(view())).toContain('企业认证校验失败'));
  submit(view());const retry=new URL(await h.begin.mock.results[0].value);
  try {expect(retry.searchParams.get('prompt')).toBe('login');}
  finally {a.login.cancel();b.login.cancel();returned.login.cancel();}
});
