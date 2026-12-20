import { formatDateTime } from '../ui/datetime';
import { displayAgentChannel } from './agent-display';
import {useCallback,useSyncExternalStore} from 'react';
import {access,accessToken} from '../data/access';
import {accountName,type AccountLabel} from '../data/account-labels';
import {AgentAssemblyClient,type AgentResourceReference,type FrozenAgentVersion} from '../data/agent-assembly';
import {agentDetailError,currentAgentSnapshot,isAgentDetailView,RealAgentDetailReader,type AgentDetail,type AgentDetailView} from '../data/real-agent-detail';
import {platform} from '../data/service';
import {Alert,Card,Empty,ErrorState,PageHeader,Skeleton,Table} from '../ui/components';
import {Link} from '../ui/router';
import {useAccountLabels} from '../ui/use-account-labels';
import {AgentTabs} from './BusinessAgentShared';
import {useRuntimeRead} from './RuntimeInteraction';
import './business-agent.css';

const reader=new RealAgentDetailReader(new AgentAssemblyClient(platform.http),()=>access.session(),accessToken.snapshot);
export function RealAgentDetail({id,view='overview'}:{id:string;view?:string}){
  const generation=useSyncExternalStore(accessToken.subscribe,accessToken.snapshot,accessToken.snapshot);
  if(!isAgentDetailView(view))return <ErrorState message="此智能体详情页尚未提供，请返回智能体中心。"/>;
  return <AgentDetailSession key={id+':'+view+':'+generation} id={id} view={view} generation={generation}/>;
}
function AgentDetailSession({id,view,generation}:{id:string;view:AgentDetailView;generation:number}){
  const read=useCallback(async()=>{
    try{return await reader.load(id,generation);}catch(reason){throw new Error(agentDetailError(reason),{cause:reason});}
  },[id,generation]);
  const state=useRuntimeRead(read);
  if(state.loading)return <><PageHeader title="智能体详情" description="正在验证当前身份并读取智能体。"/><Skeleton/></>;
  if(state.error||!state.data)return <><PageHeader title="智能体详情" actions={<Link className="button button-secondary" href="/agents">返回智能体中心</Link>}/><ErrorState message={state.error??'智能体详情不可用'} onRetry={state.reload}/></>;
  return <AgentDetailContent detail={state.data} view={view}/>;
}
function ExactReference({reference}:{reference:AgentResourceReference|null}){return reference?<span>{reference.resource_id} / {reference.version}</span>:<span>尚未配置</span>;}
function VersionProvenance({version,labels}:{version:FrozenAgentVersion;labels:ReadonlyMap<string,AccountLabel>}){
  return <details><summary>查看精确依赖快照</summary><div className="stack spaced">
    <p>完整性摘要：<code>{version.integrity_hash}</code></p><p>模型策略：<ExactReference reference={version.configuration.model_policy}/></p>
    <p>补充知识：{version.configuration.extra_knowledge.length} 项</p>{version.configuration.extra_knowledge.map(reference=><p key={reference.resource_id+':'+reference.version}><ExactReference reference={reference}/></p>)}
    {version.capabilities.map(capability=><Card key={capability.publication_id} title={'能力 '+capability.capability_id}>
      <p>能力版本：{capability.capability_version}</p><p>发布 ID：{capability.publication_id}</p><p>候选 ID：{capability.candidate_id}</p>
      <p>来源业务：{capability.business_id} / {capability.business_version_id}</p><p>业务摘要：<code>{capability.business_hash}</code></p><p>发布摘要：<code>{capability.digest}</code></p>
    </Card>)}
    <p>冻结人：<strong>{accountName(version.actor_id,labels)}</strong> <small>{version.actor_id}</small> · 冻结时间：{formatDateTime(version.frozen_at)}</p>
  </div></details>;
}

/** Read-only formal regions. No inferred roles, provider readiness or runtime availability. */
export function AgentDetailContent({detail,view}:{detail:AgentDetail;view:AgentDetailView}){
  const {draft,versions}=detail,configuration=draft.configuration,snapshot=currentAgentSnapshot(detail);
  const humanIds=view==='overview'?[draft.created_by]:view==='capabilities'?(snapshot?[snapshot.actor_id]:[]):view==='versions'?versions.map(version=>version.actor_id):[];
  const labels=useAccountLabels(humanIds,humanIds.length>0);
  const base='/agents/'+draft.id,test='/agents/'+draft.id+'/testing?revision='+draft.revision;
  return <div className="formal-workspace">
    <PageHeader title={view==='capabilities'?'业务权限矩阵':configuration.name} description="查看装配与冻结版本。" actions={<><Link className="button button-secondary" href={test}>进入测试</Link><Link className="button button-primary" href={base+'/builder'}>编辑智能体装配</Link></>}/>
    <AgentTabs id={draft.id} view={view}/>
    <Alert title={configuration.name+' · 草稿修订 '+draft.revision}>{configuration.publication_ids.length} 个已发布业务能力引用 · {configuration.data_qa_models?.length ?? 0} 个问数模型 · {configuration.data_spaces?.length ?? 0} 个资料库 · {versions.length} 个已冻结智能体版本</Alert>
    {view==='overview'?<div className="formal-overview">
      <Card title="智能体定义"><p>{configuration.description||'尚未填写用途说明'}</p><p>智能体 ID：{draft.id}</p><p>当前草稿修订：{draft.revision}</p><p>创建人：<strong>{accountName(draft.created_by,labels)}</strong> <small>{draft.created_by}</small></p><p>更新：{formatDateTime(draft.updated_at)}</p>
        <h3 className="spaced">交互与路由</h3><p>渠道意图：{configuration.channel_intent.length?configuration.channel_intent.map(displayAgentChannel).join(' / '):'尚未配置'}</p>
        <h3 className="spaced">交互指令</h3><p style={{whiteSpace:'pre-wrap'}}>{configuration.instruction||'尚未填写'}</p>
      </Card>
      <Card title="知识与模型"><p>模型策略：<ExactReference reference={configuration.model_policy}/></p><p>补充知识精确引用：{configuration.extra_knowledge.length} 项</p><p>暂无业务必需知识明细。</p><div className="actions spaced"><Link className="button button-secondary" href={base+'/knowledge'}>查看知识引用</Link><Link className="button button-secondary" href={base+'/model-policy'}>查看模型策略</Link></div></Card>
      <Card title="发布与运行"><p>当前草稿{snapshot?'已有精确冻结快照':'尚无精确冻结快照'}。</p><p>运行状态请进入测试查看。</p><p>版本切换不迁移已有实例或撤销已执行动作。</p><Link className="button button-secondary" href={base+'/versions'}>查看冻结版本</Link></Card>
    </div>:view==='capabilities'?<div className="detail-layout">
      <Card title={configuration.name+' · 权限矩阵'}>

        <Table caption="智能体能力引用与权限边界" rows={configuration.publication_ids} rowKey={id=>id} columns={[
          {key:'publication',title:'发布项',render:id=>id},
          {key:'capability',title:'业务能力 / 版本',render:id=>{const cap=snapshot?.capabilities.find(item=>item.publication_id===id);return cap?cap.capability_id+' / '+cap.capability_version:'当前修订尚无精确冻结来源';}},
          {key:'role',title:'要求角色',render:()=> '由源业务定义，详情未返回'},
          {key:'scope',title:'数据范围',render:()=> '执行时按当前授权核查'},
          {key:'condition',title:'条件 / 结果',render:()=> '运行时核查；未作许可判定'},
        ]}/>
        {!configuration.publication_ids.length&&!configuration.data_qa_models?.length&&<Empty title="草稿尚未选择发布能力"/>}
        <Link className="button button-secondary spaced" href={base+'/builder'}>返回智能体装配</Link>
      </Card>
      <Card title="权限与来源证据">
        {snapshot?<VersionProvenance version={snapshot} labels={labels}/>:<Alert tone="amber">尚无当前草稿的冻结快照，请先核对装配。</Alert>}
        <div className="actions spaced"><Link className="button button-secondary" href={test}>进入权限测试</Link></div>
      </Card>
    </div>:view==='knowledge'?<div className="detail-layout">
      <Card title="业务必需知识"><p>由源业务管理，不可在此修改。</p><Alert tone="amber">暂无依赖明细与验证结果。</Alert><Link className="button button-secondary" href={base+'/builder'}>查看智能体装配</Link></Card>
      <Card title="补充知识"><Table caption="补充知识精确引用" rows={configuration.extra_knowledge} rowKey={reference=>reference.resource_id+':'+reference.version} columns={[{key:'id',title:'知识资产 ID',render:reference=>reference.resource_id},{key:'version',title:'精确版本',render:reference=>reference.version}]}/>{!configuration.extra_knowledge.length&&<Empty title="草稿尚未选择补充知识"/>}</Card>
    </div>:<Card title="已冻结智能体版本"><p>冻结版本保留当时的装配与依赖。</p>
      <Table caption="智能体冻结版本" rows={versions} rowKey={version=>version.id} columns={[
        {key:'version',title:'智能体版本 ID',render:version=>version.id},{key:'revision',title:'源草稿修订',render:version=>version.revision},{key:'time',title:'冻结时间',render:version=>formatDateTime(version.frozen_at)},
        {key:'capabilities',title:'能力数',render:version=>version.capabilities.length},{key:'state',title:'状态',render:()=> '已冻结'},
        {key:'provenance',title:'精确依赖',render:version=><VersionProvenance version={version} labels={labels}/>},
        {key:'test',title:'测试入口',render:version=><Link href={'/agents/'+draft.id+'/testing?version='+version.id}>进入此版本测试</Link>},
      ]}/><p className="muted spaced"><Link href={'/releases/versions?agent='+draft.id}>版本对比</Link></p>{!versions.length&&<Empty title="尚无已冻结智能体版本" description="请先完成装配并冻结版本。"/>}
    </Card>}
  </div>;
}
