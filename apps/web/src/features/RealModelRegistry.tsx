import {useCallback,useEffect,useRef,useState,useSyncExternalStore} from 'react';
import {accessToken} from '../data/access';
import {modelDisplay,modelError} from '../data/model-display';
import {DataError,HttpResponseError,type RecordModel} from '../data/contracts';
import {modelDeleteRefusals} from '../data/model-display';
import {PLAIN_HTTP_KEY_WARNING,plainHttpInstallation,secretEntryAllowed,ModelGovernanceClient,modelConfigurationIssues,defaultModelCallSettings,modelReasoningLabels,modelReasoningModes,type MetadataRecord,type ModelConfiguration,type ModelReasoning} from '../data/model-governance';
import {platform} from '../data/service';
import {plaintextRisk} from '../data/model-address';
import {credentialTargetAllows} from '../data/model-credentials';
import {readModelConnectionStatuses,type ModelConnectionStatus} from '../data/model-connection-status';
import {Alert,Button,Card,Checkbox,Disclosure,ErrorState,Field,Input,Modal,PageHeader,Select,Skeleton,Textarea} from '../ui/components';
import {navigate,useLocation} from '../ui/router';
import {ModelRegistryView} from './ModelRegistryView';
import {ModelApprovalStatus} from './ModelApprovalStatus';
import {emptyPricing,pricingFrom,pricingIssues,type PricingDraft} from './model-pricing';
import {ModelDefaultsCard} from './ModelDefaultsCard';
import {ModelEnableAction} from './ModelEnableAction';
import {KnowledgeSetupCard} from './KnowledgeSetupCard';
import {ModelFormConnection,unresolvedModelConnection} from './ModelFormConnection';
import {SavedModelKey} from './SavedModelKey';
import {useRuntimeRead} from './RuntimeInteraction';
import {withGuessedLocation,withoutPlaintextAcknowledgement,modelEndpointWarnings,plaintextRiskApplicable,applyModelProviderPreset,applyModelType,customModelProvider,detectModelType,reasoningConfigurable,followAutoName,modelProtocolLabel,initialModelConfiguration,initialModelReason,modelConnectionFieldErrors,modelConnectionIssues,modelProviderChoice,modelProviderHelp,modelProviderPresets} from './model-provider-presets';

const client=new ModelGovernanceClient(platform.http);
import './real-model-form.css';
export function RealModelRegistry({id}:{id?:string}){
  const generation=useSyncExternalStore(accessToken.subscribe,accessToken.snapshot,accessToken.snapshot);
  return <RegistrySession key={generation} id={id} generation={generation}/>;
}
function adapt(row:MetadataRecord<ModelConfiguration>):RecordModel{return {id:row.id,module:'models',name:row.configuration.name,status:row.disabled?'disabled':'Draft',description:'未验证模型草稿',revision:row.revision,updatedAt:row.updated_at,source:'api',fields:{...row.configuration,call_settings:row.configuration.call_settings?JSON.stringify(row.configuration.call_settings):'',embedding_dimensions:row.configuration.embedding_dimensions??'',reasoning:row.configuration.reasoning??'',credential_reference:row.configuration.credential_reference??'',credential_ref:row.configuration.credential_reference??'',health:'unverified',verified_capabilities:'[]',model_revision:row.revision},links:[]};}
export function RegistrySession({id,generation}:{id?:string;generation:number}){
  const location=useLocation(),gateway=new URLSearchParams(location.split('?')[1]).get('view')==='gateway';
  const availability=useSyncExternalStore(accessToken.subscribe,accessToken.availabilitySnapshot,accessToken.availabilitySnapshot);
  const available=useCallback(()=>{
    if(generation!==accessToken.snapshot()||availability!==accessToken.availabilitySnapshot())return false;
    const ready=accessToken.checkAvailability()&&!!accessToken.read();
    return ready&&generation===accessToken.snapshot()&&availability===accessToken.availabilitySnapshot();
  },[generation,availability]);
  const read=useCallback(async()=>{if(!available())throw new DataError('permission','登录状态已失效');const rows=await client.models();if(!available())throw new DataError('permission','登录状态已失效');return rows;},[available]),state=useRuntimeRead(read);
  const keptKey=generation+':'+availability;
  const kept=useRef<{key:string;rows?:MetadataRecord<ModelConfiguration>[];conns?:Record<string,ModelConnectionStatus>}>({key:keptKey});
  const [hiddenState,setHiddenState]=useState<{key:string;ids:string[]}>({key:keptKey,ids:[]});
  if(kept.current.key!==keptKey)kept.current={key:keptKey};
  if(state.data)kept.current.rows=state.data;
  const hidden=hiddenState.key===keptKey?hiddenState.ids:[];
  const baseRows=state.data??(state.loading?kept.current.rows:undefined);
  const filtered=useRef<{base?:MetadataRecord<ModelConfiguration>[];hidden:string;rows?:MetadataRecord<ModelConfiguration>[]}>({hidden:''});
  if(filtered.current.base!==baseRows||filtered.current.hidden!==hidden.join(','))filtered.current={base:baseRows,hidden:hidden.join(','),rows:baseRows&&hidden.length?baseRows.filter(row=>!hidden.includes(row.id)):baseRows};
  const rows=filtered.current.rows;
  const selectedId=id??new URLSearchParams(location.split('?')[1]).get('model')??'';
  const [editing,setEditing]=useState<MetadataRecord<ModelConfiguration>>();
  const selectedRef=useRef(selectedId),lastSelection=useRef(selectedId),saveSelection=useRef<string|undefined>(undefined),active=useRef(true);selectedRef.current=selectedId;
  useEffect(()=>{active.current=true;return()=>{active.current=false;};},[]);
  const connectionRun=useRef(0),currentRows=useRef(rows);currentRows.current=rows;
  const [connectionOverrides,setConnectionOverrides]=useState<Record<string,ModelConnectionStatus>>({});
  const readConnections=useCallback(()=>{
    const run=++connectionRun.current,rows=currentRows.current;
    return readModelConnectionStatuses(gateway?[]:rows??[],platform.http,()=>active.current&&run===connectionRun.current&&currentRows.current===rows&&available(),unresolvedModelConnection);
  },[rows,available,gateway]);
  const connections=useRuntimeRead(readConnections);
  if(connections.data)kept.current.conns=connections.data;
  const conns=connections.data??(connections.loading?kept.current.conns:undefined);
  const reloadConnections=()=>{connectionRun.current++;connections.reload();};
  const reload=()=>{setConnectionOverrides({});state.reload();reloadConnections();};
  const [form,setForm]=useState(initialModelConfiguration),[typeManual,setTypeManual]=useState(false),[reason,setReason]=useState(''),[modal,setModal]=useState<'edit'|'disable'|'delete'|''>('');
  const [busy,setBusy]=useState(false),[notice,setNotice]=useState(''),[error,setError]=useState('');
  // The editor dialog is one instance per opening: saving a new model must not remount it (no flash, no scroll jump).
  const [editorSession,setEditorSession]=useState(0),[autoTest,setAutoTest]=useState(false),[measured,setMeasured]=useState<number>();
  const [touched,setTouched]=useState<Partial<Record<keyof ModelConfiguration|'reason',boolean>>>({}),[submitted,setSubmitted]=useState(false);
  const saveLock=useRef<symbol|undefined>(undefined),secretInput=useRef<HTMLInputElement>(null);
  const [secretDirty,setSecretDirty]=useState(false);
  useEffect(()=>{
    let epoch=availability;
    const clear=()=>{const next=accessToken.availabilitySnapshot();if(next===epoch&&accessToken.isAvailable())return;epoch=next;
      if(secretInput.current)secretInput.current.value='';setSecretDirty(false);setBusy(false);connectionRun.current++;
    };
    const unsubscribe=accessToken.subscribe(clear);clear();return unsubscribe;
  },[]);
  const secureKey=secretEntryAllowed();
  const touch=(field:keyof ModelConfiguration|'reason')=>setTouched(previous=>({...previous,[field]:true}));
  const fieldErrors=modelConnectionFieldErrors(form);
  const visibleErrors=Object.fromEntries(Object.entries(fieldErrors).filter(([key])=>submitted||touched[key as keyof ModelConfiguration]));
  const advancedIssues=modelConfigurationIssues(form);
  const dimensionError=advancedIssues.find(issue=>issue.includes('维度'));
  const issues=[...modelConfigurationIssues(form),...modelConnectionIssues(form)];
  const [history,setHistory]=useState<MetadataRecord<ModelConfiguration>[]>([]);
  const [pricing,setPricing]=useState<PricingDraft>(emptyPricing);
  const feeIssues=pricingIssues(pricing,form.type);
  const selected=rows?.find(row=>row.id===selectedId);
  useEffect(()=>{
    if(lastSelection.current===selectedId)return;
    lastSelection.current=selectedId;
    if(saveSelection.current!==selectedId){setModal('');setEditing(undefined);setError('');setHistory([]);setEditorSession(n=>n+1);setAutoTest(false);}
    saveSelection.current=undefined;
  },[selectedId]);
  const select=(identity:string)=>{setModal('');setEditorSession(n=>n+1);setAutoTest(false);setEditing(undefined);setError('');setHistory([]);setNotice('');navigate('/settings/models?model='+encodeURIComponent(identity));};
  const historyRead=useCallback(async()=>{if(!selected||!available())return [];const rows=await client.history<ModelConfiguration>('model-registry',selected.id);return available()?rows:[];},[selected,available]);
  const revisions=useRuntimeRead(historyRead);
  const open=(record?:MetadataRecord<ModelConfiguration>)=>{setEditorSession(n=>n+1);setAutoTest(false);setMeasured(undefined);setTypeManual(false);setEditing(record);setForm(record?structuredClone(record.configuration):initialModelConfiguration());setReason(record?'':initialModelReason);setTouched({});setSubmitted(false);setError('');setHistory([]);setSecretDirty(false);setPricing(emptyPricing());setModal('edit');};
  const current=()=>active.current&&selectedRef.current===selectedId&&available()&&active.current&&selectedRef.current===selectedId;
  async function save(checkConnection=false){
    if(saveLock.current||!current())return;setSubmitted(true);
    if(modal==='disable'&&!reason.trim()||modal==='edit'&&(issues.length>0||feeIssues.length>0))return;
    const operation=Symbol(),credential=accessToken.credentialSnapshot();saveLock.current=operation;setBusy(true);setError('');
    // One click on 测试连接 = save, then the preflight and the single confirmation in the same dialog.
    if(checkConnection)setAutoTest(true);
    let unauthorized=false;
    // Keep only the refusal kind before credentialError redacts its transport status.
    const writer=new ModelGovernanceClient({request:async(path,method,body)=>{
      try{return await platform.http.request(path,method,body);}catch(error){unauthorized=error instanceof HttpResponseError&&error.status===401;throw error;}
    }});
    try{
      if(modal==='delete'&&editing){
        await writer.delete(editing,reason);
        if(!current())return;
        setHiddenState({key:keptKey,ids:[...hidden,editing.id]});setBusy(false);setModal('');setEditing(undefined);setReason('');navigate('/settings/models');setNotice('模型已删除：API 密钥已销毁，历史对话与用量记录保留。');state.reload();return;
      }
      const result=modal==='disable'&&editing?await writer.disable(editing,reason):await writer.saveConfiguration(form,secretInput.current?.value??'',editing,pricingFrom(pricing,form.type));
      if(!current())return;
      if(secretInput.current)secretInput.current.value='';setSecretDirty(false);setBusy(false);
      saveSelection.current=result.id;navigate('/settings/models?model='+encodeURIComponent(result.id));if(!available()||!active.current)return;setNotice('配置已保存；修订 '+result.revision+'。'+(checkConnection?'正在同页检查测试条件；请核对条件后确认一次连接测试。':'保存没有调用模型。'));
      if(modal==='edit'){setEditing(result);setForm(structuredClone(result.configuration));setSecretDirty(false);setModal('edit');}else setModal('');
      state.reload();
    }catch(e){setAutoTest(false);if(current()){if(unauthorized&&credential!==accessToken.credentialSnapshot())setError('本次保存的登录凭证已更新；普通输入已保留，请核对当前配置后再操作。');else if(e instanceof DataError&&e.code==='permission'){setModal('');setEditing(undefined);setForm(initialModelConfiguration());setHistory([]);setNotice(e.message);state.reload();}else if(e instanceof HttpResponseError&&e.reasonCode&&e.reasonCode in modelDeleteRefusals)setError(modelDeleteRefusals[e.reasonCode as keyof typeof modelDeleteRefusals]);else setError(e instanceof Error?e.message:'保存失败；输入已保留');}}
    finally{if(saveLock.current===operation){saveLock.current=undefined;if(current()){if(secretInput.current)secretInput.current.value='';setSecretDirty(false);setBusy(false);}}}
  }
  const connectionChanged=(status?:'pending'|'unknown'|'unavailable')=>{
    if(!current()||!editing)return;
    const key=editing.id+':'+editing.revision;
    setConnectionOverrides(previous=>{const next={...previous};if(status)next[key]={status,message:status==='pending'?'正在核对本次测试结果。':status==='unknown'?'本次确认结果待核实；旧测试结果不能代替本次确认，不会自动重发。':'无法读取当前连接状态，请重新加载；不会自动发起测试。'};else delete next[key];return next;});
    if(!status)reloadConnections();
  };
  const editorFooter=<><Button variant="secondary" disabled={busy} onClick={()=>setModal('')}>取消</Button><Button busy={busy} onClick={()=>void save()}>{modal==='disable'?'确认停用':modal==='delete'?'确认删除':'保存配置'}</Button></>;
  const unavailable=()=>setNotice('真实模型验证和网关接入尚未启用；本页只保存配置。');
  return <div className="model-registry-page"><PageHeader title="模型配置" description="管理模型与连接配置。" actions={<Button onClick={()=>open()}>新增模型</Button>}/>
    <KnowledgeSetupCard selected={selected}/>
    {notice&&<Alert>{modelError(notice)}</Alert>}
    {!gateway&&!selected&&!(state.loading&&!rows)&&selectedId&&<Alert>所选模型不可用或无权读取，请重新选择。</Alert>}
    {!gateway&&<ModelDefaultsCard models={rows} connections={{...conns,...connectionOverrides}}/>}
    {gateway?<Card title="网关状态"><Alert>真实网关尚未接入。</Alert><Button disabled>同步到网关</Button></Card>:<ModelRegistryView metadataOnly enableAction={selected?.disabled&&selected.configuration.environment==='TEST'?<ModelEnableAction key={generation+':'+selected.id+':'+selected.revision} row={selected} onChanged={()=>{if(current()){setNotice('模型已启用；请编辑配置并测试当前版本。');state.reload();revisions.reload();}}}/>:undefined} connectionStates={{...conns,...connectionOverrides}} records={(rows??[]).map(adapt)} loading={state.loading&&!rows} error={state.error??connections.error??(Object.values(conns??{}).some(value=>value.status==='unavailable')?'部分模型的连接状态读取失败；请重新加载，不会重新发送测试。':'')} onReload={reload} selected={selected?adapt(selected):undefined} onSelect={select} onTest={row=>open(rows?.find(item=>item.id===row.id))} onEdit={row=>open(rows?.find(item=>item.id===row.id))} onDelete={row=>{setEditing(rows?.find(item=>item.id===row.id));setReason('');setError('');setModal('delete');}} onImpact={row=>{setEditing(rows?.find(item=>item.id===row.id));setReason('');setError('');setModal('disable');}} onSynchronize={unavailable} busy={busy}/>}
    {!gateway&&selected&&<ModelApprovalStatus key={generation+':'+selected.id+':'+selected.revision} registryId={selected.id}/>}
    {!gateway&&selected&&<Card title="修订历史">{revisions.loading?<Skeleton/>:revisions.error?<ErrorState message={modelError(revisions.error)} onRetry={revisions.reload}/>:revisions.data?.map(row=><p key={row.selected_revision}>修订 {row.selected_revision} · {row.configuration.name} · {row.reason}</p>)}</Card>}
    <Modal key={editorSession} width={620} open={!!modal&&(!editing||editing.id===selectedId)} title={modal==='delete'?'删除模型':modal==='disable'?'模型停用影响':editing?'编辑模型配置':'新增模型'} dismissible={!busy} onClose={()=>{if(!busy)setModal('');}} footer={editorFooter}>
      <div className="model-config-form stack">
      {modal==='delete'?<Alert tone="red">删除后该模型的 API 密钥将被销毁，模型不再出现在列表和选择器中，也无法恢复。历史对话、用量与审计记录保留，仍显示原模型名称。被智能体使用、作为默认模型或知识库向量模型的模型不能删除。</Alert>:modal==='disable'?<Alert>停用后无法继续执行；历史修订和引用保留。</Alert>:<>

        <div className="model-config-fields"><ModelConnectionFields form={form} onChange={setForm} errors={visibleErrors} onBlur={touch} followName={!editing} detectType={!editing&&!typeManual} onTypeManual={()=>setTypeManual(true)}/></div>
        {form.type==='Embedding'&&<Field label="文本向量声明维度" hint="知识库启用需要；以供应商文档为准，或在测试连接通过后用检测到的维度。" error={submitted||touched.embedding_dimensions?dimensionError:undefined}><Input type="number" min={1} max={65536} step={1} value={form.embedding_dimensions??''} onBlur={()=>touch('embedding_dimensions')} onChange={e=>setForm({...form,embedding_dimensions:e.target.value===''?null:Number(e.target.value)})}/></Field>}
        {form.type==='Embedding'&&form.embedding_dimensions==null&&measured!==undefined&&<p className="muted" role="status">检测到向量维度 {measured}。<Button variant="secondary" onClick={()=>setForm({...form,embedding_dimensions:measured})}>填入</Button>（填入后保存配置生效）</p>}
        {editing&&<SavedModelKey key={generation+':'+editing.id+':'+editing.revision} row={editing} generation={generation} active={modal==='edit'} dirty={secretDirty||JSON.stringify(form)!==JSON.stringify(editing.configuration)} saving={busy} onReplace={()=>secretInput.current?.focus()}/>}
        <Field label="API 密钥（可选）" hint="留空保留原密钥；更换后需重新测试。"><input className="input" ref={secretInput} type="password" autoComplete="new-password" placeholder={editing?'留空保留；输入新密钥以更换':'输入 API 密钥'} maxLength={4096} disabled={!accessToken.isAvailable()||!secureKey||form.environment!=='TEST'||!!editing?.disabled||busy} onChange={()=>setSecretDirty(!!secretInput.current?.value)}/></Field>
        {!secureKey&&<Alert tone="amber">请通过可信 HTTPS 页面录入 API 密钥。</Alert>}{modelEndpointWarnings(form).map(text=><Alert key={text} tone="amber">{text}</Alert>)}{secureKey&&plainHttpInstallation()&&<Alert tone="amber">{PLAIN_HTTP_KEY_WARNING}</Alert>}
        {editing&&credentialTargetAllows(editing,'read')&&<ModelFormConnection key={generation+':'+editing.id} row={editing} generation={generation} active={modal==='edit'} saving={busy} autoTest={autoTest} onAutoTestDone={()=>setAutoTest(false)} onMeasured={setMeasured} onChanged={connectionChanged} onSaveForTest={()=>save(true)} onRevoked={async()=>{if(!current())return;const latest=(await client.models()).find(row=>row.id===editing.id);if(current()&&latest){setEditing(latest);setForm(structuredClone(latest.configuration));state.reload();setNotice('API 密钥已撤销并删除存储材料；可在当前表单输入新的密钥。');}}} dirty={secretDirty||JSON.stringify(form)!==JSON.stringify(editing.configuration)}/>}
        {!editing&&<><Button variant="secondary" disabled={busy} onClick={()=>void save(true)}>测试连接</Button><p className="muted">点击后先保存配置，再发送一次测试请求。</p></>}
        <div className="model-config-summary"><span>{form.type==='Chat'?'对话模型':modelDisplay(form.type)}{editing?' · '+modelDisplay(form.location):''}</span><span>连接状态见测试结果</span></div>
        <Disclosure title="高级设置">
          <div className="grid-2">
            
            <Field label="部署位置" hint="平台按地址解析到的是公网还是内网自动判断，无需选择；内网或本机地址可以用 HTTP。"><p className="muted">{editing&&editing.configuration.endpoint===form.endpoint?modelDisplay(editing.configuration.location)+'（已按地址判断）':'保存时按地址自动判断'}{form.allow_plaintext_public_http?' · 明文 HTTP（已确认风险）':''}</p></Field>
            {reasoningConfigurable(form)&&<Field label="推理参数（业务分析助手使用最高推理）" hint="业务分析助手调用时按此打开该模型的最高推理；选厂商预设会自动填写。未选择按“不支持推理”处理，业务分析的产出质量可能下降。"><Select value={form.reasoning??''} onChange={e=>{const next={...form};if(e.target.value==='')delete next.reasoning;else next.reasoning=e.target.value as ModelReasoning;setForm(next);}}><option value="">未选择（视为不支持推理）</option>{modelReasoningModes.map(mode=><option key={mode} value={mode}>{modelReasoningLabels[mode]}</option>)}</Select></Field>}
          </div>
          <p className="muted">接口协议：{modelProtocolLabel(form)}</p>
        </Disclosure>
        <Disclosure title="调用参数（可选，已有默认值）">
          <p className="muted">只影响这个模型的连接超时；输出长度由模型自身的上限决定。</p>
          <Field label="调用超时（秒）"><Input type="number" min={1} max={600} value={(form.call_settings??defaultModelCallSettings).timeout_seconds} onChange={e=>setForm({...form,call_settings:{...(form.call_settings??defaultModelCallSettings),timeout_seconds:Number(e.target.value)}})}/></Field>
          <p>修改后需重新测试连接。</p>
        </Disclosure>
        <Disclosure title="费用统计（可选）">
          <p className="muted">只用于统计费用；不填则按 0 记录，仍统计词元用量。单价单位：分 / 百万词元。</p>
          <Field label="币种"><Select value={pricing.currency} onChange={e=>setPricing({...pricing,currency:e.target.value as PricingDraft['currency']})}><option value="CNY">CNY 人民币</option><option value="USD">USD 美元</option></Select></Field>
          <Field label="输入单价"><Input type="number" min={0} max={1000000000} value={pricing.input} onChange={e=>setPricing({...pricing,input:e.target.value})}/></Field>
          {form.type==='Chat'&&<Field label="输出单价"><Input type="number" min={0} max={1000000000} value={pricing.output} onChange={e=>setPricing({...pricing,output:e.target.value})}/></Field>}
          <Field label="价格依据（可选）" hint="例如官方价目版本或合同条款"><Input value={pricing.basis} maxLength={200} onChange={e=>setPricing({...pricing,basis:e.target.value})}/></Field>
        </Disclosure>
        {submitted&&feeIssues.length>0&&<Alert tone="red">{feeIssues.join('；')}</Alert>}
        {submitted&&advancedIssues.length>0&&<Alert tone="red">{advancedIssues.join('；')}</Alert>}
      </>}
      {modal==='delete'&&<Field label="删除原因（可选）"><Textarea maxLength={500} value={reason} onChange={e=>setReason(e.target.value)}/></Field>}
      {modal==='disable'&&<Field label="变更说明" required error={(submitted||touched.reason)&&!reason.trim()?'请填写本次修改的原因':undefined}><Textarea maxLength={500} value={reason} onBlur={()=>touch('reason')} onChange={e=>setReason(e.target.value)}/></Field>}
      {error&&<Alert tone="red">{modelError(error)}</Alert>}
      {!!history.length&&<Alert>服务器当前修订 {history.at(-1)?.selected_revision}；原输入保留，请关闭后重新选择当前配置并核对。</Alert>}
      {error&&editing&&<Button variant="secondary" onClick={async()=>{if(!current())return;try{const rows=await client.history<ModelConfiguration>('model-registry',editing.id);if(current())setHistory(rows);}catch{if(current())setError('读取当前修订失败；输入已保留，请稍后重试。');}}}>读取当前修订并保留输入</Button>}
      </div>

    </Modal>
  </div>;
}

export function ModelConnectionFields({form,onChange:apply,errors={},onBlur=()=>{},followName=false,detectType=false,onTypeManual=()=>{}}:{form:ModelConfiguration;onChange:(form:ModelConfiguration)=>void;errors?:Partial<Record<keyof ModelConfiguration,string>>;onBlur?:(field:keyof ModelConfiguration)=>void;followName?:boolean;detectType?:boolean;onTypeManual?:()=>void}){
  const choice=modelProviderChoice(form.provider),help=modelProviderHelp(form.provider,form.type);
  const onChange=(next:ModelConfiguration)=>{
    // A new form follows the model ID for the type until the admin picks a type by hand.
    const typed=detectType&&next.model_id!==form.model_id?applyModelType(next,detectModelType(next.model_id)):next;
    apply(withGuessedLocation(followName?followAutoName(form,typed):typed));
  };
  return <>
    <Field label="模型供应商" required><Select value={choice} onChange={event=>onChange(applyModelProviderPreset(form,event.target.value))}>{modelProviderPresets.map(item=><option key={item.value} value={item.value}>{item.label}</option>)}<option value={customModelProvider}>自定义 / 保留既有供应商</option></Select></Field>
    {choice===customModelProvider&&<Field label="自定义供应商 / 兼容协议" required hint="保留既有标识。" error={errors.provider}><Input maxLength={80} autoComplete="off" value={form.provider} onBlur={()=>onBlur('provider')} onChange={event=>onChange({...form,provider:event.target.value})}/></Field>}
    <Field label="模型 ID" required error={errors.model_id}><Input maxLength={200} autoComplete="off" placeholder={help.modelExample} value={form.model_id} onBlur={()=>onBlur('model_id')} onChange={event=>onChange({...form,model_id:event.target.value})}/></Field>
    <Field label="模型类型" hint="新建时按模型 ID 自动识别，可手动修改。"><Select value={form.type} onChange={event=>{onTypeManual();const next=applyModelType(form,event.target.value as ModelConfiguration['type']);apply(followName?followAutoName(form,next):next);}}>{(['Chat','Embedding','Vision','Reranker'] as const).map(type=><option key={type} value={type}>{modelDisplay(type)}</option>)}</Select></Field>
    <Field label="显示名称" required error={errors.name}><Input maxLength={160} value={form.name} onBlur={()=>onBlur('name')} onChange={event=>onChange({...form,name:event.target.value})}/></Field>
    <Field label="API 地址" required hint={help.hint} error={errors.endpoint}><Input type="url" maxLength={2048} autoComplete="off" placeholder={help.endpointExample} value={form.endpoint} onBlur={()=>onBlur('endpoint')} onChange={event=>onChange({...form,endpoint:event.target.value})}/></Field>
    {plaintextRiskApplicable(form)&&<Alert tone="amber">{plaintextRisk(form.endpoint)==='public'?'该地址是公网 HTTP：API 密钥和对话内容会以明文在公网上传输。':'HTTP 地址：若它在保存时解析到公网地址，API 密钥和对话内容会以明文在公网上传输；解析到内网地址时无需勾选。'}建议改用 HTTPS；确实无法提供 HTTPS 时，勾选下方确认后可以保存使用，确认会记入修订历史。<Checkbox label="我了解风险，仍使用 HTTP" checked={form.allow_plaintext_public_http===true} onChange={event=>onChange(event.target.checked?{...form,allow_plaintext_public_http:true}:withoutPlaintextAcknowledgement(form))}/></Alert>}
    <details className="model-config-help"><summary>如何确认型号和地址？</summary><p>型号以供应商文档为准；地址请勿包含凭据或查询参数。</p></details>
  </>;
}
