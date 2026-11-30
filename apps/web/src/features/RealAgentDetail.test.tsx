import { formatDateTime } from '../ui/datetime';
import {renderToStaticMarkup} from 'react-dom/server';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {accessToken} from '../data/access';
import type {AccountLabel} from '../data/account-labels';
import type {AgentDetail} from '../data/real-agent-detail';
import {AgentDetailContent,RealAgentDetail} from './RealAgentDetail';

const reads=vi.hoisted(()=>({state:{loading:true,data:undefined as AgentDetail|undefined,error:undefined as string|undefined,reload:vi.fn()},labels:vi.fn<(ids:readonly string[],enabled?:boolean)=>ReadonlyMap<string,AccountLabel>>()}));
vi.mock('../ui/use-account-labels',()=>({useAccountLabels:reads.labels}));
vi.mock('./RuntimeInteraction',()=>({useRuntimeRead:()=>reads.state}));
vi.mock('react',async original=>({...await original<typeof import('react')>(),useSyncExternalStore:(_subscribe:unknown,snapshot:()=>number)=>snapshot()}));
const id='a7700000-0000-4000-8000-000000000001',versionId='a7700000-0000-4000-8000-000000000002',owner='a7700000-0000-4000-8000-000000000003',publication='a7700000-0000-4000-8000-000000000004',resource='a7700000-0000-4000-8000-000000000005';
const configuration={name:'API Agent name',description:'API purpose',instruction:'Saved instructions',model_policy:{resource_id:resource,version:'policy-r3'},publication_ids:[publication],extra_knowledge:[{resource_id:resource,version:'knowledge-r2'}],channel_intent:['web' as const],router:{mode:'authorized_intent' as const,ambiguous:'clarify' as const,no_match:'clarify' as const}};
const detail:AgentDetail={draft:{id,revision:2,configuration,created_by:owner,created_at:'2026-10-09T00:00:00Z',updated_at:'2026-10-09T00:01:00Z'},versions:[{id:versionId,agent_id:id,revision:2,configuration,capabilities:[{publication_id:publication,candidate_id:owner,digest:'a'.repeat(64),business_id:resource,business_version_id:versionId,business_hash:'b'.repeat(64),capability_id:owner,capability_version:'capability-r9'}],integrity_hash:'c'.repeat(64),actor_id:owner,trace_id:owner,frozen_at:'2026-10-09T00:00:00Z'}]};
beforeEach(()=>{reads.labels.mockReset().mockReturnValue(new Map());});
afterEach(()=>{reads.state={loading:true,data:undefined,error:undefined,reload:vi.fn()};accessToken.clear();});

const humans=[6,7,8].map(suffix=>'a7700000-0000-4000-8000-00000000000'+suffix);
const namedDetail:AgentDetail={draft:{...detail.draft,created_by:humans[0]},versions:[
  {...detail.versions[0],actor_id:humans[1]},
  {...detail.versions[0],id:'a7700000-0000-4000-8000-000000000009',revision:1,actor_id:humans[2]},
]};
it.each([
  ['overview',[humans[0]]],['capabilities',[humans[1]]],['versions',[humans[1],humans[2]]],['knowledge',[]],
] as const)('queries only displayed Human provenance once in %s and preserves stable source IDs', (view,ids)=>{
  reads.labels.mockReturnValue(new Map<string,AccountLabel>(humans.map((subject,index)=>[subject,{platform_user_id:subject,status:'available',username:'Synthetic account '+index}])));
  const original=structuredClone(namedDetail),markup=renderToStaticMarkup(<AgentDetailContent detail={namedDetail} view={view}/>);
  expect(reads.labels).toHaveBeenCalledExactlyOnceWith(ids,ids.length>0);
  for(const subject of ids){expect(markup).toContain('Synthetic account '+humans.indexOf(subject));expect(markup).toContain(subject);}
  expect(markup).toContain(resource);expect(markup).toContain('href="/agents/'+id+'/builder"');expect(namedDetail).toEqual(original);
  if(view==='capabilities'||view==='versions')for(const value of [publication,versionId,owner,'capability-r9','c'.repeat(64),formatDateTime(detail.versions[0].frozen_at)])expect(markup).toContain(value);
});
it.each(['overview','capabilities','versions'] as const)('keeps complete Human IDs with unavailable accounts in %s',view=>{
  reads.labels.mockReturnValue(new Map<string,AccountLabel>(humans.map(subject=>[subject,{platform_user_id:subject,status:'unavailable',username:null}])));
  const markup=renderToStaticMarkup(<AgentDetailContent detail={namedDetail} view={view}/>);
  const ids=view==='overview'?[humans[0]]:view==='capabilities'?[humans[1]]:[humans[1],humans[2]];
  expect(markup.match(/账号不可用/g)).toHaveLength(ids.length);for(const subject of ids)expect(markup).toContain(subject);
  expect(reads.labels).toHaveBeenCalledExactlyOnceWith(ids,true);expect(markup).not.toContain('Synthetic account');
});
it.each(['revision','configuration'])('does not query a historical freezing actor when the current %s differs',change=>{
  const draft=change==='revision'?{...namedDetail.draft,revision:3}:{...namedDetail.draft,configuration:{...configuration,instruction:'Changed saved instruction'}};
  const markup=renderToStaticMarkup(<AgentDetailContent detail={{...namedDetail,draft}} view="capabilities"/>);
  expect(reads.labels).toHaveBeenCalledExactlyOnceWith([],false);expect(markup).toContain("尚无当前草稿的冻结快照，请先核对装配。");
  expect(markup).not.toContain('capability-r9');expect(markup).not.toContain(humans[1]);expect(markup).not.toContain(humans[2]);
});

it('renders overview from saved metadata in the formal three-region structure',()=>{
  const markup=renderToStaticMarkup(<AgentDetailContent detail={detail} view="overview"/>);
  for(const text of ['formal-overview','API Agent name','API purpose','Saved instructions','policy-r3','智能体定义','知识与模型','发布与运行','已冻结智能体版本','查看知识引用','运行状态请进入测试环境查看'])expect(markup).toContain(text);
  expect(markup).toContain('href="/agents/'+id+'/builder"');expect(markup).toContain('href="/agents/'+id+'/testing?revision=2"');
  expect(markup).not.toContain('<input');expect(markup).not.toContain('<textarea');
});
it('renders actual current capability provenance without inventing permission results',()=>{
  const markup=renderToStaticMarkup(<AgentDetailContent detail={detail} view="capabilities"/>);
  for(const text of [publication,'capability-r9',resource,versionId,'要求角色','执行时按当前授权核查','运行时核查；未作许可判定'])expect(markup).toContain(text);expect(markup).not.toContain('查看业务角色');
  expect(markup).not.toContain('示例结果');expect(markup).not.toContain('当前拒绝示例');
});
it('does not label historical capability provenance as the current draft',()=>{
  const changed={...detail,draft:{...detail.draft,revision:3}},markup=renderToStaticMarkup(<AgentDetailContent detail={changed} view="capabilities"/>);
  expect(markup).toContain(publication);expect(markup).toContain("尚无当前草稿的冻结快照，请先核对装配。");expect(markup).not.toContain('capability-r9');
});
it('renders exact extra knowledge while keeping missing required details explicitly unknown',()=>{
  const markup=renderToStaticMarkup(<AgentDetailContent detail={detail} view="knowledge"/>);
  for(const text of ['业务必需知识','补充知识',resource,'knowledge-r2','暂无依赖明细与验证结果','查看智能体装配'])expect(markup).toContain(text);
  expect(markup).not.toContain('全部满足');expect(markup).not.toContain('新增知识需求');
});
it('renders each immutable version and a TEST link pinned to its actual version ID',()=>{
  const markup=renderToStaticMarkup(<AgentDetailContent detail={detail} view="versions"/>);
  expect(markup).toContain(versionId);expect(markup).toContain("已冻结");expect(markup).toContain('c'.repeat(64));expect(markup).toContain('href="/agents/'+id+'/testing?version='+versionId+'"');
  expect(markup).not.toContain('部署成功');expect(markup).not.toContain('启用智能体');
});
it('shows explicit empty states without fabricating resources or runtime status',()=>{
  const empty={draft:{...detail.draft,configuration:{...configuration,publication_ids:[],extra_knowledge:[]}},versions:[]};
  for(const [view,text] of [['capabilities','草稿尚未选择发布能力'],['knowledge','草稿尚未选择补充知识'],['versions','尚无已冻结智能体版本']] as const)expect(renderToStaticMarkup(<AgentDetailContent detail={empty} view={view}/>)).toContain(text);
});
it('keys the entire read session by Agent ID, view and token generation',()=>{
  const first=RealAgentDetail({id,view:'overview'});
  expect(RealAgentDetail({id:owner,view:'overview'}).key).not.toBe(first.key);
  expect(RealAgentDetail({id,view:'knowledge'}).key).not.toBe(first.key);
  accessToken.recheck();expect(RealAgentDetail({id,view:'overview'}).key).not.toBe(first.key);
});
it.each([{loading:true,error:undefined},{loading:false,error:'无权读取此 Agent（403）'}])('hides retained data during loading or failure %o',state=>{
  reads.state={...state,data:detail,reload:vi.fn()};const markup=renderToStaticMarkup(<RealAgentDetail id={id}/>);
  expect(markup).not.toContain('API Agent name');expect(markup).not.toContain(publication);
  if(state.error)expect(markup).toContain(state.error);
  expect(reads.labels).not.toHaveBeenCalled();
});
it('rejects an unsupported view before mounting a read session',()=>{
  const markup=renderToStaticMarkup(<RealAgentDetail id={id} view="unknown"/>);
  expect(markup).toContain('此智能体详情页尚未提供');expect(markup).not.toContain('API Agent name');
  expect(reads.labels).not.toHaveBeenCalled();
});

it('renders channel intent in Chinese without altering raw channel arrays or arbitrary saved instructions',()=>{
  const configured={...detail,draft:{...detail.draft,configuration:{...configuration,channel_intent:['web','h5'] as ('web'|'h5')[],instruction:'Agent / Business / TEST 原始指令（虚构）'}}};
  const original=structuredClone(configured),markup=renderToStaticMarkup(<AgentDetailContent detail={configured} view="overview"/>);
  expect(markup).toContain('渠道意图：网页端 / 移动网页端');expect(markup).toContain('Agent / Business / TEST 原始指令（虚构）');
  expect(markup).toContain('进入测试环境');expect(markup).not.toContain('不表示渠道已启用');expect(configured).toEqual(original);
  expect(configured.draft.configuration.channel_intent).toEqual(['web','h5']);
});
it.each(['constructor','__proto__','toString','future-channel'])('preserves unknown channel display %s without inventing a supported channel',channel=>{
  const configured={...detail,draft:{...detail.draft,configuration:{...configuration,channel_intent:[channel] as ('web'|'h5')[]}}};
  const original=structuredClone(configured),markup=renderToStaticMarkup(<AgentDetailContent detail={configured} view="overview"/>);
  expect(markup).toContain('渠道意图：'+channel);expect(configured).toEqual(original);
});
