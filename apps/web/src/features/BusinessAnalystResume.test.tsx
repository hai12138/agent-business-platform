import {renderToStaticMarkup} from 'react-dom/server';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {accessToken} from '../data/access';
import type {AnalystConversation} from '../data/analyst-contract';
import {AnalystWorkspaceService} from '../data/analyst-workspace';
import {HttpResponseError} from '../data/contracts';
import {BusinessAnalystResume} from './BusinessAnalystResume';
const h=vi.hoisted(()=>({slots:[] as unknown[],cursor:0,effects:[] as (()=>void|(()=>void))[]}));
vi.mock('react',async original=>({...await original<typeof import('react')>(),useState:(initial:unknown)=>{const i=h.cursor++;if(!(i in h.slots))h.slots[i]=initial;return [h.slots[i],(value:unknown)=>{h.slots[i]=typeof value==='function'?value(h.slots[i]):value;}];},useEffect:(effect:()=>void|(()=>void))=>h.effects.push(effect),useSyncExternalStore:(_subscribe:unknown,snapshot:()=>number)=>snapshot()}));
const id=(n:number)=>'a8890000-0000-4000-8000-'+String(n).padStart(12,'0');
const row={id:id(1),business_id:id(2),owner_id:id(3),status:'active',created_at:'2026-10-14T00:00:00Z'} as AnalystConversation;
function render(businessId=id(2)){h.cursor=0;h.effects=[];return BusinessAnalystResume({businessId});}
async function flush(){for(let i=0;i<20;i++)await Promise.resolve();}
beforeEach(()=>{h.slots=[];h.effects=[];accessToken.accept('synthetic-resume-owner',600);});
afterEach(()=>{vi.restoreAllMocks();accessToken.clear();});
it('discovers one exact Business and exposes the retained conversation link without starting work',async()=>{
 const list=vi.spyOn(AnalystWorkspaceService.prototype,'list').mockResolvedValue([row]);
 const start=vi.spyOn(AnalystWorkspaceService.prototype,'start'),send=vi.spyOn(AnalystWorkspaceService.prototype,'send');
 expect(renderToStaticMarkup(render())).toContain('正在读取');h.effects.forEach(effect=>effect());await flush();
 expect(list).toHaveBeenCalledExactlyOnceWith(id(2));expect(renderToStaticMarkup(render())).toContain('/businesses/new?analyst='+id(1));
 expect(start).not.toHaveBeenCalled();expect(send).not.toHaveBeenCalled();
});
it.each([401,403])('keeps discovery HTTP %s explicit',async status=>{
 vi.spyOn(AnalystWorkspaceService.prototype,'list').mockRejectedValue(new HttpResponseError(status,'permission','RAW_PRIVATE_DETAIL'));
 render();h.effects.forEach(effect=>effect());await flush();const html=renderToStaticMarkup(render());
 expect(html).toContain('HTTP '+status);expect(html).not.toContain('RAW_PRIVATE_DETAIL');expect(html).not.toContain('继续业务分析');
});
it('does not expose an old session discovery result after the account changes',async()=>{
 let resolve!:(rows:AnalystConversation[])=>void;vi.spyOn(AnalystWorkspaceService.prototype,'list').mockReturnValue(new Promise(done=>{resolve=done;}));
 render();h.effects.forEach(effect=>effect());accessToken.clear();accessToken.accept('another-synthetic-owner',600);resolve([row]);await flush();
 expect(renderToStaticMarkup(render())).not.toContain('analyst=');
});
