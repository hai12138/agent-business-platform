import {AnalystStopButton} from './AnalystStopButton';
import {callFailureText} from '../data/model-connection-status';
import { formatDate, formatDateTime } from '../ui/datetime';
import {useTenantColumn} from '../ui/use-tenant-column';
import { submitOnEnter } from '../ui/submit-on-enter';
import { displayBusinessVersion } from './business-display';
import { useEffect,useRef,useState,useSyncExternalStore } from 'react';
import { accessToken } from '../data/access';
import { businessReadModel,type BusinessListSummary } from '../data/business-read-model';
import { useBusinessRecords,useRecords } from '../data/hooks';
import type { RecordModel } from '../data/contracts';
import { platform } from '../data/service';
import { queryRecords, type RecordQuery } from '../data/record-query';
import { businessWorkspace, existingDraftDesignerPath } from '../data/business-workspace';
import { Alert, Button, Card, Empty, ErrorState, Field, Input, Modal, PageHeader, Pagination, Radio, Select, Skeleton, Status, Table, Tabs, Textarea } from '../ui/components';
import { Link, navigate } from '../ui/router';
import { BlueprintProjection, ExpandableDiagram, useLaneNames, ReadinessSummary, useBusinessReadiness, useWorkspaceCommand } from './BusinessAgentShared';
import './business-agent.css';
import './business-list.css';
import './business-interview.css';
import { useAnalystInterview } from './useAnalystInterview';
import { useAnalystQuestions } from './useAnalystQuestions';
import { useCurrentSubjectId } from '../data/use-current-subject';
import { AnalystQuestionCard } from './AnalystQuestionCard';
import { AnalystProposalReview } from './AnalystProposalReview';
import { isAnalystReply } from '../data/analyst-question-answers';
import { analystDraftDefinition } from '../data/analyst-workspace';
import { modelExecutionMessage } from '../data/model-execution';
import { readinessDetail } from '../data/readiness-text';
function BusinessFacts({row}:{row:RecordModel}) { const readiness=useBusinessReadiness(row);return <span>{readiness.error?'读取失败':readiness.value?readiness.value.confirmed+' / '+readiness.value.total+' 已确认':'读取中'}</span>; }
function BusinessReadyState({row}:{row:RecordModel}) { const {value,error}=useBusinessReadiness(row);return error?<span>读取失败</span>:!value?<span>读取中</span>:<Status value={value.test?'Test Ready':value.facts.some(f=>f.state==='Conflict')?'Conflict':value.design?'Missing Dependency':'Needs Confirmation'}/>; }

export function Businesses() {
  const businesses=useRecords('businesses');
  const [summaries,setSummaries]=useState<Record<string,BusinessListSummary>>({}),[summaryError,setSummaryError]=useState('');
  useEffect(()=>{let active=true;void Promise.all(businesses.rows.map(async row=>[row.id,await businessReadModel.summary(row)] as const)).then(rows=>{if(active){setSummaries(Object.fromEntries(rows));setSummaryError('');}}).catch(error=>{if(active)setSummaryError(String(error));});return()=>{active=false;};},[businesses.rows]);
  const [query,setQuery]=useState(''),[filter,setFilter]=useState('all'),[selected,setSelected]=useState(''),[derive,setDerive]=useState(false),[name,setName]=useState('');
  const [owner,setOwner]=useState(''),[sort,setSort]=useState<RecordQuery['sort']>('updated-desc'),[page,setPage]=useState(1),[filtersOpen,setFiltersOpen]=useState(false);
  const command=useWorkspaceCommand(businesses.reload),result=queryRecords(businesses.rows,{keyword:query,status:filter==='all'?undefined:filter==='published'?'Published':'Draft',owner,sort,page,pageSize:8});
  const owners=[...new Set(businesses.rows.map(row=>String(row.fields.owner??'')).filter(Boolean))].sort((a,b)=>a.localeCompare(b,'zh-CN'));
  const current=result.rows.find(row=>row.id===selected)??result.rows[0];
  const tenantColumns=useTenantColumn('business',result.rows,row=>row.id);
  const resetFilters=()=>{setQuery('');setFilter('all');setOwner('');setSort('updated-desc');setPage(1);};
  if(businesses.loading)return <Skeleton/>;
  if(businesses.error)return <ErrorState message={businesses.error} onRetry={businesses.reload}/>;
  return <div className="formal-workspace business-list-page"><PageHeader title="业务" description="管理业务与版本。" actions={<><Button variant="secondary" disabled={!current} onClick={()=>{setName(current.name+' · 派生');setDerive(true);}}>派生业务</Button><Button onClick={()=>navigate('/businesses/new')}>创建业务</Button></>}/>{command.feedback}{summaryError&&<Alert tone="red">{summaryError}</Alert>}<div className="formal-list-layout"><Card><div className="filter-bar"><Tabs value={filter} onChange={value=>{setFilter(value);setPage(1);}} tabs={[{id:'all',label:'全部 '+businesses.rows.length},{id:'draft',label:'草稿 '+businesses.rows.filter(row=>row.status!=='Published').length},{id:'published',label:'已发布 '+businesses.rows.filter(row=>row.status==='Published').length}]}/><Input aria-label="搜索业务" placeholder="搜索业务名称、描述或负责人…" value={query} onChange={event=>{setQuery(event.target.value);setPage(1);}}/><Button variant="secondary" aria-expanded={filtersOpen} aria-controls="business-list-filters" onClick={()=>setFiltersOpen(!filtersOpen)}>筛选</Button></div>{filtersOpen&&<div id="business-list-filters" className="filter-bar business-list-filters"><Field label="负责人"><Select aria-label="业务负责人" value={owner} onChange={event=>{setOwner(event.target.value);setPage(1);}}><option value="">全部负责人</option>{owners.map(value=><option key={value} value={value}>{value}</option>)}</Select></Field><Field label="排序"><Select aria-label="业务排序" value={sort} onChange={event=>{setSort(event.target.value as RecordQuery['sort']);setPage(1);}}><option value="updated-desc">最近更新优先</option><option value="updated-asc">最早更新优先</option><option value="name">业务名称</option></Select></Field><Button variant="secondary" onClick={resetFilters}>重置筛选</Button></div>}<Table caption="业务列表" rows={result.rows} rowKey={row=>row.id} columns={[{key:'name',title:'业务名称',render:row=><div data-selected={current?.id===row.id} onFocus={()=>setSelected(row.id)}><Link href={'/businesses/'+row.id}>{row.name}</Link><small className="muted"><br/>{row.description}</small></div>},{key:'version',title:'当前版本',render:row=>displayBusinessVersion(row)},{key:'facts',title:'建模事实',render:row=><BusinessFacts row={row}/>},{key:'readiness',title:'准备状态',render:row=>row.source==='api'?<BusinessReadyState row={row}/>:<Status value={String(row.fields.readiness??'Needs Confirmation')}/>},{key:'capabilities',title:'能力',render:row=>summaries[row.id]?.capabilityCount??'—'},{key:'knowledge',title:'知识',render:row=>summaries[row.id]?.knowledgeCount??'—'},{key:'integrations',title:'集成',render:row=>summaries[row.id]?.integrationCount??'—'},{key:'agents',title:'关联智能体',render:row=>summaries[row.id]?.agentCount??'—'},{key:'updated',title:'最近更新',render:row=>formatDate(row.updatedAt)},...tenantColumns]}/><Pagination page={result.page} count={result.total} pageSize={result.pageSize} onChange={setPage}/></Card><aside className="stack"><Card title="业务总览"><div className="formal-metrics"><div>业务总数<strong>{businesses.rows.length}</strong></div><div>草稿<strong>{businesses.rows.filter(row=>row.status!=='Published').length}</strong></div><div>已发布<strong>{businesses.rows.filter(row=>row.status==='Published').length}</strong></div><div>有风险<strong>{platform.modeFor('businesses')==='api'?'—':businesses.rows.filter(row=>row.fields.readiness==='Missing Dependency').length}</strong></div></div></Card><Card title="最近活动"><div className="stack">{businesses.rows.slice().sort((a,b)=>b.updatedAt.localeCompare(a.updatedAt)).slice(0,3).map(row=><div key={row.id}><strong>{String(row.fields.owner??'业务负责人')}</strong><p>{row.name} · 修订 {row.revision}</p><small className="muted">{formatDateTime(row.updatedAt)}</small></div>)}</div></Card><Card title="建模建议">{businesses.rows.filter(row=>row.status!=='Published').map(row=><p className="spaced" key={row.id}><Link href={'/businesses/'+row.id+'/designer'}>{row.name}</Link></p>)}</Card></aside></div><Modal open={derive} title="派生业务" onClose={()=>setDerive(false)} footer={<><Button variant="secondary" onClick={()=>setDerive(false)}>取消</Button><Button busy={command.busy} onClick={()=>void command.run(async()=>{if(current){const saved=await businessWorkspace.derive(current,name);navigate('/businesses/'+saved.id+'/designer');}},()=>setDerive(false))}>创建独立草稿</Button></>}><Field label="新业务名称" required><Input value={name} onChange={event=>setName(event.target.value)}/></Field><Alert>保留来源与修订，后续修改互不同步。</Alert>{command.error&&<Alert tone="red">{command.error}</Alert>}</Modal></div>;
}

// UI waits may end on session loss; the interview hook still owns unknown writes.
export function useInterviewActions(key:string,api:boolean) {
  const epoch=useSyncExternalStore(accessToken.subscribe,accessToken.availabilitySnapshot,accessToken.availabilitySnapshot);
  const generation=accessToken.sessionSnapshot();
  const scope=useRef({key,api,epoch,generation});
  if(scope.current.key!==key||scope.current.api!==api||api&&(scope.current.epoch!==epoch||scope.current.generation!==generation))scope.current={key,api,epoch,generation};
  const owner=scope.current,mounted=useRef(true);
  const pending=useRef<{scope:typeof owner;current:()=>boolean;cancel:()=>void}|undefined>(undefined);
  const owns=()=>mounted.current&&scope.current===owner&&(!api||generation===accessToken.sessionSnapshot()&&epoch===accessToken.availabilitySnapshot());
  const current=()=>owns()&&(!api||accessToken.checkAvailability()&&!!accessToken.read())&&owns();
  useEffect(()=>{
    mounted.current=true;
    const stop=accessToken.subscribe(()=>{const operation=pending.current;if(operation&&!operation.current())operation.cancel();});
    return()=>{mounted.current=false;stop();pending.current?.cancel();};
  },[]);
  useEffect(()=>()=>{const operation=pending.current;if(operation?.scope===owner)operation.cancel();},[owner]);
  function run(action:()=>Promise<boolean>,onSuccess?:()=>void):Promise<boolean> {
    if(!current()||pending.current)return Promise.resolve(false);
    return new Promise(resolve=>{
      let settled=false;
      const finish=(success:boolean)=>{
        if(settled)return;
        const accepted=success&&current();
        // Checking expiry can synchronously cancel this wait or start another one.
        if(settled)return;
        settled=true;
        if(pending.current!==operation){resolve(false);return;}
        pending.current=undefined;
        if(accepted)onSuccess?.();
        resolve(accepted);
      };
      const operation={scope:owner,current,cancel:()=>finish(false)};
      pending.current=operation;
      try{void action().then(finish,()=>finish(false));}catch{finish(false);}
    });
  }
  return {current,run,available:!api||accessToken.isAvailable()&&!!accessToken.read()};
}

export function BusinessInterview() {
  const [name,setName]=useState(''),[input,setInput]=useState(''),[roleDialog,setRoleDialog]=useState(false),[roleId,setRoleId]=useState(''),[roleNode,setRoleNode]=useState(''),[roleQuery,setRoleQuery]=useState('');
  const [proposalOpen,setProposalOpen]=useState(false),[endDialog,setEndDialog]=useState(false),[newRoundDialog,setNewRoundDialog]=useState(false);
  const interview=useAnalystInterview(),{draft,setDraft,messages}=interview;
  const subjectId=useCurrentSubjectId(interview.api);
  const readOnly=interview.api&&!!interview.conversation&&!!interview.conversation.owner_id&&interview.conversation.owner_id!==subjectId;
  const ui=useInterviewActions(interview.sessionKey,interview.api);
  const questions=useAnalystQuestions(interview.sessionKey,interview.turn);
  const roles=useBusinessRecords('business-roles',draft?.id,draft?.revision),caps=useBusinessRecords('capabilities',draft?.id,draft?.revision),requirements=useBusinessRecords('requirements',draft?.id,draft?.revision);
  const command=useWorkspaceCommand(requirements.reload),blueprint=draft?businessWorkspace.blueprint(draft):undefined;
  const laneNames=useLaneNames(blueprint);
  const missingResources=interview.readiness?.facts.filter(fact=>fact.state==='Missing Dependency')??[];
  const scroll=useRef<HTMLDivElement>(null);
  useEffect(()=>{setName('');setInput('');setRoleDialog(false);setRoleId('');setRoleNode('');setRoleQuery('');setProposalOpen(false);setEndDialog(false);setNewRoundDialog(false);},[interview.sessionKey]);
  useEffect(()=>{const pane=scroll.current;if(pane)pane.scrollTop=pane.scrollHeight;},[messages.length,interview.turn?.status,interview.proposal?.id]);
  const roleNeeds=draft?analystDraftDefinition(draft).requirements.filter(need=>need.kind==='business_role'&&blueprint?.nodes.some(node=>node.id===need.source_node_id)):[];
  const candidates=interview.roles.filter(role=>role.usable);
  const executionState=interview.executionStatus?.execution_state;
  const executionNotice=executionState==='unknown'?(interview.historicalRoundReleased?'旧轮记录和未知回执已保留，不会重发旧调用。可补充说明并手动提交新一轮。':interview.turn?.status==='cancelled'?'本轮已结束，调用结果仍未知；历史记录保留，不会重发旧调用。可补充说明并手动开始新一轮。':'本次调用结果未知，已停止自动查询；不会自动重试。'):executionState==='blocked'?'本次调用未完成，已停止自动查询；不会自动重试。':executionState==='result_pending'?'调用回执已取得，但业务结果仍待核实；已停止自动查询，不会自动重试。':'';
  const diagnosticLabels={invalid_key:'模型鉴权未通过。',timeout:'调用超时。',provider_rejected:'供应商拒绝了本次请求。',unknown:'具体原因尚未确认。'};
  const diagnostic=interview.executionStatus?.diagnostic_code;
  const callFailure=callFailureText(interview.executionStatus?.failure_code,interview.executionStatus?.failure_detail);
  const automaticQueryStopped=interview.pollingPaused||interview.readIssue||interview.dispatchIssue||!!executionNotice;
  const canMapRoles=!readOnly&&ui.available&&interview.conversation?.status==='active'&&roleNeeds.length>0&&candidates.length>0&&!interview.rolesLoading&&!interview.rolesError&&!interview.busy&&!interview.waiting;
  const selectedRoleNode=roleNode||roleNeeds[0]?.source_node_id||'';
  const openRole=(nodeId=roleNeeds[0]?.source_node_id??'')=>{if(ui.current()){setRoleNode(nodeId);setRoleId('');setRoleQuery('');setRoleDialog(true);}};
  const send=()=>ui.run(()=>interview.send(name,input),()=>setInput(''));
  const accepted=interview.acceptedInput;
  useEffect(()=>{if(accepted)setInput(current=>current===accepted.text?'':current);},[accepted?.sequence]);
  const questionSendBlocked=readOnly||!ui.available||interview.sendBlocked||interview.conversation?.status==='archived'||interview.api&&(interview.modelLoading||!interview.modelQualification?.runtime_eligible);
  const sendAnswers=()=>{
    const message=questions.message;
    if(questionSendBlocked||!questions.current()||!message?.ok)return;
    // Acceptance is observed from the retained Turn, independently of later history/invoke success.
    void ui.run(()=>interview.send(name,message.text));
  };
  const closeRole=()=>{if(ui.current())setRoleDialog(false);};
  const closeEnd=()=>{if(ui.current())setEndDialog(false);};
  const closeRound=()=>{if(ui.current())setNewRoundDialog(false);};
  const canBind=canMapRoles&&candidates.some(role=>role.id===roleId)&&roleNeeds.some(need=>need.source_node_id===selectedRoleNode);
  if(interview.loading)return <Skeleton/>;
  return <div className="formal-workspace business-interview-page"><PageHeader title="创建业务" description="描述需求，构建业务。" actions={<><Button variant="secondary" disabled={!draft} busy={command.busy} onClick={()=>draft&&void command.run(async()=>setDraft(await platform.save(draft)))}>保存草稿</Button><Button disabled={!draft} onClick={()=>draft&&navigate(existingDraftDesignerPath(draft.id))}>打开业务设计器</Button></>}/>{command.feedback}{interview.error&&<Alert tone="red">{interview.error}</Alert>}{readOnly&&<Alert tone="blue">此对话由其他人员创建，你可以查看，只有创建人可以继续对话。</Alert>}<div className="formal-three"><Card className="business-analyst-panel" title="业务分析助手" >
      <div className="formal-chat">
        <div className="business-interview-messages" ref={scroll} role="log" aria-label="业务分析对话" aria-live="polite">
          <div className="formal-chat-bubble"><strong>业务分析助手</strong><p>请描述业务的目标和主要步骤。我会结合已配置资源，标出待确认项与能力缺口。</p></div>
          {messages.map(message=><div className={'formal-chat-bubble'+(message.role==='user'?' user':'')} key={message.id}><strong>{message.role==='user'?'你':'业务分析助手'}</strong><p>{message.text}</p></div>)}
          {interview.busy&&!interview.turn&&<p className="business-analysis-progress" role="status"><span className="spinner" aria-hidden="true"/>正在保存你的说明…</p>}
          {interview.turn?.status==='accepted'&&!automaticQueryStopped&&<p className="business-analysis-progress" role="status">说明已保存，等待开始分析。</p>}
          {interview.turn?.status==='generating'&&!automaticQueryStopped&&<p className="business-analysis-progress" role="status"><span className="spinner" aria-hidden="true"/>{interview.executionStatus?.phase==='routing'?'正在理解你的消息…':'业务分析助手正在分析…'}</p>}
          {executionNotice&&<p className="business-analysis-progress" role="status">{executionNotice}{diagnostic&&diagnosticLabels[diagnostic]}</p>}
          {callFailure&&<Alert tone="red">{callFailure}</Alert>}
          {interview.pollingPaused&&!executionNotice&&!interview.readIssue&&!interview.dispatchIssue&&interview.waiting&&<p className="business-analysis-progress" role="status">已暂停自动查询，后台结果待核实。可手动读取状态。</p>}
          <AnalystStopButton visible={!readOnly&&interview.canStop} busy={interview.busy} onStop={()=>ui.run(()=>interview.endCurrentTurn())}/>
          {interview.turn?.status==='questions'&&!isAnalystReply(interview.turn)&&<p className="muted">请继续补充说明，业务分析助手会结合前面的对话继续分析。</p>}
          {(interview.turn?.status==='failed'||interview.repairCancelled)&&!executionNotice&&(interview.repairing?<Alert tone="blue">平台校验未通过，正在自动修正…</Alert>:<Alert tone="red">{interview.secondFailure?'已自动修正一次仍未通过，请按以上问题补充说明后重新发送。':'本次分析未完成，输入和历史已保留；不会自动重试。'}</Alert>)}
          {interview.turn?.status==='cancelled'&&!interview.repairCancelled&&!executionNotice&&<Alert tone="amber">本轮分析已取消，输入和历史已保留。</Alert>}
          {interview.proposal&&<div className="formal-chat-bubble"><strong>业务分析助手</strong><p>{interview.proposal.status==='pending'?'已形成业务变更建议。你可以先查看提案，也可以继续描述修改要求；接受前草稿保持不变。':interview.proposal.status==='confirmed'?'变更已确认并保存到草稿；已有资源仍需分别绑定。':'提案已拒绝，可以继续补充说明。'}</p><Button variant="secondary" onClick={()=>{if(ui.current())setProposalOpen(true);}}>查看变更提案</Button></div>}
          {questions.draft&&<AnalystQuestionCard draft={questions.draft} catalogRoles={interview.roles.map(role=>role.name)} readOnly={!ui.available||interview.busy} submitBlocked={questionSendBlocked} busy={interview.busy&&!interview.reading} onAnswer={questions.answer} onShow={questions.show} onSubmit={sendAnswers}/>}
          {canMapRoles&&<div className="actions"><Button onClick={()=>openRole()}>指定已有角色</Button></div>}
          {roleNeeds.length>0&&!interview.rolesLoading&&!interview.rolesError&&!candidates.length&&<p className="muted">暂无可绑定角色，请联系管理员补充。草稿已保留。</p>}
        </div>
        <form className="business-dialogue-form" onSubmit={event=>{event.preventDefault();if(input.trim()&&!interview.sendBlocked&&!readOnly)void send();}}>
          {interview.api&&<details className="business-model-selection" open={!interview.modelId||!!interview.modelError}><summary>{interview.models.find(model=>model.id===interview.modelId)?.configuration.name??'选择业务分析模型'}</summary><Field label="业务分析模型"><Select value={interview.modelId} disabled={readOnly||interview.busy||interview.modelLoading||interview.turn?.status==='generating'} onChange={event=>interview.setModelId(event.target.value)}><option value="">选择已配置的模型</option>{interview.models.map(model=><option key={model.id} value={model.id}>{model.configuration.name} · {model.configuration.model_id}</option>)}</Select></Field>{interview.modelError&&<Alert tone="amber">{interview.modelError}</Alert>}{interview.modelQualification&&<p className="muted">{modelExecutionMessage(interview.modelQualification)}</p>}<Link href="/settings/models">配置和测试模型</Link></details>}
          {interview.modelQualification?.analyst_execution_profile==='business-analyst-max/1'&&<p className="muted">{interview.modelQualification.analyst_reasoning===false?'该模型不支持推理，业务分析的产出质量可能下降。调用不受智能体调用额度策略限制，仍会产生实际费用。':interview.modelQualification.analyst_reasoning===true?'当前业务分析助手使用最高推理配置，不受智能体调用额度策略限制；调用仍会产生实际费用。':'调用不受智能体调用额度策略限制，仍会产生实际费用。'}</p>}
          {!draft&&<Field label="业务名称" required><Input value={name} onChange={event=>setName(event.target.value)} required/></Field>}
          <div className="business-dialogue-composer"><Textarea aria-label="补充说明" onKeyDown={submitOnEnter} title="回车发送，Shift+Enter 换行" value={input} onChange={event=>setInput(event.target.value)} placeholder="输入补充说明或修改要求…（回车发送，Shift+Enter 换行）" required readOnly={!ui.available||readOnly} disabled={readOnly||(ui.available&&interview.inputBlocked)}/><div className="business-dialogue-actions"><span className="muted">{interview.api?'调用会产生实际费用':'模拟业务分析'}</span><Button type="submit" variant="ghost" busy={interview.busy&&!interview.reading} disabled={readOnly||!input.trim()||interview.sendBlocked||interview.conversation?.status==='archived'||interview.api&&(interview.modelLoading||!interview.modelQualification?.runtime_eligible)}>发送 ↗</Button></div></div>
          {interview.sendBlocked&&!interview.inputBlocked&&!interview.waiting&&<p className="muted">结果待核实，暂不能发送。可先在本页整理补充说明。</p>}
          {!readOnly&&interview.canContinue&&<><p className="muted">{!interview.modelId?'请选择当前业务分析模型，再明确继续这一轮。':'本轮说明尚未开始分析；继续将调用所选模型，不会重新提交说明。'}</p><Button type="button" disabled={!interview.modelQualification?.runtime_eligible||interview.modelLoading||interview.busy} onClick={()=>void interview.continueAnalysis()}>继续本轮分析</Button></>}
          {!readOnly&&interview.canStartNewRound&&<Button variant="secondary" type="button" onClick={()=>{if(ui.current())setNewRoundDialog(true);}}>保留记录，开始新一轮</Button>}
          {!readOnly&&interview.canEndTurn&&<Button variant="secondary" type="button" onClick={()=>{if(ui.current())setEndDialog(true);}}>结束本轮，保留记录</Button>}
          {(interview.dispatchIssue||interview.readIssue||interview.pollingPaused||!!executionNotice)&&<Button variant="secondary" type="button" disabled={interview.busy} busy={interview.reading} onClick={()=>void interview.readAnalysis()}>{interview.reading?'正在读取分析状态…':'读取分析状态'}</Button>}
          {interview.readFeedback&&<p className="business-analysis-progress" role="status">第 {interview.readFeedback.sequence} 次读取：{interview.readFeedback.message}</p>}
        </form>
      </div>
    </Card><Card title="业务蓝图预览">{draft&&blueprint?<><h3>草稿 · {draft.name}</h3><div className="spaced">{blueprint.nodes.length?<ExpandableDiagram title="业务蓝图预览"><BlueprintProjection blueprint={blueprint} roles={roles.rows} capabilities={caps.rows} xml={typeof draft.fields.bpmn_xml==='string'?draft.fields.bpmn_xml:undefined} view="roles" names={laneNames}/></ExpandableDiagram>:<Empty title="等待确认流程" description="接受分析建议后保存草稿。"/>}</div><ReadinessSummary value={interview.readiness}/></>:<Empty title="等待业务描述" />}</Card><Card title="匹配与覆盖"><h3>角色匹配</h3><div className="stack spaced business-role-matches">{interview.rolesLoading&&<p role="status">正在读取已有角色…</p>}{interview.rolesError&&<Alert tone="red">{interview.rolesError}</Alert>}{!blueprint?.nodes.length&&<p className="muted">业务流程需经提案确认后，才会出现可绑定角色的节点。</p>}{blueprint?.nodes.map(node=><div className="formal-choice" key={node.id}>{node.name} → {roles.rows.find(role=>role.id===node.roleRef)?.name??'待确认'}{canMapRoles&&roleNeeds.some(need=>need.source_node_id===node.id)&&<Button variant="secondary" disabled={!canMapRoles} onClick={()=>openRole(node.id)}>指定已有角色</Button>}</div>)}</div><h3 className="spaced">企业能力覆盖</h3><div className="business-capability-matches">{caps.rows.filter(cap=>cap.fields.scope==='enterprise').map(cap=><p className="spaced" key={cap.id}>{cap.name}<br/><Status value={blueprint?.nodes.some(node=>node.capabilityRef===cap.id)?'已绑定':cap.status==='Published'?'待确认候选':'未发布候选'}/></p>)}</div><h3 className="spaced">知识需求</h3><div className="business-knowledge-matches">{requirements.rows.filter(item=>item.fields.business===draft?.id).map(item=><div className="formal-choice spaced" key={item.id}><strong>{item.name}</strong><p>来源：{String(item.fields.source_node)} / 修订 {String(item.fields.source_revision)}</p><Status value={item.status}/></div>)}</div><Button variant="secondary" className="spaced" onClick={()=>navigate('/resources/requirements'+(draft?'?business='+draft.id:''))}>查看知识需求</Button></Card></div><Card title="建议与差距"><div className="formal-overview"><Alert tone="amber" title={roleNeeds.length?"待确认角色":"角色匹配"}>{roleNeeds.length?"候选职责由用户确认。":"确认业务流程后，根据实际节点匹配已有角色。"}{canMapRoles&&<Button variant="secondary" disabled={!canMapRoles} onClick={()=>openRole()}>确认角色</Button>}</Alert><Alert tone={missingResources.length?"red":"blue"} title={missingResources.length?"所需资源尚未就绪":"资源检查"}>{missingResources.length?<><p>以下需求尚未绑定可用资源：</p><ul>{missingResources.map(fact=><li key={fact.label} title={readinessDetail(fact.label,fact.detail).title}>{readinessDetail(fact.label,fact.detail).text}</li>)}</ul><p>补齐资源并通过检查后，方可运行或发布。</p></>:null}<Button variant="secondary" disabled={!draft} onClick={()=>draft&&navigate(existingDraftDesignerPath(draft.id))}>查看所需资源</Button></Alert><Alert title="下一步">补齐必需依赖后才可发布。<Button disabled={!draft} onClick={()=>draft&&navigate(existingDraftDesignerPath(draft.id))}>打开业务设计器</Button></Alert></div></Card>{(roleDialog||interview.conversation?.status==='active'&&roleNeeds.length>0&&candidates.length>0)&&<Modal open={roleDialog} title="确认业务角色映射" onClose={closeRole} footer={<><Button variant="secondary" onClick={closeRole}>取消</Button><Button disabled={!canBind} busy={interview.busy} onClick={()=>blueprint&&canBind&&void ui.run(()=>interview.bindRole(selectedRoleNode,roleId),()=>setRoleDialog(false))}>确认角色映射</Button></>}><Alert title={'当前节点：'+(blueprint?.nodes.find(node=>node.id===selectedRoleNode)?.name??'尚无可绑定节点')}>请选择已有的全局角色。</Alert><Input className="spaced" placeholder="搜索已有角色名称、说明或角色 ID…" value={roleQuery} onChange={event=>setRoleQuery(event.target.value)}/><div className="stack spaced">{candidates.filter(role=>(role.name+role.id).includes(roleQuery)).map(role=><div className="formal-choice" key={role.id}><Radio name="interview-role" label={role.name} checked={roleId===role.id} onChange={()=>setRoleId(role.id)}/><small>已有全局角色 · {role.version}</small></div>)}</div>{(command.error||interview.error)&&<Alert tone="red">{command.error||interview.error}</Alert>}</Modal>}{newRoundDialog&&<Modal open={newRoundDialog} title="保留记录，开始新一轮" onClose={closeRound} footer={<><Button variant="secondary" disabled={interview.busy} onClick={closeRound}>继续保留当前状态</Button><Button disabled={!interview.canStartNewRound} busy={interview.busy} onClick={()=>void ui.run(()=>interview.startNewRound(),()=>setNewRoundDialog(false))}>确认准备新一轮</Button></>}><p>旧轮已经结束，但调用结果仍未知。系统将再次读取并核对状态，保留原记录和可能已发生的费用，不会取消或重发旧请求。</p><p>核对通过后，你仍需填写说明并点击发送，才会创建新一轮并调用模型。</p></Modal>}{endDialog&&<Modal open={endDialog} title="结束本轮分析" onClose={closeEnd} footer={<><Button variant="secondary" disabled={interview.busy} onClick={closeEnd}>继续保留本轮</Button><Button disabled={!interview.canEndTurn} busy={interview.busy} onClick={()=>void ui.run(()=>interview.endCurrentTurn(),()=>setEndDialog(false))}>确认结束本轮</Button></>}><p>本次调用结果仍未知。结束后保留原说明和调用记录，不会重发旧请求，也不会撤销可能已经发生的费用。</p><p>服务器确认本轮已结束后，你可以在同一业务中补充说明，手动开始新一轮分析。</p></Modal>}{draft&&interview.proposal&&<AnalystProposalReview draft={draft} proposal={interview.proposal} open={proposalOpen} busy={ui.available&&interview.busy} readRequired={ui.available&&interview.readIssue} onRead={interview.readAnalysis} error={interview.error} onClose={()=>{if(ui.current())setProposalOpen(false);}} onDecide={accept=>ui.run(()=>interview.decide(accept))} onRevise={request=>ui.run(()=>interview.send(draft.name,request))} readOnly={readOnly}/>}</div>;
}
