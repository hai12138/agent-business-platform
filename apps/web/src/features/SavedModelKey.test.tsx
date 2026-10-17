import {Children,isValidElement,type ReactElement,type ReactNode} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {DataError} from '../data/contracts';
import type {CredentialTarget} from '../data/model-credentials';
import {ModelKeyRevealClient,type KeyRevealStatus} from '../data/model-key-reveal';
import {Button} from '../ui/components';
import {SavedModelKey} from './SavedModelKey';

const h=vi.hoisted(()=>({slots:[] as unknown[],cursor:0,effects:[] as (()=>void|(()=>void))[]}));
vi.mock('react',async original=>({...await original<typeof import('react')>(),
  useState:(initial:unknown)=>{const i=h.cursor++;if(!(i in h.slots))h.slots[i]=typeof initial==='function'?initial():initial;return [h.slots[i],(value:unknown)=>{h.slots[i]=typeof value==='function'?value(h.slots[i]):value;}];},
  useRef:(initial:unknown)=>{const i=h.cursor++;if(!(i in h.slots))h.slots[i]={current:initial};return h.slots[i];},
  useEffect:(effect:()=>void|(()=>void))=>{h.effects.push(effect);},
}));
const row:CredentialTarget={id:'25ed537d-1f09-479d-8f40-b37b31d99bab',revision:7,selected_revision:7,disabled:false,configuration:{environment:'TEST'}};
const status:KeyRevealStatus={registry_id:row.id,registry_revision:row.revision,generation:'a8800000-0000-4000-8000-0000000000bb',status:'stored',feature_enabled:true,reveal_allowed:true};
const secret='SYNTHETIC_REVEAL_ONLY';
const onReplace=vi.fn();
function render(patch:Partial<Parameters<typeof SavedModelKey>[0]>={}){h.cursor=0;h.effects=[];return SavedModelKey({row,generation:1,onReplace,...patch});}
function mount(){const cleanups=h.effects.map(effect=>effect());return()=>{for(const cleanup of cleanups)cleanup?.();};}
async function flush(){for(let i=0;i<10;i++)await Promise.resolve();}
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[]{return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...elements(child.props.children as ReactNode)]:[]);}
beforeEach(()=>{h.slots=[];h.cursor=0;h.effects=[];onReplace.mockClear();});
afterEach(()=>vi.restoreAllMocks());

it('labels saved credentials in Chinese while retaining an isolated read-only secret and replacement action',async()=>{
  const read=vi.spyOn(ModelKeyRevealClient.prototype,'status').mockResolvedValue(status);
  const reveal=vi.spyOn(ModelKeyRevealClient.prototype,'reveal').mockResolvedValue(secret);
  expect(renderToStaticMarkup(render())).toContain('正在核对并读取已保存密钥…');
  const cleanup=mount();await flush();
  const node=render(),html=renderToStaticMarkup(node),nodes=elements(node);
  expect(html).toContain('已保存的 API 密钥');
  expect(html).toContain('关闭配置不会删除或撤销');
  const display=nodes.find(item=>item.props.role==='textbox');
  expect(display?.props).toMatchObject({'aria-label':'已保存密钥的只读显示','aria-readonly':'true',children:secret});
  expect(nodes.some(item=>item.type==='input')).toBe(false);
  const replace=nodes.find(item=>item.type===Button&&item.props.children==='更换密钥');
  expect(replace).toBeDefined();
  (replace!.props.onClick as ()=>void)();
  expect(onReplace).toHaveBeenCalledOnce();
  expect(read).toHaveBeenCalledExactlyOnceWith(row,expect.any(AbortSignal));
  expect(reveal).toHaveBeenCalledExactlyOnceWith(row,status,expect.any(AbortSignal));
  cleanup();
});

it('immediately hides a saved value for inactive, dirty, saving, revision and session changes',async()=>{
  vi.spyOn(ModelKeyRevealClient.prototype,'status').mockResolvedValue(status);
  const reveal=vi.spyOn(ModelKeyRevealClient.prototype,'reveal').mockResolvedValue(secret);
  render();const cleanup=mount();await flush();
  expect(renderToStaticMarkup(render())).toContain(secret);
  for(const patch of [{active:false},{dirty:true},{saving:true},{generation:2},{row:{...row,revision:8,selected_revision:8}},{row:{...row,selected_revision:6}}]){
    expect(renderToStaticMarkup(render(patch))).not.toContain(secret);
  }
  expect(renderToStaticMarkup(render({dirty:true}))).toContain('旧密钥已暂时隐藏');
  expect(renderToStaticMarkup(render({row:{...row,selected_revision:6}}))).toContain('测试环境当前修订');
  expect(reveal).toHaveBeenCalledOnce();cleanup();
});

it('rejects a late reveal after closing and does not restart it',async()=>{
  let resolve!:(value:string)=>void;
  vi.spyOn(ModelKeyRevealClient.prototype,'status').mockResolvedValue(status);
  const reveal=vi.spyOn(ModelKeyRevealClient.prototype,'reveal').mockReturnValue(new Promise(done=>{resolve=done;}));
  render();const cleanup=mount();await flush();cleanup();
  resolve(secret);await flush();
  expect(renderToStaticMarkup(render({active:false}))).not.toContain(secret);
  expect((reveal.mock.calls[0][2] as AbortSignal).aborted).toBe(true);
  expect(reveal).toHaveBeenCalledOnce();
});

it('shows bounded Chinese read errors without exposing an untrusted response',async()=>{
  vi.spyOn(ModelKeyRevealClient.prototype,'status').mockRejectedValue(new DataError('permission','UNTRUSTED_SECRET_BODY'));
  const reveal=vi.spyOn(ModelKeyRevealClient.prototype,'reveal');
  render();const cleanup=mount();await flush();
  const html=renderToStaticMarkup(render());
  expect(html).toContain('当前账号无权读取已保存密钥状态，请核对会话和权限。');
  expect(html).not.toContain('UNTRUSTED_SECRET_BODY');
  expect(reveal).not.toHaveBeenCalled();cleanup();
});
