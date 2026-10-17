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
    const current=()=>{if(this.generation()!==expectedGeneration)throw new DataError('permission','会话已变化，请重新读取智能体');};
    current();
    const identity=await this.session();current();
    if(identity.subject_type!=='human')throw new DataError('permission','智能体详情需要当前已验证的人员会话');
    const [draft,versions]=await Promise.all([this.assembly.get(id),this.assembly.versions(id)]);current();
    if(draft.id!==id||versions.some(version=>version.agent_id!==id)||new Set(versions.map(version=>version.id)).size!==versions.length)throw new DataError('validation','智能体详情响应不匹配，请重新读取');
    if(versions.some(version=>version.revision>draft.revision))throw new DataError('conflict','智能体草稿读取期间已变化，请重新读取');
    return {draft,versions:[...versions].sort((a,b)=>b.revision-a.revision)};
  }
}

/** Only an exact frozen copy of the current revision can supply its assembled provenance. */
export function currentAgentSnapshot({draft,versions}:AgentDetail):FrozenAgentVersion|undefined{
  return versions.find(version=>version.agent_id===draft.id&&version.revision===draft.revision&&JSON.stringify(version.configuration)===JSON.stringify(draft.configuration));
}
export function agentDetailError(reason:unknown):string{
  if(reason instanceof HttpResponseError){
    if(reason.status===401)return '登录会话已过期，请重新登录后读取智能体。';
    if(reason.status===403)return '无权读取此智能体（错误码：403）。需要该智能体的测试环境读取权限（权限标识：agent_definition/read）；不会自动授予。';
    if(reason.status===503)return '智能体详情服务尚未启用或暂不可用，请稍后重新读取。';
  }
  if(reason instanceof DataError){
    if(reason.code==='permission')return '当前人员会话或智能体读取权限未通过校验；请确认登录及该智能体的测试环境读取权限（权限标识：agent_definition/read）。';
    if(reason.code==='not_found')return '未找到此智能体，请返回智能体中心核对。';
    if(reason.code==='conflict')return '智能体草稿与版本读取期间已变化，请重新读取。';
    if(reason.code==='network')return '智能体详情读取失败；请检查连接后重试。';
  }
  return '智能体详情读取失败或响应无效；请重新读取。';
}
