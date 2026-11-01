import {Children,isValidElement,type ReactElement,type ReactNode} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {beforeEach,expect,it,vi} from 'vitest';
import {MemoryAccessToken} from '../data/access';
import {DataError} from '../data/contracts';
import type {HumanUser,IdentityProvider} from '../data/security-directory';
import {Button,Checkbox,Input,Modal,Select} from '../ui/components';
import {ManualIdentityBindingDialog} from './ManualIdentityBinding';
import {ManualIdentityBindingController} from './manual-identity-binding';
const h=vi.hoisted(()=>({slots:[] as unknown[],cursor:0,read:{loading:false,data:undefined as unknown,error:undefined as string|undefined},reload:vi.fn()}));
vi.mock('react',async original=>({...await original<typeof import('react')>(),useState:(initial:unknown)=>{const i=h.cursor++;if(!(i in h.slots))h.slots[i]=typeof initial==='function'?initial():initial;return [h.slots[i],(value:unknown)=>{h.slots[i]=typeof value==='function'?value(h.slots[i]):value;}];},useCallback:(fn:unknown)=>fn,useEffect:()=>undefined,useSyncExternalStore:(_subscribe:unknown,snapshot:()=>unknown)=>snapshot()}));
vi.mock('./RuntimeInteraction',()=>({useRuntimeRead:()=>({...h.read,reload:h.reload})}));
const id='a9000000-0000-4000-8000-000000000001',sourceId='a9000000-0000-4000-8000-000000000002',time='2026-11-01T00:00:00Z';
const user:HumanUser={id,status:'enabled',principal_kind:'human',created_at:time,updated_at:time};
const source:IdentityProvider={id:sourceId,name:'Synthetic provider',issuer:'https://identity.invalid/realm',status:'enabled',created_at:time,updated_at:time};
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[]{return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...elements(child.props.children as ReactNode),...elements(child.props.footer as ReactNode)]:[]);}
function by(node:ReactNode,type:unknown){return elements(node).filter(row=>row.type===type);}
function setup(){
 const token=new MemoryAccessToken();token.accept('synthetic',600);const values=new Map<string,string>();
 const storage={getItem:(key:string)=>values.get(key)??null,setItem:(key:string,value:string)=>{values.set(key,value);},removeItem:(key:string)=>{values.delete(key);}};
 const directory={user:vi.fn().mockResolvedValue(user),providers:vi.fn().mockResolvedValue({items:[source],next_offset:null}),bindings:vi.fn().mockResolvedValue({items:[],next_offset:null}),bindIdentity:vi.fn().mockRejectedValue(new DataError('network','no response'))};
 const auth={session:vi.fn().mockResolvedValue({subject_id:id,subject_type:'human',policy_version:1}),require:vi.fn().mockResolvedValue({})};
 const controller=new ManualIdentityBindingController(user,directory,token,auth,storage),onClose=vi.fn();
 const view=(canCreate=true)=>{h.cursor=0;return ManualIdentityBindingDialog({controller,canCreate,onClose});};return {controller,directory,onClose,view};
}
beforeEach(()=>{h.slots=[];h.cursor=0;h.read={loading:false,data:{items:[source,{...source,id,name:'Disabled source',status:'disabled'}],next_offset:null},error:undefined};});
it('shows manual provenance, exact read-only tuple, only subject input and independent confirmation',async()=>{
 const f=setup();await f.controller.load();f.controller.select(source);f.controller.subject('case-sensitive sub');const node=f.view(),html=renderToStaticMarkup(node);
 expect(html).toContain('由操作者核对外部账号');expect(html).toContain('不提供机器身份核验');expect(html).toContain(user.id);expect(html).toContain(source.id);expect(html).toContain(source.issuer);expect(html).not.toContain('Disabled source');
 expect(by(node,Input)).toHaveLength(1);expect(by(node,Input)[0].props.value).toBe('case-sensitive sub');expect(by(node,Input)[0].props.autoComplete).toBe('off');expect(by(node,Checkbox)[0].props.checked).toBe(false);
 const submit=by(node,Button).find(row=>row.props.children==='确认绑定到平台用户')!;expect(submit.props.disabled).toBe(true);
 (by(node,Checkbox)[0].props.onChange as (event:unknown)=>void)({target:{checked:true}});expect(f.controller.snapshot().confirmed).toBe(true);
 (by(f.view(),Input)[0].props.onChange as (event:unknown)=>void)({target:{value:'changed'}});expect(f.controller.snapshot().confirmed).toBe(false);
});
it('removes stale confirmation when provider changes and does not accept a disabled option',async()=>{
 const f=setup();await f.controller.load();f.controller.select(source);f.controller.subject('s');f.controller.confirm(true);
 (by(f.view(),Select)[0].props.onChange as (event:unknown)=>void)({target:{value:id}});expect(f.controller.snapshot()).toMatchObject({confirmed:false,provider:undefined});
});
it('keeps revoked create permission, stale provider reads and loading fail closed',async()=>{
 const f=setup();await f.controller.load();f.controller.select(source);f.controller.subject('s');f.controller.confirm(true);
 expect(by(f.view(false),Button).find(row=>row.props.children==='确认绑定到平台用户')!.props.disabled).toBe(true);
 h.read={loading:true,data:undefined,error:undefined};expect(by(f.view(),Select)[0].props.disabled).toBe(true);expect(by(f.view(),Button).find(row=>row.props.children==='确认绑定到平台用户')!.props.disabled).toBe(true);
});
it('unknown is closeable and reopening exposes only a GET verification action, never a write button',async()=>{
 const f=setup();await f.controller.load();f.controller.select(source);f.controller.subject('s');f.controller.confirm(true);await f.controller.submit();
 let node=f.view();expect(by(node,Modal)[0].props.dismissible).toBe(true);expect(by(node,Input)[0].props.disabled).toBe(true);expect(by(node,Checkbox)).toHaveLength(0);expect(by(node,Select)).toHaveLength(0);
 expect(by(node,Button).some(row=>row.props.children==='确认绑定到平台用户')).toBe(false);(by(node,Button).find(row=>row.props.children==='关闭')!.props.onClick as ()=>void)();expect(f.onClose).toHaveBeenCalledOnce();
 h.slots=[];node=f.view();expect(renderToStaticMarkup(node)).toContain('结果待核实');(by(node,Button).find(row=>row.props.children==='仅读取核实绑定')!.props.onClick as ()=>void)();for(let i=0;i<6;i++)await Promise.resolve();expect(f.directory.bindings).toHaveBeenCalledOnce();expect(f.directory.bindIdentity).toHaveBeenCalledOnce();expect(f.controller.snapshot().phase).toBe('unknown');
});
