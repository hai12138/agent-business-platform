import {platformId,type AccessSession} from './access';
import type {AgentAssemblyClient,AgentDraft,FrozenAgentVersion} from './agent-assembly';
import {DataError,HttpResponseError} from './contracts';

export const agentDetailViews=['overview','capabilities','knowledge','versions'] as const;
export type AgentDetailView=typeof agentDetailViews[number];
export function isAgentDetailView(view:string):view is AgentDetailView{return (agentDetailViews as readonly string[]).includes(view);}
export interface AgentDetail {draft:AgentDraft;versions:FrozenAgentVersion[]}

/** Read only through the existing Human identity and S5 public assembly boundaries. */
export class RealAgentDetailReader {
  constructor(private readonly assembly:Pick<AgentAssemblyClient,'get'|'versions'>,private readonly session:()=>Promise<AccessSession>,private readonly generation:()=>number){}
  async load(id:string,expectedGeneration:number):Promise<AgentDetail>{
    platformId(id);
    const current=()=>{if(this.generation()!==expectedGeneration)throw new DataError('permission','会话已变化，请重新读取 Agent');};
    current();
    const identity=await this.session();current();
    if(identity.subject_type!=='human')throw new DataError('permission','Agent 详情需要当前已验证 Human 会话');
    const [draft,versions]=await Promise.all([this.assembly.get(id),this.assembly.versions(id)]);current();
    if(draft.id!==id||versions.some(version=>version.agent_id!==id)||new Set(versions.map(version=>version.id)).size!==versions.length)throw new DataError('validation','Agent 详情响应不匹配，请重新读取');
    if(versions.some(version=>version.revision>draft.revision))throw new DataError('conflict','Agent 草稿读取期间已变化，请重新读取');
    return {draft,versions:[...versions].sort((a,b)=>b.revision-a.revision)};
  }
}

/** Only an exact frozen copy of the current revision can supply its assembled provenance. */
export function currentAgentSnapshot({draft,versions}:AgentDetail):FrozenAgentVersion|undefined{
  return versions.find(version=>version.agent_id===draft.id&&version.revision===draft.revision&&JSON.stringify(version.configuration)===JSON.stringify(draft.configuration));
}
export function agentDetailError(reason:unknown):string{
  if(reason instanceof HttpResponseError){
    if(reason.status===401)return '登录会话已过期，请重新登录后读取 Agent。';
    if(reason.status===403)return '无权读取此 Agent（403）。需要该 Agent 的 TEST agent_definition/read 权限；不会自动授予。';
    if(reason.status===503)return 'Agent 详情服务尚未启用或暂不可用，请稍后重新读取。';
  }
  if(reason instanceof DataError){
    if(reason.code==='permission')return '当前 Human 会话或 Agent 读取权限未通过校验；请确认登录及该 Agent 的 TEST agent_definition/read 权限。';
    if(reason.code==='not_found')return '未找到此 Agent，请返回 Agent 中心核对。';
    if(reason.code==='conflict')return 'Agent 草稿与版本读取期间已变化，请重新读取。';
    if(reason.code==='network')return 'Agent 详情读取失败；请检查连接后重试。';
  }
  return 'Agent 详情读取失败或响应无效；请重新读取。';
}
