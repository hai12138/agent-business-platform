import {Children,isValidElement,type ChangeEvent,type ReactElement,type ReactNode} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {accessToken} from '../data/access';
import {ModelGovernanceClient,type MetadataRecord,type ModelConfiguration} from '../data/model-governance';
import {Button,Checkbox,Modal,Textarea} from '../ui/components';
import {ModelEnableAction} from './ModelEnableAction';

const h=vi.hoisted(()=>({slots:[] as unknown[],cursor:0,effects:[] as (()=>(()=>void))[],read:true,enable:true,grants:vi.fn()}));
vi.mock('react',async original=>({...await original<typeof import('react')>(),
 useState:(initial:unknown)=>{const i=h.cursor++;if(!(i in h.slots))h.slots[i]=typeof initial==='function'?initial():initial;return [h.slots[i],(value:unknown)=>{h.slots[i]=typeof value==='function'?value(h.slots[i]):value;}];},
 useRef:(initial:unknown)=>{const i=h.cursor++;if(!(i in h.slots))h.slots[i]={current:initial};return h.slots[i];},
 useEffect:(effect:()=>()=>void)=>{h.effects.push(effect);},
}));
vi.mock('../ui/access',()=>({useAccessGrant:(request:{action:string})=>{h.grants(request);return request.action==='read'?h.read:h.enable;}}));
vi.mock('../ui/components',async original=>({...await original<typeof import('../ui/components')>(),Modal:({open,children,footer}:{open:boolean;children:ReactNode;footer:ReactNode})=>open?<div>{children}{footer}</div>:null}));

const id='a8900000-0000-4000-8000-000000000001';
function record():MetadataRecord<ModelConfiguration>{return {id,revision:7,selected_revision:7,disabled:true,configuration:{name:'演示模型（虚构）',provider:'OpenAI-compatible',model_id:'synthetic-model',endpoint:'https://model.example.invalid/chat',type:'Chat',location:'cloud',environment:'TEST',credential_reference:null},verification_status:'unverified',credential_status:'unresolved',verified_capabilities:[],runtime_eligible:false,effective:false,actor_id:id,trace_id:id,reason:'停用原因（虚构）',created_at:'2026-10-18T00:00:00Z',updated_at:'2026-10-18T00:00:00Z'};}
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[]{return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...elements(child.props.children as ReactNode),...elements(child.props.footer as ReactNode)]:[]);}
function button(node:ReactNode,label:string){const result=elements(node).find(item=>item.type===Button&&item.props.children===label);expect(result).toBeDefined();return result!;}
function click(node:ReactNode,label:string){return (button(node,label).props.onClick as ()=>void)();}
function fixture(row=record()){const changed=vi.fn();return {row,changed,view:()=>{h.cursor=0;h.effects=[];return ModelEnableAction({row,onChanged:changed});}};}
function approve(node:ReactNode,reason='核对后启用（虚构）'){
 (elements(node).find(item=>item.type===Textarea)!.props.onChange as (event:ChangeEvent<HTMLTextAreaElement>)=>void)({target:{value:reason}} as ChangeEvent<HTMLTextAreaElement>);
 (elements(node).find(item=>item.type===Checkbox)!.props.onChange as (event:ChangeEvent<HTMLInputElement>)=>void)({target:{checked:true}} as ChangeEvent<HTMLInputElement>);
}
function deferred<T>(){let resolve!:(value:T)=>void;const promise=new Promise<T>(done=>{resolve=done;});return {promise,resolve};}
async function flush(){for(let i=0;i<6;i++)await Promise.resolve();}
beforeEach(()=>{h.slots=[];h.cursor=0;h.effects=[];h.read=true;h.enable=true;h.grants.mockClear();accessToken.accept('synthetic-model-enable',600);});
afterEach(()=>{vi.restoreAllMocks();accessToken.clear();});

it('shows Chinese TEST and key boundaries while preserving the exact model and revision',()=>{
 const f=fixture();click(f.view(),'启用模型');const html=renderToStaticMarkup(f.view());
 expect(html).toContain('演示模型（虚构） · 测试环境 · 修订 7');expect(html).toContain(id);
 expect(html).toContain('不会恢复 API 密钥');expect(html).toContain('启用后仍未验证、不可运行');
 expect(html).not.toContain(' · TEST · ');expect(html).not.toContain('API Key');
 expect(h.grants).toHaveBeenCalledWith({resource_type:'model_registry',action:'read',resource_id:id});
 expect(h.grants).toHaveBeenCalledWith({resource_type:'model_registry',action:'enable',resource_id:id});
});
it.each(['missing-read','missing-enable','enabled','production'] as const)('keeps %s outside the independent enable action',kind=>{
 const row=record();h.read=kind!=='missing-read';h.enable=kind!=='missing-enable';if(kind==='enabled')row.disabled=false;if(kind==='production')row.configuration.environment='PROD';
 const enable=vi.spyOn(ModelGovernanceClient.prototype,'enable'),f=fixture(row);expect(button(f.view(),'启用模型').props.disabled).toBe(true);
 click(f.view(),'启用模型');approve(f.view());click(f.view(),'确认启用');expect(enable).not.toHaveBeenCalled();
 expect(renderToStaticMarkup(f.view())).toContain('仅支持测试环境；请取得模型菜单权限或现有启用及读取授权。');
});
it('requires both explicit confirmation and a nonblank reason without changing the target',async()=>{
 const enable=vi.spyOn(ModelGovernanceClient.prototype,'enable').mockResolvedValue({...record(),revision:8,selected_revision:8,disabled:false}),f=fixture();
 click(f.view(),'启用模型');click(f.view(),'确认启用');expect(enable).not.toHaveBeenCalled();
 (elements(f.view()).find(item=>item.type===Textarea)!.props.onChange as (event:ChangeEvent<HTMLTextAreaElement>)=>void)({target:{value:'尚未确认（虚构）'}} as ChangeEvent<HTMLTextAreaElement>);
 click(f.view(),'确认启用');expect(enable).not.toHaveBeenCalled();
 approve(f.view(),'   ');click(f.view(),'确认启用');expect(enable).not.toHaveBeenCalled();
 approve(f.view(),'  核对后启用（虚构）  ');click(f.view(),'确认启用');await flush();
 expect(enable).toHaveBeenCalledExactlyOnceWith(f.row,'  核对后启用（虚构）  ',true);expect(f.changed).toHaveBeenCalledOnce();
 expect(elements(f.view()).find(item=>item.type===Modal)!.props.open).toBe(false);
});
it('single-flights a pending write and keeps the confirmation dialog nondismissible',async()=>{
 const pending=deferred<MetadataRecord<ModelConfiguration>>(),enable=vi.spyOn(ModelGovernanceClient.prototype,'enable').mockReturnValue(pending.promise),f=fixture();
 click(f.view(),'启用模型');approve(f.view());const ready=f.view();click(ready,'确认启用');click(ready,'确认启用');
 expect(enable).toHaveBeenCalledExactlyOnceWith(f.row,'核对后启用（虚构）',true);expect(elements(f.view()).find(item=>item.type===Modal)!.props.dismissible).toBe(false);
 (elements(f.view()).find(item=>item.type===Modal)!.props.onClose as ()=>void)();expect(f.changed).not.toHaveBeenCalled();expect(elements(f.view()).find(item=>item.type===Modal)!.props.open).toBe(true);
 pending.resolve({...record(),revision:8,selected_revision:8,disabled:false});await flush();expect(f.changed).toHaveBeenCalledOnce();
});
it('keeps an uncertain failed submission locked until an explicit close and reread',async()=>{
 const enable=vi.spyOn(ModelGovernanceClient.prototype,'enable').mockRejectedValue(new Error('model_enable_migration_required')),f=fixture();
 click(f.view(),'启用模型');approve(f.view());click(f.view(),'确认启用');await flush();const failed=f.view(),html=renderToStaticMarkup(failed);
 expect(html).toContain('模型操作未完成，请核对后重新读取（错误码：model_enable_migration_required）');
 expect(html).toContain('请关闭并重新读取当前修订后核对，不要重复提交。');expect(button(failed,'确认启用').props.disabled).toBe(true);
 expect(elements(failed).find(item=>item.type===Textarea)!.props.disabled).toBe(true);expect(elements(failed).find(item=>item.type===Checkbox)!.props.disabled).toBe(true);
 click(failed,'确认启用');expect(enable).toHaveBeenCalledOnce();expect(f.changed).not.toHaveBeenCalled();click(failed,'关闭');expect(f.changed).toHaveBeenCalledOnce();
});
it.each(['identity','unmount'] as const)('ignores a late completion after %s changes',async kind=>{
 const pending=deferred<MetadataRecord<ModelConfiguration>>(),enable=vi.spyOn(ModelGovernanceClient.prototype,'enable').mockReturnValue(pending.promise),f=fixture();
 const initial=f.view(),cleanup=h.effects[0]();click(initial,'启用模型');approve(f.view());const ready=f.view();click(ready,'确认启用');
 if(kind==='identity')accessToken.accept('replacement-model-enable',600);else cleanup();
 pending.resolve({...record(),revision:8,selected_revision:8,disabled:false});await flush();
 expect(enable).toHaveBeenCalledOnce();expect(f.changed).not.toHaveBeenCalled();expect(elements(f.view()).find(item=>item.type===Modal)!.props.open).toBe(true);
 click(f.view(),'确认启用');expect(enable).toHaveBeenCalledOnce();
});
