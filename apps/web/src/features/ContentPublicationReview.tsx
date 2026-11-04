import {useEffect,useRef,useState,useSyncExternalStore} from 'react';
import {accessToken} from '../data/access';
import {DataError} from '../data/contracts';
import {platform} from '../data/service';
import {ContentLiveV2Client,validateTightening,type BudgetOfferResult,type CoverageBusiness,type CoverageReport,type LiveCapabilitiesV2,type ReceiptV2,type SpendBounds} from '../data/content-live-v2';
import {Alert,Button,Card,Checkbox,Field,Input,Modal,Select} from '../ui/components';

function browserStorage(){try{return typeof window==='undefined'?undefined:window.sessionStorage;}catch{return undefined;}}
const defaultClient=new ContentLiveV2Client(platform.http,accessToken,browserStorage());
const snapshot=()=>accessToken.snapshot()+':'+accessToken.availabilitySnapshot();
const messages:Record<string,string>={
  live_unconfigured:'检索与发布服务尚未配置',live_permission_denied:'当前人员缺少独立操作权限',live_qualification_unavailable:'引擎或模型准入证据尚未齐备',
  live_completion_unavailable:'当前处理尚未完成并核实',live_source_unavailable:'当前来源文件不可用',live_generation_selection_required:'需要明确选择唯一的处理版本',
  live_generation_stale:'处理版本与当前知识修订不一致',live_publication_unavailable:'发布证据尚未齐备',live_legacy_revision_conflict:'已有发布版本保持不变，请先保存新知识修订',
  live_business_requirements_unavailable:'当前没有可读的业务知识需求',live_validation_unavailable:'原文验证报告尚未齐备',live_pending_command:'存在待核实命令',
  live_execution_unavailable:'执行条件未满足',live_authority_changed:'操作权限已变化',live_evidence_changed:'版本或来源证据已变化',live_response_unverified:'执行结果尚未核实',live_publication_conflict:'发布版本存在冲突',live_dispatch_unknown:'命令已提交，执行结果待核实',
};
interface State {target:string;caps:LiveCapabilitiesV2|null;businesses:CoverageBusiness[];next:number|null;report:CoverageReport|null;receipt:ReceiptV2|null;pending:boolean;legacy:boolean;busy:boolean;error:string;publishOpen:boolean;budget:BudgetOfferResult|null}
const initial=(target:string):State=>({target,caps:null,businesses:[],next:null,report:null,receipt:null,pending:false,legacy:false,busy:false,error:'',publishOpen:false,budget:null});
const explain=(error:unknown)=>error instanceof DataError?error.message:'操作结果尚未核实，请查询原命令回执';
interface Choice {quotes:string[];confirmed:boolean}
const processingLabels:Record<string,string>={blocked:'处理条件未满足',queued:'等待处理',dispatching:'正在提交处理',pending_verification:'处理结果待验证',complete:'处理已完成',failed:'处理失败',cancelled:'处理已取消'};
const boundsLabels={max_requests:'最多调用次数',max_input_bytes:'最多输入字节',max_tokens:'最多输入词元',max_cost_minor:'最高费用（最小货币单位）',request_max_tokens:'单次最多词元'};
function sourceLabel(report:CoverageReport,sourceId:string){
  const index=report.fidelity.findIndex(proof=>proof.source_id===sourceId);
  return index<0?'来源未核实':`来源 ${index+1} · ${report.fidelity[index].kind==='exact_bytes'?'原字节验证':'映射验证'}`;
}

export function ContentPublicationReview({assetId,revision,disabled=false,historical=false,generationId,service=defaultClient}:{assetId:string;revision:number;disabled?:boolean;historical?:boolean;generationId?:string;service?:ContentLiveV2Client}) {
  const session=useSyncExternalStore(accessToken.subscribe,snapshot,snapshot),target=assetId+':'+revision+':'+session+':'+disabled+':'+historical+':'+(generationId??''),draftTarget=assetId+':'+revision+':'+accessToken.sessionSnapshot();
  const [state,setState]=useState(()=>initial(target));
  const [draft,setDraft]=useState({target:draftTarget,business:'',requirements:[] as string[],query:''});
  const [review,setReview]=useState({target:'',choices:{} as Record<string,Choice>});
  const [budgetBounds,setBudgetBounds]=useState<SpendBounds|null>(null);
  const current=useRef(target),flight=useRef(false),sequence=useRef(0),polls=useRef(0);current.current=target;
  const shown=state.target===target?state:initial(target),form=draft.target===draftTarget?draft:{target:draftTarget,business:'',requirements:[],query:''};
  const caps=shown.caps,report=shown.report,reviewTarget=draftTarget+':'+(report?.digest??''),choices=review.target===reviewTarget?review.choices:{};
  const flags=()=>{try{return {pending:service.pending()!==null,legacy:service.legacyPending()};}catch{return {pending:true,legacy:false};}};
  const recoverableVerification=(()=>{try{return !disabled&&!historical&&service.canContinueVerification(assetId,revision);}catch{return false;}})();
  const baseLocked=!accessToken.isAvailable()||disabled||historical||shown.busy||shown.pending||shown.legacy||!caps||caps.source_revision!==revision||!caps.generation_id;
  const exactReport=!!report&&report.source_revision===revision&&report.generation_id===caps?.generation_id;
  const allConfirmed=exactReport&&report!.requirements.every(item=>choices[item.id]?.confirmed&&choices[item.id].quotes.length>0);
  const business=shown.businesses.find(item=>item.business_id===form.business);
  const updateForm=(change:Partial<typeof form>)=>setDraft({...form,...change});
  const changeChoice=(id:string,change:Partial<Choice>)=>setReview({target:reviewTarget,choices:{...choices,[id]:{...(choices[id]??{quotes:[],confirmed:false}),...change}}});
  const active=(captured:string,seq:number)=>current.current===captured&&snapshot()===session&&sequence.current===seq;
  const run=async(action:()=>Promise<ReceiptV2|null>)=>{
    if(flight.current||current.current!==target||snapshot()!==session)return;
    flight.current=true;const seq=++sequence.current;setState(value=>({...value,target,busy:true,error:'',publishOpen:false,budget:null}));
    try{
      const observed=await action(),receipt=observed?.asset_id===assetId?observed:null,updated=await (generationId?service.capabilities(assetId,generationId):service.capabilities(assetId));
      const page=updated.prepare_publication_allowed?await service.requirements(assetId):null;
      if(active(target,seq))setState(value=>({...value,target,caps:updated,businesses:page?.items??[],next:page?.next_offset??null,receipt,report:receipt?.status==='completed'&&receipt.result&&'report' in receipt.result?receipt.result.report:value.report,...flags(),busy:false}));
    }catch(error){if(active(target,seq))setState(value=>({...value,target,caps:null,report:null,receipt:null,...flags(),busy:false,error:explain(error)}));}
    finally{if(active(target,seq))flight.current=false;}
  };
  const refresh=async()=>{
    if(flight.current||current.current!==target||snapshot()!==session)return;
    flight.current=true;const seq=++sequence.current;setState({...initial(target),busy:true});
    try{
      const nextCaps=await (generationId?service.capabilities(assetId,generationId):service.capabilities(assetId));
      const nextReport=await service.restoreReport(assetId);
      const page=nextCaps.prepare_publication_allowed?await service.requirements(assetId):null;
      if(active(target,seq))setState({...initial(target),caps:nextCaps,report:nextReport?.source_revision===revision&&(!generationId||nextReport.generation_id===generationId)?nextReport:null,businesses:page?.items??[],next:page?.next_offset??null,...flags()});
    }catch(error){if(active(target,seq))setState({...initial(target),...flags(),error:explain(error)});}
    finally{if(active(target,seq))flight.current=false;}
  };
  useEffect(()=>{flight.current=false;sequence.current++;polls.current=0;void refresh();return()=>{sequence.current++;};},[target,service]);
  useEffect(()=>{
    if(!shown.receipt||!['accepted','pending_verification'].includes(shown.receipt.status)||shown.busy||polls.current>=5)return;
    const timer=setTimeout(()=>{polls.current++;void run(()=>service.recover());},1500);return()=>clearTimeout(timer);
  },[shown.receipt,shown.busy,target,service]);
  const prepare=()=>{if(baseLocked||!caps?.prepare_publication_allowed||!caps.generation_id||!business||!form.requirements.length)return;polls.current=0;void run(()=>service.submit(assetId,caps.generation_id!,{operation:'prepare_publication',expected_revision:revision,business_id:business.business_id,business_revision:business.business_revision,requirement_ids:form.requirements}));};
  const publish=()=>{
    if(baseLocked||!caps?.publish_allowed||!report||!allConfirmed)return;
    polls.current=0;void run(()=>service.submit(assetId,report.generation_id,{operation:'publish',expected_revision:revision,report_id:report.id,report_digest:report.digest,confirmations:report.requirements.map(item=>({requirement_id:item.id,quote_ids:choices[item.id].quotes,confirmed:true}))}));
  };
  const verifyProcess=()=>{if(baseLocked||!caps?.verify_process_allowed||!caps.generation_id)return;polls.current=0;void run(()=>service.submit(assetId,caps.generation_id!,{operation:'verify_process',expected_revision:revision}));};
  const offer=async(operation:'retrieve'|'process'='retrieve')=>{
    if(baseLocked||!caps?.generation_id||flight.current||current.current!==target||snapshot()!==session)return;
    if(operation==='retrieve'&&(!caps.retrieve_allowed||!form.query.trim())||operation==='process'&&!caps.process_allowed)return;
    flight.current=true;const seq=++sequence.current;setState(value=>({...value,busy:true,error:'',budget:null}));
    try{const budget=operation==='process'?await service.processBudgetOffer(assetId,caps.generation_id,revision):await service.budgetOffer(assetId,caps.generation_id,form.query);if(active(target,seq)){setBudgetBounds({...budget.offer.bounds});setState(value=>({...value,busy:false,budget}));}}
    catch(error){if(active(target,seq))setState(value=>({...value,busy:false,error:explain(error)}));}
    finally{if(active(target,seq))flight.current=false;}
  };
  let budgetValid=false;if(shown.budget&&budgetBounds){try{validateTightening(budgetBounds,shown.budget.offer.bounds);budgetValid=true;}catch{/* No confirmation until every bound is valid. */}}
  const confirmBudget=()=>{if(baseLocked||!shown.budget||!budgetBounds||!budgetValid)return;const digest=shown.budget.offer_digest,processing=shown.budget.offer.purpose==='document_embedding';if(processing?!caps?.process_allowed:!caps?.retrieve_allowed)return;polls.current=0;void run(()=>processing?service.process(digest,budgetBounds):service.retrieve(digest,budgetBounds));};
  const observation=shown.receipt?.status==='completed'&&shown.receipt.result&&'retrieval' in shown.receipt.result?shown.receipt.result.retrieval:null;
  const more=async()=>{
    if(shown.next===null||flight.current||snapshot()!==session)return;flight.current=true;const seq=++sequence.current;setState(value=>({...value,busy:true}));
    try{const page=await service.requirements(assetId,shown.next);if(page.next_offset!==null&&page.next_offset<=shown.next)throw new DataError('validation','需求分页无法核实');if(active(target,seq))setState(value=>({...value,businesses:[...value.businesses.filter(item=>!page.items.some(next=>next.business_id===item.business_id)),...page.items],next:page.next_offset,busy:false}));}
    catch(error){if(active(target,seq))setState(value=>({...value,busy:false,error:explain(error)}));}finally{if(active(target,seq))flight.current=false;}
  };
  const securityNotice=caps?.security_acceptance&&<Alert tone="amber" title="测试环境安全豁免">
    <p>{`${caps.security_acceptance.open_findings} 项安全发现未关闭；状态仍为 OPEN，仅限测试环境。`}</p>
    {caps.current_publication&&<p>发布时的风险接受记录；安全问题仍未修复，当前运行资格另行核验。</p>}
    <details><summary>安全接受记录摘要</summary><p style={{overflowWrap:'anywhere'}}>决定摘要 {caps.security_acceptance.decision_digest}<br/>扫描摘要 {caps.security_acceptance.scan_digest}</p></details>
  </Alert>;
  return <Card title="检索与发布" description="核验来源与原文，发布知识版本。">
    <div className="stack">
      {securityNotice}
      {caps?.current_publication&&<Alert title="已有正式发布记录">知识修订 {caps.current_publication.source_revision} 已发布，草稿变更需另行发布。</Alert>}
      {historical&&<Alert tone="amber">正在查看历史修订，仅可读取状态。</Alert>}
      {caps&&caps.source_revision!==revision&&<Alert tone="amber">知识修订已变化，请重新读取知识库。</Alert>}
      {!!caps?.blockers.length&&<Alert tone="amber" title="尚未满足的条件"><ul>{caps.blockers.map(code=><li key={code}>{messages[code]}</li>)}</ul></Alert>}
      {shown.error&&<Alert tone="red">{shown.error}</Alert>}
      {shown.pending&&<Alert tone="amber" title="命令待核实">请先查询原命令结果。<Button variant="secondary" disabled={shown.busy} onClick={()=>{polls.current=0;void run(()=>service.recover());}}>核实原命令</Button>{recoverableVerification&&<><p>原回执不存在时，可继续同一次来源核验。</p><Button variant="secondary" disabled={shown.busy} onClick={()=>{polls.current=0;void run(()=>service.continueVerification(assetId,revision));}}>继续原核验</Button></>}</Alert>}
      {shown.legacy&&<Alert tone="amber" title="原检索或发布命令待核实"><Button variant="secondary" disabled={shown.busy} onClick={()=>void run(async()=>{await service.legacy.recover();return null;})}>核实原版命令</Button></Alert>}
      {shown.receipt?.status==='blocked'&&<Alert tone="amber">本次命令未通过核验：{messages[shown.receipt.diagnostic_code??'live_execution_unavailable']}</Alert>}
      {shown.receipt?.status==='completed'&&shown.receipt.operation==='publish'&&<Alert>已发布，请在业务或智能体中装配此版本。</Alert>}
      {caps?.processing_state&&<p>来源处理状态：{processingLabels[caps.processing_state]}</p>}
      {shown.receipt?.status==='completed'&&shown.receipt.operation==='process'&&<Alert tone="amber">解析已受理，索引尚待核实。请继续验证来源。</Alert>}
      {shown.receipt?.status==='completed'&&shown.receipt.operation==='verify_process'&&<Alert>处理已完成，可继续检索和原文验证。</Alert>}
      <div className="row wrap"><Button disabled={baseLocked||!caps?.process_allowed||!!shown.budget} onClick={()=>void offer('process')}>查看来源处理条件</Button><Button variant="secondary" disabled={baseLocked||!caps?.verify_process_allowed||!!shown.budget} onClick={verifyProcess}>验证来源处理结果</Button></div>
      <form className="stack" onSubmit={event=>{event.preventDefault();void offer();}}>
        <Field label="验证问题" required><Input required maxLength={500} value={form.query} disabled={disabled||historical||shown.busy||shown.pending||shown.legacy||!!shown.budget} onChange={event=>updateForm({query:event.target.value})}/></Field>
        <Button type="submit" disabled={baseLocked||!caps?.retrieve_allowed||!form.query.trim()}>查看检索调用条件</Button>
      </form>
      {observation&&<div className="stack"><h3>召回片段 · {observation.passages.length} 条</h3>{observation.passages.map(item=><blockquote key={item.reference} style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{item.text}</blockquote>)}</div>}
      <div className="stack">
        <h3>生成发布报告</h3>
        <Field label="来源业务"><Select value={form.business} disabled={baseLocked||!caps?.prepare_publication_allowed} onChange={event=>updateForm({business:event.target.value,requirements:[]})}><option value="">请选择业务</option>{shown.businesses.map(item=><option value={item.business_id} key={item.business_id}>{item.business_name} · 修订 {item.business_revision}</option>)}</Select></Field>
        {shown.next!==null&&<Button variant="secondary" disabled={shown.busy} onClick={()=>void more()}>读取更多业务</Button>}
        {business&&<fieldset className="stack"><legend>选择本次要确认的知识需求</legend>{business.requirements.map(item=><Checkbox key={item.id} label={item.description} checked={form.requirements.includes(item.id)} disabled={baseLocked} onChange={event=>updateForm({requirements:event.target.checked?[...form.requirements,item.id]:form.requirements.filter(id=>id!==item.id)})}/>)}</fieldset>}
        <Button disabled={baseLocked||!caps?.prepare_publication_allowed||!business||!form.requirements.length} onClick={prepare}>验证原文并生成报告</Button>
      </div>
      {report&&exactReport&&<section className="stack" aria-label="发布报告">
        <h3>原文验证报告</h3><p>{report.business_name} · 业务修订 {report.business_revision} · 知识修订 {report.source_revision}</p>
        <Alert>请逐项确认原文是否覆盖业务需求。</Alert>
        <div className="stack" aria-label="逐来源验证方式">{report.fidelity.map(proof=><div className="resource-note" key={proof.source_id}>
          <strong>{sourceLabel(report,proof.source_id)}</strong>
          {proof.kind==='exact_bytes'?<p>解析片段与原文逐字节一致。</p>:<><p>解析仅省略已核验的结构换行；下方引用仍来自原始文件。原文 {proof.original_bytes} 字节，解析结果 {proof.extracted_bytes} 字节。</p><details><summary>映射凭据</summary><p style={{overflowWrap:'anywhere'}}>格式规则 {proof.policy}<br/>映射摘要 {proof.mapping_digest}</p></details></>}
        </div>)}</div>
        <details><summary>报告摘要与来源凭据</summary><p style={{overflowWrap:'anywhere'}}>报告 {report.id}<br/>报告摘要 {report.digest}<br/>来源摘要 {report.source_digest}</p></details>
        {report.requirements.map(requirement=>{const choice=choices[requirement.id]??{quotes:[],confirmed:false};return <div className="resource-note stack" key={requirement.id}>
          <h4>{requirement.description}</h4>
          <Field label={'选择支持原文：'+requirement.description}><Select value="" disabled={baseLocked||choice.quotes.length>=20} onChange={event=>{if(event.target.value&&!choice.quotes.includes(event.target.value))changeChoice(requirement.id,{quotes:[...choice.quotes,event.target.value],confirmed:false});}}><option value="">请选择原文片段</option>{report.quotes.filter(quote=>!choice.quotes.includes(quote.id)).map((quote,index)=><option value={quote.id} key={quote.id}>{sourceLabel(report,quote.source_id)} · 片段 {index+1} · {Array.from(quote.text).slice(0,100).join('')}</option>)}</Select></Field>
          {choice.quotes.map(id=>{const quote=report.quotes.find(item=>item.id===id);return quote&&<div key={id}><p className="muted">{sourceLabel(report,quote.source_id)}</p><blockquote style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{quote.text}</blockquote><details><summary>原文位置与摘要</summary><p style={{overflowWrap:'anywhere'}}>文件 {quote.file_id}<br/>UTF-8 字节范围 [{quote.start_byte}, {quote.end_byte})<br/>摘要 {quote.sha256}</p></details><Button variant="ghost" disabled={baseLocked} onClick={()=>changeChoice(requirement.id,{quotes:choice.quotes.filter(key=>key!==id),confirmed:false})}>移除此片段</Button></div>;})}
          <Checkbox label={'我已核对所选原文覆盖：'+requirement.description} checked={choice.confirmed} disabled={baseLocked||!choice.quotes.length} onChange={event=>changeChoice(requirement.id,{confirmed:event.target.checked})}/>
        </div>;})}
        <Button disabled={baseLocked||!caps?.publish_allowed||!allConfirmed} onClick={()=>setState(value=>({...value,publishOpen:true}))}>发布已确认的知识版本</Button>
      </section>}
      <Button variant="secondary" disabled={shown.busy} onClick={()=>void refresh()}>刷新检索与发布条件</Button>
    </div>
    <Modal open={shown.publishOpen} title="确认知识版本发布" onClose={()=>setState(value=>({...value,publishOpen:false}))}>
      {securityNotice}
      <p>将知识修订 {revision} 与已逐项确认的 {report?.requirements.length??0} 条需求覆盖记录发布到测试环境。</p><p style={{overflowWrap:'anywhere'}}>已审阅报告：{report?.digest}</p>
      <footer className="modal-footer"><Button variant="secondary" onClick={()=>setState(value=>({...value,publishOpen:false}))}>取消</Button><Button disabled={baseLocked||!allConfirmed||!caps?.publish_allowed} onClick={publish}>确认发布到测试环境</Button></footer>
    </Modal>
    <Modal open={!!shown.budget} title={shown.budget?.offer.purpose==='document_embedding'?'确认本次来源处理':'确认本次检索调用'} onClose={()=>setState(value=>({...value,budget:null}))}>
      {shown.budget&&budgetBounds&&<div className="stack">
        {shown.budget.offer.purpose==='document_embedding'?<p>将处理以下来源并调用向量模型，随后核实处理结果。</p>:<p>问题：{shown.budget.offer.query}</p>}<p>模型：{shown.budget.offer.model.name} · {shown.budget.offer.model.provider} / {shown.budget.offer.model.model_id} · 修订 {shown.budget.offer.model.revision}</p>
        <p>数据类别：{shown.budget.offer.classification}。来源：{shown.budget.offer.sources.map(item=>item.name).join('、')}</p>
        <details><summary>本次出网目标</summary>{shown.budget.offer.destinations.map(item=><p key={item.purpose} style={{overflowWrap:'anywhere'}}>{item.purpose==='engine'?'知识引擎':'模型服务'}：{item.endpoint}</p>)}</details>
        <p>计费上限使用 {shown.budget.offer.currency} 的最小货币单位；每词元按 {shown.budget.offer.rate_numerator}/{shown.budget.offer.rate_denominator} 计费并向上取整。以下条件只能收紧。</p>
        {(Object.keys(boundsLabels) as (keyof typeof boundsLabels)[]).map(key=><Field key={key} label={boundsLabels[key]+' · 预批上限 '+shown.budget!.offer.bounds[key]}><Input type="number" min={1} step={1} max={shown.budget!.offer.bounds[key]} value={Number.isFinite(budgetBounds[key])?budgetBounds[key]:''} onChange={event=>setBudgetBounds({...budgetBounds,[key]:event.target.value?Number(event.target.value):NaN})}/></Field>)}
        <Field label="预算有效期（UTC，可提前）"><Input value={budgetBounds.expires_at} onChange={event=>setBudgetBounds({...budgetBounds,expires_at:event.target.value})}/></Field>
        {!budgetValid&&<Alert tone="amber">请填写有效且不超过预批上限的条件。</Alert>}
        <footer className="modal-footer"><Button variant="secondary" onClick={()=>setState(value=>({...value,budget:null}))}>取消</Button><Button disabled={baseLocked||!budgetValid} onClick={confirmBudget}>{shown.budget.offer.purpose==='document_embedding'?'确认预算并处理来源':'确认预算并运行检索'}</Button></footer>
      </div>}
    </Modal>
  </Card>;
}
