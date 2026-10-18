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
    <p>冻结人：<strong>{accountName(version.actor_id,labels)}</strong> <small>{version.actor_id}</small> · 冻结时间：{version.frozen_at}</p>
  </div></details>;
}

/** Read-only formal regions. No inferred roles, provider readiness or runtime availability. */
export function AgentDetailContent({detail,view}:{detail:AgentDetail;view:AgentDetailView}){
  const {draft,versions}=detail,configuration=draft.configuration,snapshot=currentAgentSnapshot(detail);
  const humanIds=view==='overview'?[draft.created_by]:view==='capabilities'?(snapshot?[snapshot.actor_id]:[]):view==='versions'?versions.map(version=>version.actor_id):[];
  const labels=useAccountLabels(humanIds,humanIds.length>0);
  const base='/agents/'+draft.id,test='/testing?agent='+draft.id+'&revision='+draft.revision;
  return <div className="formal-workspace">
    <PageHeader title={view==='capabilities'?'业务权限矩阵':configuration.name} description="查看当前草稿与精确冻结版本；运行权限和可用性独立核查。" actions={<><Link className="button button-secondary" href={test}>进入测试环境</Link><Link className="button button-primary" href={base+'/builder'}>编辑智能体装配</Link></>}/>
    <AgentTabs id={draft.id} view={view}/>
    <Alert title={configuration.name+' · 草稿修订 '+draft.revision}>{configuration.publication_ids.length} 个已发布业务能力引用 · {versions.length} 个已冻结智能体版本。冻结不等于已发布、运行可用或生产环境就绪。</Alert>
    {view==='overview'?<div className="formal-overview">
      <Card title="智能体定义"><p>{configuration.description||'尚未填写用途说明'}</p><p>智能体 ID：{draft.id}</p><p>当前草稿修订：{draft.revision}</p><p>创建人：<strong>{accountName(draft.created_by,labels)}</strong> <small>{draft.created_by}</small></p><p>更新：{draft.updated_at}</p>
        <h3 className="spaced">交互与路由</h3><p>渠道意图：{configuration.channel_intent.length?configuration.channel_intent.map(displayAgentChannel).join(' / '):'尚未配置'}；意图不表示渠道已启用。</p><p>仅对当前获授权候选进行意图路由；歧义与无匹配均需澄清。</p>
        <h3 className="spaced">交互指令</h3><p style={{whiteSpace:'pre-wrap'}}>{configuration.instruction||'尚未填写'}</p>
      </Card>
      <Card title="知识与模型"><p>模型策略：<ExactReference reference={configuration.model_policy}/></p><p>补充知识精确引用：{configuration.extra_knowledge.length} 项</p><p>业务必需知识由源业务管理，本详情接口未返回其依赖明细。</p><p>绑定引用不授予访问权限，也不证明模型或知识资源可用。</p><div className="actions spaced"><Link className="button button-secondary" href={base+'/knowledge'}>查看知识引用</Link><Link className="button button-secondary" href={base+'/model-policy'}>查看模型策略</Link></div></Card>
      <Card title="发布与运行"><p>当前草稿{snapshot?'已有精确冻结快照':'尚无精确冻结快照'}。</p><p>此处未读取测试环境可用性、部署或生产发布状态；不能由冻结数量推断正在服务。</p><p>测试与运行仍需精确版本、入口策略、当前用户权限及业务状态共同校验。</p><p>修改草稿不重写旧版本；版本切换不迁移现有业务实例或撤销历史业务动作。</p><Link className="button button-secondary" href={base+'/versions'}>查看冻结版本</Link></Card>
    </div>:view==='capabilities'?<div className="detail-layout">
      <Card title={configuration.name+' · 权限矩阵'}><Alert>有效能力 = 智能体版本能力集合 ∩ 渠道策略 ∩ 用户权限 ∩ 业务 / 任务状态</Alert>
        <p className="muted spaced">当前草稿的发布项引用如下；角色、数据范围与实时许可结果不在装配详情契约中，不能据此判定允许。</p>
        <Table caption="智能体能力引用与权限边界" rows={configuration.publication_ids} rowKey={id=>id} columns={[
          {key:'publication',title:'发布项',render:id=>id},
          {key:'capability',title:'业务能力 / 版本',render:id=>{const cap=snapshot?.capabilities.find(item=>item.publication_id===id);return cap?cap.capability_id+' / '+cap.capability_version:'当前修订尚无精确冻结来源';}},
          {key:'role',title:'要求角色',render:()=> '由源业务定义，详情未返回'},
          {key:'scope',title:'数据范围',render:()=> '执行时按当前授权核查'},
          {key:'condition',title:'条件 / 结果',render:()=> '运行时核查；未作许可判定'},
        ]}/>
        {!configuration.publication_ids.length&&<Empty title="草稿尚未选择发布能力"/>}
        <Link className="button button-secondary spaced" href={base+'/builder'}>返回智能体装配</Link>
      </Card>
      <Card title="权限与来源证据"><p>装配、冻结和角色引用均不授予业务执行权。平台管理员不自动获得业务审批权。</p><p>仅当前草稿对应的精确冻结快照可说明其业务 / 能力来源；历史版本不会冒充当前装配。</p>
        {snapshot?<VersionProvenance version={snapshot} labels={labels}/>:<Alert tone="amber">尚无当前草稿的精确冻结快照。请在装配核对引用与源业务。</Alert>}
        <div className="actions spaced"><Link className="button button-secondary" href="/security/business-roles">查看业务角色</Link><Link className="button button-secondary" href={test}>进入权限测试环境</Link></div>
      </Card>
    </div>:view==='knowledge'?<div className="detail-layout">
      <Card title="业务必需知识"><p>由所选能力的源业务管理，智能体不能覆盖或删除。</p><Alert tone="amber">装配详情契约未返回业务必需知识的依赖明细或验证结果；这里不显示推测的数量、名称或满足状态。</Alert><p>旧业务 / 智能体版本保留原精确引用，不因新草稿自动迁移。</p><Link className="button button-secondary" href={base+'/builder'}>查看智能体装配</Link></Card>
      <Card title="补充知识"><Table caption="补充知识精确引用" rows={configuration.extra_knowledge} rowKey={reference=>reference.resource_id+':'+reference.version} columns={[{key:'id',title:'知识资产 ID',render:reference=>reference.resource_id},{key:'version',title:'精确版本',render:reference=>reference.version}]}/>{!configuration.extra_knowledge.length&&<Empty title="草稿尚未选择补充知识"/>}<p>这里只读取已保存引用。绑定不等于授权，引用存在也不证明资源已验证或可检索。</p></Card>
    </div>:<Card title="已冻结智能体版本"><p>不可变版本保留冻结时的装配与依赖。已冻结状态不代表已发布、测试环境可用或生产部署。</p>
      <Table caption="智能体冻结版本" rows={versions} rowKey={version=>version.id} columns={[
        {key:'version',title:'智能体版本 ID',render:version=>version.id},{key:'revision',title:'源草稿修订',render:version=>version.revision},{key:'time',title:'冻结时间',render:version=>version.frozen_at},
        {key:'capabilities',title:'能力数',render:version=>version.capabilities.length},{key:'state',title:'状态',render:()=> '已冻结 · 未判定运行可用'},
        {key:'provenance',title:'精确依赖',render:version=><VersionProvenance version={version} labels={labels}/>},
        {key:'test',title:'测试环境',render:version=><Link href={'/testing?agent='+draft.id+'&version='+version.id}>进入此版本测试环境</Link>},
      ]}/>{!versions.length&&<Empty title="尚无已冻结智能体版本" description="完成草稿后，通过已有装配与测试环境流程核查精确版本。"/>}
    </Card>}
  </div>;
}
