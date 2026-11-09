import {renderToStaticMarkup} from 'react-dom/server';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {access,accessToken} from '../data/access';
import {AccountLabelClient} from '../data/account-labels';
import type {AnalystConversation} from '../data/analyst-contract';
import {AnalystWorkspaceService} from '../data/analyst-workspace';
import {HttpResponseError} from '../data/contracts';
import {platform} from '../data/service';
import {BusinessAnalystResume} from './BusinessAnalystResume';
const h=vi.hoisted(()=>({slots:[] as unknown[],cursor:0,effects:[] as (()=>void|(()=>void))[]}));
vi.mock('react',async original=>({...await original<typeof import('react')>(),useState:(initial:unknown)=>{const i=h.cursor++;if(!(i in h.slots))h.slots[i]=initial;return [h.slots[i],(value:unknown)=>{h.slots[i]=typeof value==='function'?value(h.slots[i]):value;}];},useRef:(initial:unknown)=>{const i=h.cursor++;if(!(i in h.slots))h.slots[i]={current:initial};return h.slots[i];},useEffect:(effect:()=>void|(()=>void))=>h.effects.push(effect),useSyncExternalStore:(_subscribe:unknown,snapshot:()=>unknown)=>snapshot()}));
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
 expect(html).toContain('状态码：'+status);expect(html).not.toContain('RAW_PRIVATE_DETAIL');expect(html).not.toContain('继续业务分析');
});
it('does not expose an old session discovery result after the account changes',async()=>{
 let resolve!:(rows:AnalystConversation[])=>void;vi.spyOn(AnalystWorkspaceService.prototype,'list').mockReturnValue(new Promise(done=>{resolve=done;}));
 render();h.effects.forEach(effect=>effect());accessToken.clear();accessToken.accept('another-synthetic-owner',600);resolve([row]);await flush();
 expect(renderToStaticMarkup(render())).not.toContain('analyst=');
});
it('labels every conversation creator and keeps others read-only in api mode',async()=>{
 vi.spyOn(platform,'modeFor').mockReturnValue('api');
 vi.spyOn(access,'session').mockResolvedValue({subject_id:id(3),subject_type:'human',policy_version:1});
 const other={...row,id:id(4),owner_id:id(5),created_at:'2026-10-15T00:00:00Z'} as AnalystConversation;
 vi.spyOn(AnalystWorkspaceService.prototype,'list').mockResolvedValue([other,row]);
 vi.spyOn(AccountLabelClient.prototype,'read').mockResolvedValue([
  {platform_user_id:id(3),username:'alice',status:'available'},
  {platform_user_id:id(5),username:'bob',status:'available'},
 ]);
 render();h.effects.forEach(effect=>effect());await flush();
 render();h.effects.forEach(effect=>effect());await flush();
 const html=renderToStaticMarkup(render());
 expect(html).toContain('查看业务分析记录');expect(html).toContain('创建人：bob');
 expect(html).toContain('继续业务分析');expect(html).toContain('创建人：你');
 expect(html).toContain('其他分析会话（1）');
});
it('falls back to a neutral creator label when the account name is unavailable',async()=>{
 vi.spyOn(platform,'modeFor').mockReturnValue('api');
 vi.spyOn(access,'session').mockResolvedValue({subject_id:id(9),subject_type:'human',policy_version:1});
 vi.spyOn(AnalystWorkspaceService.prototype,'list').mockResolvedValue([row]);
 vi.spyOn(AccountLabelClient.prototype,'read').mockRejectedValue(new Error('offline'));
 render();h.effects.forEach(effect=>effect());await flush();
 render();h.effects.forEach(effect=>effect());await flush();
 const html=renderToStaticMarkup(render());
 expect(html).toContain('创建人：其他人员');expect(html).toContain('查看业务分析记录');
});
it('reports an empty business without owner-scoped wording',async()=>{
 vi.spyOn(AnalystWorkspaceService.prototype,'list').mockResolvedValue([]);
 render();h.effects.forEach(effect=>effect());await flush();
 expect(renderToStaticMarkup(render())).toContain('此业务暂无分析会话。');
});
