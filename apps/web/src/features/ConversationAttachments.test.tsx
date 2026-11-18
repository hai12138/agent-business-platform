import {Children,isValidElement,type ChangeEvent,type ReactElement,type ReactNode} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {accessToken} from '../data/access';
import type {Attachment} from '../data/attachments';
import type {ContentCapabilities,ContentFile} from '../data/content';
import {HttpResponseError} from '../data/contracts';
import {Button,Input,Table} from '../ui/components';
import {ConversationAttachments} from './ConversationAttachments';

const h=vi.hoisted(()=>({capture:false,cursor:0,lane:'shell',states:{} as Record<string,unknown[]>,effects:[] as (()=>void)[],request:vi.fn<(path:string,method?:string,body?:unknown)=>Promise<unknown>>(),rows:[] as Attachment[],terminal:'',readError:'',denyRemove:false}));
vi.mock('../data/service',()=>({platform:{http:{request:h.request}}}));
vi.mock('react',async original=>{
 const actual=await original<typeof import('react')>();return {...actual,
  useState:(initial:unknown)=>{if(!h.capture)return actual.useState(initial);const states=h.states[h.lane]??=[],index=h.cursor++;if(!(index in states))states[index]=typeof initial==='function'?initial():initial;return [states[index],(next:unknown)=>{states[index]=typeof next==='function'?next(states[index]):next;}];},
  useRef:(initial:unknown)=>{if(!h.capture)return actual.useRef(initial);const states=h.states[h.lane]??=[],index=h.cursor++;if(!(index in states))states[index]={current:initial};return states[index];},
  useEffect:(effect:()=>void|(()=>void),deps:unknown[])=>{if(!h.capture)return actual.useEffect(effect,deps);const states=h.states[h.lane]??=[],index=h.cursor++,old=states[index] as unknown[]|undefined;if(!old||deps.some((value,i)=>value!==old[i])){states[index]=deps;h.effects.push(effect);}},
 };
});
const actor='a6600000-0000-4000-8000-000000000001',context='a6600000-0000-4000-8000-000000000002',fileId='a6600000-0000-4000-8000-000000000003',key='a6600000-0000-4000-8000-000000000004';
const caps:ContentCapabilities={media_types:['text/plain','text/markdown'],file_max_bytes:2048,request_max_bytes:4096,stored_bytes_limit:8192,max_sources:20,processing_available:false,retrieval_available:false,publication_available:false,blockers:[]};
const bytes=new TextEncoder().encode('Original File 原文\r\n');
const file={name:'Original File（虚构）.txt',size:bytes.length,arrayBuffer:async()=>bytes.buffer} as File;
const savedFile:ContentFile={id:fileId,owner_id:actor,environment:'TEST',name:file.name,media_type:'text/plain',byte_length:bytes.length,sha256:'a'.repeat(64),disabled:false,created_at:'2026-10-18T00:00:00Z',trace_id:key};
const values=new Map<string,string>();
const storageKey=(kind:'conversation'|'instance')=>(kind==='instance'?'abp.instance-attachment.v1.':'abp.attachment.v1.')+actor+'.'+context;
const stored=(kind:'conversation'|'instance')=>JSON.parse(values.get(storageKey(kind))||'null') as Record<string,unknown>|null;
function seed(kind:'conversation'|'instance',stage='ready'){values.set(storageKey(kind),JSON.stringify({actor,context,revision:7,stage,key,file:fileId,attachment:null}));}
function row(kind:'conversation'|'instance',creator=actor):Attachment{return {id:key,file_id:fileId,file_sha256:savedFile.sha256,purpose:'Original purpose（虚构）',revision:1,state:'attached',created_at:savedFile.created_at,removed_at:null,...(kind==='instance'?{instance_id:context,creator_id:creator,business_id:actor,business_version_id:context,business_hash:'b'.repeat(64)}:{conversation_id:context,owner_id:actor,agent_version_id:context,agent_hash:'b'.repeat(64)})};}
function capture(render:()=>ReactElement,lane='dialog'){h.capture=true;h.cursor=0;h.lane=lane;try{return render();}finally{h.capture=false;}}
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[]{return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...elements(child.props.children as ReactNode)]:[]);}
function find<T>(node:ReactNode,type:unknown,predicate:(props:T)=>boolean=()=>true):ReactElement<T>{const found=elements(node).find(element=>element.type===type&&predicate(element.props as T));if(!found)throw new Error('Expected actual attachment component missing');return found as ReactElement<T>;}
function button(node:ReactNode,text:string){return find<Parameters<typeof Button>[0]>(node,Button,props=>Children.toArray(props.children).join('')===text);}
function click(node:ReactNode,text:string){const control=button(node,text);expect(control.props.disabled).not.toBe(true);control.props.onClick?.({} as never);}
async function settle(view:()=>ReactElement){for(let round=0;round<3;round++){view();for(const effect of h.effects.splice(0))effect();for(let i=0;i<40;i++)await Promise.resolve();}return view();}
async function open(kind:'conversation'|'instance'){
 const shell=()=>capture(()=>ConversationAttachments({conversation:context,actor,kind}),'shell');click(shell(),kind==='instance'?'实例附件':'会话附件');
 const dialog=(shell().props as {children:ReactElement<Record<string,unknown>>[]}).children[1];
 expect(dialog.key).toBe(kind+':'+context+':'+actor);expect(dialog.props).toMatchObject({kind,conversation:context,actor});
 const view=()=>capture(()=>(dialog.type as (props:typeof dialog.props)=>ReactElement)(dialog.props));await settle(view);return view;
}
type AttachmentTable={rows:Attachment[];columns:{key:string;title:string;render:(row:Attachment)=>ReactNode}[]};
function table(tree:ReactNode){return find<AttachmentTable>(tree,Table).props;}
function actions(tree:ReactNode,index=0){const grid=table(tree);return grid.columns.find(column=>column.key==='remove')!.render(grid.rows[index]);}
const posts=()=>h.request.mock.calls.filter(call=>call[1]==='POST');
beforeEach(()=>{
 h.capture=false;h.cursor=0;h.states={};h.effects=[];h.rows=[];h.terminal='';h.readError='';h.denyRemove=false;values.clear();accessToken.clear();
 vi.stubGlobal('window',{sessionStorage:{getItem:(name:string)=>values.get(name)??null,setItem:(name:string,value:string)=>values.set(name,value)}});
 h.request.mockReset().mockImplementation(async(path,method,body)=>{
  if(path==='/access/session')return {subject_id:actor,subject_type:'human'};
  if(h.readError)throw new Error(h.readError);
  if(path==='/content-capabilities')return caps;
  if(path==='/conversations/'+context)return {id:context,owner_id:actor,status:'active',revision:7};
  if(path==='/business-instances/'+context)return {id:context,business_id:actor,version_id:context,applicant_id:fileId,workflow_state:h.terminal||'running',revision:7};
  if(path.endsWith('/attachments?limit=100&offset=0'))return {items:h.rows,next_offset:null};
  if(path==='/files/'+fileId)return savedFile;
  const payload=body as {idempotency_key:string};
  if(path==='/files'&&method==='POST')return {operation:'file.create',idempotency_key:payload.idempotency_key,resource_id:fileId,target_id:fileId,event_id:actor,accepted_revision:null,created_at:savedFile.created_at};
  const kind=path.startsWith('/business-instances/')?'instance':'conversation';
  if(path.endsWith('/remove')&&h.denyRemove)throw new HttpResponseError(403,'permission','ATTACHMENT_DETACH_DENIED');
  if(method==='POST'||path.includes('/attachment-receipts/')){const removing=path.endsWith('/remove');if(method==='POST')h.rows=[removing?{...h.rows[0],state:'removed',revision:2,removed_at:savedFile.created_at}:row(kind)];return {idempotency_key:payload?.idempotency_key??key,operation:removing?'remove':'attach',[kind+'_id']:context,attachment_id:key,accepted_revision:removing?2:1,event_id:actor,created_at:savedFile.created_at};}
  throw new Error('Unexpected fixture request '+path);
 });
});
afterEach(()=>{vi.unstubAllGlobals();});

it.each(['conversation','instance'] as const)('keeps %s upload and explicit association separate with original bytes and revision',async kind=>{
 const view=await open(kind);expect(posts()).toHaveLength(0);
 find<Parameters<typeof Input>[0]>(view(),Input,props=>props.type==='file').props.onChange?.({target:{files:[file]}} as unknown as ChangeEvent<HTMLInputElement>);
 click(view(),'上传文件');let tree=await settle(view);expect(posts()).toHaveLength(1);const upload=posts()[0];
 expect(upload[0]).toBe('/files');expect(upload[2]).toEqual({name:file.name,media_type:'text/plain',environment:'TEST',content_base64:btoa(String.fromCharCode(...bytes)),purpose:'attachment',idempotency_key:stored(kind)!.key});
 expect(stored(kind)).toEqual({actor,context,revision:7,stage:'ready',key:expect.any(String),file:fileId,attachment:null});
 let html=renderToStaticMarkup(tree);expect(html).toContain(file.name);expect(html).toContain(bytes.length+' 字节');expect(html).toContain('文件已保存，尚未关联');expect(table(tree).columns.find(column=>column.key==='file')!.title).toBe('文件');
 const purpose='Original purpose 原文（虚构）';find<Parameters<typeof Input>[0]>(tree,Input,props=>props['aria-label']==='附件用途').props.onChange?.({target:{value:purpose}} as ChangeEvent<HTMLInputElement>);
 click(view(),'确认关联当前'+(kind==='instance'?'实例':'会话'));tree=await settle(view);expect(posts()).toHaveLength(2);const association=posts()[1];
 expect(association[0]).toBe((kind==='instance'?'/business-instances/':'/conversations/')+context+'/attachments');expect(association[2]).toEqual({file_id:fileId,purpose,['expected_'+kind+'_revision']:7,idempotency_key:expect.any(String)});expect((association[2] as {idempotency_key:string}).idempotency_key).not.toBe((upload[2] as {idempotency_key:string}).idempotency_key);
 expect(stored(kind)).toBeNull();html=renderToStaticMarkup(tree);expect(html).toContain('附件已关联当前'+(kind==='instance'?'实例':'会话'));expect(h.request.mock.calls.some(call=>/knowledge|turn|invocation/.test(call[0]))).toBe(false);
});
it.each(['conversation','instance'] as const)('cancels a ready %s association without deleting the saved file',async kind=>{
 seed(kind);const before=structuredClone(savedFile),view=await open(kind);click(view(),'取消关联');const tree=await settle(view);
 expect(renderToStaticMarkup(tree)).toContain('已取消关联；已保存文件保留');expect(stored(kind)).toBeNull();expect(savedFile).toEqual(before);expect(posts()).toHaveLength(0);expect(h.request.mock.calls.some(call=>call[1]==='DELETE'||call[0].endsWith('/disable'))).toBe(false);
});
it('keeps unknown association recovery explicit, scoped to its original key, and never resends',async()=>{
 seed('conversation','attach');const view=await open('conversation'),tree=view();expect(renderToStaticMarkup(tree)).toContain('关闭或切换页面不会重发');expect(renderToStaticMarkup(tree)).not.toContain('取消关联');expect(h.request.mock.calls.some(call=>call[0].includes('/attachment-receipts/'))).toBe(false);
 click(tree,'核实附件回执');await settle(view);expect(h.request.mock.calls.filter(call=>call[0].includes('/attachment-receipts/')).map(call=>call[0])).toEqual(['/conversations/'+context+'/attachment-receipts/'+key+'?operation=attach']);expect(posts()).toHaveLength(0);expect(stored('conversation')).toBeNull();
});
it.each(['completed','cancelled'])('keeps %s instances read-only while retaining historical download',async state=>{
 h.terminal=state;h.rows=[row('instance')];const view=await open('instance'),tree=view();expect(find<Parameters<typeof Input>[0]>(tree,Input,props=>props.type==='file').props.disabled).toBe(true);expect(button(tree,'上传文件').props.disabled).toBe(true);expect(button(actions(tree),'撤销关联').props.disabled).toBe(true);expect(button(actions(tree),'下载原文件').props.disabled).toBe(false);expect(posts()).toHaveLength(0);expect(table(tree).rows).toEqual(h.rows);
});
it('keeps creator restriction separate from current detach permission and explicit confirmation',async()=>{
 h.rows=[row('instance',fileId)];let view=await open('instance');expect(button(actions(view()),'撤销关联').props.disabled).toBe(true);expect(posts()).toHaveLength(0);
 h.states={};h.effects=[];h.rows=[row('instance')];h.denyRemove=true;const before=structuredClone(h.rows);view=await open('instance');click(actions(view()),'撤销关联');expect(posts()).toHaveLength(0);expect(renderToStaticMarkup(view())).toContain('原文件保留，当前关联不能恢复。');
 click(view(),'确认撤销关联');const tree=await settle(view);expect(posts()).toHaveLength(1);expect(posts()[0][2]).toEqual({expected_revision:1,expected_instance_revision:7,idempotency_key:expect.any(String)});expect(renderToStaticMarkup(tree)).toContain('操作未完成，请核对当前状态（错误码：ATTACHMENT_DETACH_DENIED）');expect(h.rows).toEqual(before);expect(stored('instance')).toBeNull();
});
it.each(['ATTACHMENT_READ_DENIED','当前附件不可读取。','unchanged diagnostic sentence'])('only explains a pure error code at display: %s',async error=>{
 h.readError=error;const view=await open('conversation'),html=renderToStaticMarkup(view());expect(html).toContain(error==='ATTACHMENT_READ_DENIED'?'操作未完成，请核对当前状态（错误码：ATTACHMENT_READ_DENIED）':error);expect(h.readError).toBe(error);expect(posts()).toHaveLength(0);
});
