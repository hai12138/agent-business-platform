import {describe,expect,it,vi} from 'vitest';
import {AgentAssemblyClient,type AgentDraft,type FrozenAgentVersion} from './agent-assembly';
import type {AccessSession} from './access';
import {DataError,HttpResponseError} from './contracts';
import {agentDetailError,currentAgentSnapshot,RealAgentDetailReader} from './real-agent-detail';

const id='a7700000-0000-4000-8000-000000000001',versionId='a7700000-0000-4000-8000-000000000002',owner='a7700000-0000-4000-8000-000000000003';
const configuration={name:'Real contract agent',description:'Saved purpose',instruction:'Saved instruction',model_policy:null,publication_ids:[],extra_knowledge:[],channel_intent:['web' as const],router:{mode:'authorized_intent' as const,ambiguous:'clarify' as const,no_match:'clarify' as const}};
const draft:AgentDraft={id,revision:2,configuration,created_by:owner,created_at:'2026-10-09T00:00:00Z',updated_at:'2026-10-09T00:01:00Z'};
const version:FrozenAgentVersion={id:versionId,agent_id:id,revision:1,configuration,capabilities:[],integrity_hash:'a'.repeat(64),actor_id:owner,trace_id:owner,frozen_at:'2026-10-09T00:00:00Z'};
const human:AccessSession={subject_id:owner,subject_type:'human',policy_version:1};
function deferred<T>(){let resolve!:(value:T)=>void;const promise=new Promise<T>(done=>{resolve=done;});return {promise,resolve};}
function fixture(){const source={get:vi.fn().mockResolvedValue(draft),versions:vi.fn().mockResolvedValue([version])},session=vi.fn().mockResolvedValue(human),generation={value:3};return {source,session,generation,reader:new RealAgentDetailReader(source,session,()=>generation.value)};}

describe('real Agent detail identity and read boundary',()=>{
  it('waits for a verified Human and uses only exact existing GET contracts',async()=>{
    const pending=deferred<AccessSession>(),session=vi.fn(()=>pending.promise),request=vi.fn(async(path:string)=>path.endsWith('/versions')?[version]:draft);
    const reader=new RealAgentDetailReader(new AgentAssemblyClient({request}),session,()=>3),result=reader.load(id,3);
    expect(request).not.toHaveBeenCalled();pending.resolve(human);
    expect(await result).toEqual({draft,versions:[version]});
    expect(request.mock.calls).toEqual([['/agents/'+id],['/agents/'+id+'/versions']]);
  });
  it.each(['service','missing','stale'] as const)('denies %s identity before reading Agent data',async kind=>{
    const f=fixture();if(kind==='service')f.session.mockResolvedValue({...human,subject_type:'service'});
    if(kind==='missing')f.session.mockRejectedValue(new DataError('permission','expired'));
    if(kind==='stale')f.generation.value=4;
    await expect(f.reader.load(id,3)).rejects.toMatchObject({code:'permission',message:kind==='missing'?'expired':kind==='service'?'智能体详情需要当前已验证的人员会话':'会话已变化，请重新读取智能体'});expect(f.source.get).not.toHaveBeenCalled();expect(f.source.versions).not.toHaveBeenCalled();
  });
  it('stops an old session result before it can start Agent reads for a replacement identity',async()=>{
    const f=fixture(),pending=deferred<AccessSession>();f.session.mockReturnValue(pending.promise);
    const result=f.reader.load(id,3);f.generation.value=4;pending.resolve(human);
    await expect(result).rejects.toMatchObject({code:'permission',message:'会话已变化，请重新读取智能体'});expect(f.source.get).not.toHaveBeenCalled();
  });
  it('discards late detail reads after the token generation changes',async()=>{
    const f=fixture(),pending=deferred<AgentDraft>();f.source.get.mockReturnValue(pending.promise);
    const result=f.reader.load(id,3);await Promise.resolve();expect(f.source.get).toHaveBeenCalledOnce();f.generation.value=4;pending.resolve(draft);
    await expect(result).rejects.toMatchObject({code:'permission',message:'会话已变化，请重新读取智能体'});
  });
  it.each(['get','versions'] as const)('fails explicitly on a denied %s without returning a partial or preview result',async method=>{
    const f=fixture();f.source[method].mockRejectedValue(new HttpResponseError(403,'permission','sensitive detail'));
    await expect(f.reader.load(id,3)).rejects.toMatchObject({status:403});
    expect(f.source.get).toHaveBeenCalledOnce();expect(f.source.versions).toHaveBeenCalledOnce();
  });
  it.each(['wrong draft','wrong Agent version','duplicate version','newer version'] as const)('rejects inconsistent %s responses',async kind=>{
    const f=fixture();if(kind==='wrong draft')f.source.get.mockResolvedValue({...draft,id:owner});
    if(kind==='wrong Agent version')f.source.versions.mockResolvedValue([{...version,agent_id:owner}]);
    if(kind==='duplicate version')f.source.versions.mockResolvedValue([version,version]);
    if(kind==='newer version')f.source.versions.mockResolvedValue([{...version,revision:3}]);
    await expect(f.reader.load(id,3)).rejects.toMatchObject({code:kind==='newer version'?'conflict':'validation',message:kind==='newer version'?'智能体草稿读取期间已变化，请重新读取':'智能体详情响应不匹配，请重新读取'});
  });
  it('rejects preview or malformed IDs without issuing a request',async()=>{
    const f=fixture();await expect(f.reader.load('agent-preview',3)).rejects.toMatchObject({code:'validation'});expect(f.session).not.toHaveBeenCalled();
  });
  it('retains immutable versions separately and never uses an old or changed snapshot as current provenance',()=>{
    expect(currentAgentSnapshot({draft,versions:[version]})).toBeUndefined();
    expect(currentAgentSnapshot({draft,versions:[{...version,revision:2,configuration:{...configuration,name:'Different'}}]})).toBeUndefined();
    const exact={...version,revision:2};expect(currentAgentSnapshot({draft,versions:[exact]})).toBe(exact);
  });
  it.each([
    [new HttpResponseError(403,'permission','private error'),'无权读取此智能体（错误码：403）。需要该智能体的测试环境读取权限（权限标识：agent_definition/read）；不会自动授予。'],
    [new HttpResponseError(401,'permission','private error'),'登录会话已过期，请重新登录后读取智能体。'],
    [new HttpResponseError(503,'unsupported','private error'),'智能体详情服务尚未启用或暂不可用，请稍后重新读取。'],
    [new DataError('permission','private error'),'当前人员会话或智能体读取权限未通过校验；请确认登录及该智能体的测试环境读取权限（权限标识：agent_definition/read）。'],
    [new DataError('not_found','private error'),'未找到此智能体，请返回智能体中心核对。'],
    [new DataError('conflict','private error'),'智能体草稿与版本读取期间已变化，请重新读取。'],
    [new DataError('network','private error'),'智能体详情读取失败；请检查连接后重试。'],
    [new Error('private error'),'智能体详情读取失败或响应无效；请重新读取。'],
  ] as const)('never reflects raw errors %s', (error,message)=>{
    const original={message:error.message,...error instanceof DataError?{code:error.code}:{},...error instanceof HttpResponseError?{status:error.status}:{}};
    expect(agentDetailError(error)).not.toContain('private error');
    expect(agentDetailError(error)).toBe(message);
    expect(error).toMatchObject(original);
  });
});
