import {ModelPolicyExecution} from './ModelPolicyExecution';
import {useCallback,useState,useSyncExternalStore} from 'react';
import {accessToken} from '../data/access';
import {DataError} from '../data/contracts';
import {AgentAssemblyClient,type AgentResourceReference} from '../data/agent-assembly';
import {ModelGovernanceClient,policyLimitIssues,constraintReasonLabels,type MetadataRecord,type PolicyConfiguration} from '../data/model-governance';
import {ModelDefaultsClient,preferredModelDefault} from '../data/model-defaults';
import {platform} from '../data/service';
import {modelTasks} from '../data/system-admin';
import {modelDisplay,modelError} from '../data/model-display';
import {Alert,Button,Card,ErrorState,Field,Input,PageHeader,Select,Skeleton,Textarea} from '../ui/components';
import {Link} from '../ui/router';
import {AgentTabs} from './BusinessAgentShared';
import {useRuntimeRead} from './RuntimeInteraction';

const client=new ModelGovernanceClient(platform.http),agents=new AgentAssemblyClient(platform.http),modelDefaults=new ModelDefaultsClient(platform.http);
const limitFields=[['concurrency','模型并发上限'],['modeling_concurrency','建模并发上限'],['evaluation_concurrency','后台评估并发'],['requests_per_minute','每分钟请求数'],['tokens_per_minute','每分钟词元'],['timeout_seconds','请求超时（秒）'],['max_output_tokens','输出词元上限'],['context_tokens','上下文词元上限'],['retry_limit','重试次数上限'],['daily_tokens','每日词元上限']] as const;
const refValue=(ref:AgentResourceReference|null|undefined)=>ref?ref.resource_id+'@'+ref.version:'';
function ref(value:string):AgentResourceReference|null{if(!value)return null;const [resource_id,version]=value.split('@');return {resource_id,version};}
export function RealModelPolicy({agentId}:{agentId?:string}){
  const generation=useSyncExternalStore(accessToken.subscribe,accessToken.snapshot,accessToken.snapshot);
  return <PolicySession key={(agentId??'platform')+':'+generation} agentId={agentId} generation={generation}/>;
}
function PolicySession({agentId,generation}:{agentId?:string;generation:number}){
  const read=useCallback(async()=>({models:await client.models(),policies:await client.policies(),agent:agentId?await agents.get(agentId):undefined,defaults:await modelDefaults.defaults().catch(()=>undefined)}),[agentId]);
  const state=useRuntimeRead(read);
  const [pool,setPool]=useState<PolicyConfiguration['pool']>(agentId?'agent_runtime':'platform_ai'),[environment,setEnvironment]=useState<'TEST'|'PROD'>('TEST');
  const [draft,setDraft]=useState<PolicyConfiguration>(),[base,setBase]=useState<MetadataRecord<PolicyConfiguration>>();
  const [reason,setReason]=useState(''),[notice,setNotice]=useState(''),[error,setError]=useState(''),[busy,setBusy]=useState(false);
  const stored=state.data?.policies.find(row=>row.configuration.scope===(agentId?'agent':'platform')&&row.configuration.agent_id===(agentId??null)&&row.configuration.pool===pool&&row.configuration.environment===environment);
  const preferredFast=(()=>{if(!agentId||pool!=='agent_runtime')return undefined;const target=preferredModelDefault(state.data?.defaults,'agent_default',registryId=>{const row=state.data?.models.find(item=>item.id===registryId);return !!row&&!row.disabled&&row.configuration.environment===environment&&row.configuration.type==='Chat';});if(!target)return undefined;return state.data?.models.find(row=>row.id===target);})();
  const config=draft??stored?.configuration??{name:agentId?'智能体模型策略':'平台模型策略',scope:agentId?'agent':'platform',pool,environment,agent_id:agentId??null,parent_policy:null,bindings:preferredFast?{fast:{resource_id:preferredFast.id,version:String(preferredFast.revision)}}:{},limits:{},data_location:'cloud',cloud_fallback:false} satisfies PolicyConfiguration;
  const limitIssues=policyLimitIssues(config.limits);
  const change=(value:PolicyConfiguration)=>{if(!draft)setBase(stored);setDraft(value);};
  const current=()=>generation===accessToken.snapshot();
  const exact=stored?.id;
  const projectionRead=useCallback(()=>exact?client.projection(exact):Promise.resolve(undefined),[exact,stored?.revision]);
  const projection=useRuntimeRead(projectionRead);
  const historyRead=useCallback(()=>exact?client.history<PolicyConfiguration>('model-policies',exact):Promise.resolve([]),[exact,stored?.revision]);
  const history=useRuntimeRead(historyRead);
  const tasks=pool==='platform_ai'?modelTasks.map(([key,label])=>[key,label] as const):[['fast','快速模型'],['reasoning','推理模型'],['vision','视觉模型'],['reranker','重排模型'],['fallback','回退模型']] as const;
  async function save(){if(busy||limitIssues.length)return;setBusy(true);setError('');try{
    const saved=await client.save('model-policies',config,reason,draft?base:stored);
    if(!current())return;
    setDraft(undefined);setBase(undefined);setReason('');setNotice('策略修订已保存：'+saved.id+' / 修订 '+saved.revision+'；绑定后用于后续版本。');state.reload();
  }catch(e){if(current()){if(e instanceof DataError&&e.code==='permission'){setDraft(undefined);setBase(undefined);setReason('');setNotice(e.message);state.reload();}else setError(e instanceof DataError&&e.code==='conflict'?e.message+'；请核对当前修订、精确引用，以及父策略的上限和币种。':e instanceof Error?e.message:'保存失败；输入已保留');}}finally{if(current())setBusy(false);}}
  async function bind(){if(!agentId||!data?.agent||!stored||busy)return;setBusy(true);setError('');try{
    const saved=await agents.save(agentId,data.agent.revision,{...data.agent.configuration,model_policy:{resource_id:stored.id,version:String(stored.revision)}});
    if(!current())return;
    setNotice('已绑定到当前智能体装配：'+saved.configuration.model_policy?.resource_id+' / '+saved.configuration.model_policy?.version+'。已冻结版本不会改写。');state.reload();
  }catch(e){if(current())setError(e instanceof Error?e.message:'绑定未完成');}finally{if(current())setBusy(false);}}
  if(state.loading)return <Skeleton/>;
  if(state.error)return <ErrorState message={modelError(state.error)} onRetry={state.reload}/>;
  const data=state.data;if(!data)return null;
  return <><PageHeader title={agentId?(data.agent?.configuration.name??'智能体')+' · 模型策略':'平台模型策略'} description="管理模型策略草稿。" actions={<><Button variant="secondary" onClick={()=>{setDraft(undefined);setBase(undefined);setReason('');setError('');state.reload();}}>刷新</Button><Button busy={busy} disabled={!reason.trim()||limitIssues.length>0} onClick={()=>void save()}>{agentId?'保存策略':'保存平台策略'}</Button></>}/>
    {agentId&&<AgentTabs id={agentId} view="model-policy"/>}
    <Alert>保存后明确绑定到智能体草稿；已发布版本保留原引用。</Alert>{notice&&<Alert>{modelError(notice)}</Alert>}{error&&<Alert tone="red">{modelError(error)}；输入保持不变，请核对当前修订后再提交。</Alert>}
    <div className="detail-layout"><div className="stack"><Card title={agentId?'智能体模型路由':'平台任务模型'}>
      <div className="grid-2"><Field label="资源池"><Select disabled={!!agentId||!!draft} value={pool} onChange={e=>{setPool(e.target.value as PolicyConfiguration['pool']);setDraft(undefined);setBase(undefined);setError('');}}><option value="platform_ai">{modelDisplay('platform_ai')}</option><option value="agent_runtime">{modelDisplay('agent_runtime')}</option></Select></Field><Field label="运行环境"><Select disabled={!!draft} value={environment} onChange={e=>{setEnvironment(e.target.value as 'TEST'|'PROD');setError('');}}><option value="TEST">{modelDisplay('TEST')}</option><option value="PROD">{modelDisplay('PROD')}</option></Select></Field></div>
      {agentId&&<Field label="精确平台父策略" required><Select value={refValue(config.parent_policy)} onChange={e=>change({...config,parent_policy:ref(e.target.value)})}><option value="">请选择同环境智能体运行资源池父策略</option>{data.policies.filter(row=>row.configuration.scope==='platform'&&row.configuration.pool==='agent_runtime'&&row.configuration.environment===environment).map(row=><option key={row.id} value={row.id+'@'+row.revision}>{row.configuration.name} · 修订 {row.revision}</option>)}{config.parent_policy&&!data.policies.some(row=>row.id===config.parent_policy?.resource_id&&String(row.revision)===config.parent_policy.version)&&<option value={refValue(config.parent_policy)}>固定引用 {refValue(config.parent_policy)}</option>}</Select></Field>}
      <div className="form-layout">{tasks.map(([key,label])=><Field key={key} label={label}><Select value={refValue(config.bindings[key])} onChange={e=>{const bindings={...config.bindings},value=ref(e.target.value);if(value)bindings[key]=value;else delete bindings[key];change({...config,bindings});}}><option value="">未配置</option>{data.models.filter(row=>row.configuration.environment===environment).map(row=><option disabled={row.disabled} key={row.id} value={row.id+'@'+row.revision}>{row.configuration.name} · 修订 {row.revision} · {row.disabled?'已停用':'已配置'}</option>)}{config.bindings[key]&&!data.models.some(row=>row.id===config.bindings[key].resource_id&&String(row.revision)===config.bindings[key].version)&&<option value={refValue(config.bindings[key])}>固定引用 {refValue(config.bindings[key])}</option>}</Select></Field>)}</div>
    </Card><Card title="并发、预算与任务策略"><Alert>留空继承父策略；金额可设为 0。已装配路径按选定修订检查并发与预算。</Alert>{limitIssues.map(issue=><Alert key={issue} tone="red">{issue}</Alert>)}<div className="grid-2">{limitFields.filter(([key])=>pool==='platform_ai'||!['modeling_concurrency','evaluation_concurrency'].includes(key)).map(([key,label])=><Field key={key} label={label}><Input type="number" step={1} min={key==='retry_limit'?0:1} value={config.limits[key]??''} onChange={e=>change({...config,limits:{...config.limits,[key]:e.target.value===''?null:Number(e.target.value)}})}/></Field>)}
      {(['daily_money','monthly_money'] as const).map(key=><Field key={key} label={key==='daily_money'?'每日金额预算':'每月金额预算'} hint="填写币种。"><div className="grid-2"><Input aria-label={(key==='daily_money'?'每日金额预算':'每月金额预算')+' 金额'} placeholder="金额" value={config.limits[key]?.amount??''} onChange={e=>change({...config,limits:{...config.limits,[key]:e.target.value?{amount:e.target.value,currency:config.limits[key]?.currency??''}:null}})}/><Input aria-label={(key==='daily_money'?'每日金额预算':'每月金额预算')+' 币种'} placeholder="币种，如 CNY" maxLength={3} value={config.limits[key]?.currency??''} onChange={e=>change({...config,limits:{...config.limits,[key]:{amount:config.limits[key]?.amount??'',currency:e.target.value.toUpperCase()}}})}/></div></Field>)}
      <Field label="数据位置"><Select value={config.data_location} onChange={e=>change({...config,data_location:e.target.value as PolicyConfiguration['data_location']})}><option value="cloud">允许云端（仍受数据外发策略约束）</option><option value="local">仅本地</option></Select></Field><Field label="云端回退"><Select value={String(config.cloud_fallback)} onChange={e=>change({...config,cloud_fallback:e.target.value==='true'})}><option value="false">禁止</option><option value="true">允许（须符合父策略）</option></Select></Field>
      </div><Field label="修订说明" required><Textarea value={reason} onChange={e=>setReason(e.target.value)}/></Field></Card></div>
    <aside className="stack">{stored&&<ModelPolicyExecution key={stored.id+':'+stored.revision} identity={stored.id} revision={stored.revision}/>}<Card title="生效与继承"><p>平台 → 智能体 → 部署 / 渠道</p><p>子级仅可收紧父级上限。</p>{agentId&&<p>智能体当前装配引用：{refValue(data.agent?.configuration.model_policy)||'尚未绑定'}。保存草稿不会改装配；绑定只会写入当前草稿。</p>}{projection.loading?<Skeleton/>:projection.error?<ErrorState message={modelError(projection.error)} onRetry={projection.reload}/>:projection.data?<><p>配置完整性检查</p><p>仅检查已保存修订 {projection.data.revision}。{draft?'有未保存的修改。':''}</p>{projection.data.reasons.filter(reason=>!['draft_not_effective','models_unverified','credentials_unresolved'].includes(reason)).map(reason=><p key={reason}>{Object.prototype.hasOwnProperty.call(constraintReasonLabels,reason)?constraintReasonLabels[reason]:'尚未满足的配置条件（错误码：'+reason+'）'}</p>)}<p>固定父策略：{refValue(projection.data.parent_policy)||'平台根策略'}</p>{Object.entries(projection.data.limits).filter(([,v])=>v!==null).map(([key,value])=><p key={key}>{limitFields.find(([name])=>name===key)?.[1]??(key==='daily_money'?'每日金额预算':key==='monthly_money'?'每月金额预算':key)}：{typeof value==='object'?value.amount+' '+value.currency:String(value)}</p>)}</>:null}{agentId&&<Button variant="secondary" disabled={!stored||!!draft||busy} onClick={()=>void bind()}>绑定到当前智能体装配</Button>}<Button variant="secondary" disabled={!stored||!!draft||busy} onClick={projection.reload}>检查已保存配置</Button></Card>
    <Card title="修订历史">{history.error?<ErrorState message={modelError(history.error)} onRetry={history.reload}/>:history.data?.map(row=><p key={row.selected_revision}>修订 {row.selected_revision} · {row.reason}</p>)}</Card><Link href="/settings/models">返回模型配置</Link></aside></div>
  </>;
}
