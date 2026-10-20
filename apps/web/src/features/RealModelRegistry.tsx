import {useCallback,useEffect,useRef,useState,useSyncExternalStore} from 'react';
import {accessToken} from '../data/access';
import {modelDisplay,modelError} from '../data/model-display';
import {DataError,HttpResponseError,type RecordModel} from '../data/contracts';
import {ModelGovernanceClient,modelConfigurationIssues,defaultModelCallSettings,type MetadataRecord,type ModelConfiguration} from '../data/model-governance';
import {platform} from '../data/service';
import {credentialTargetAllows} from '../data/model-credentials';
import {readModelConnectionStatuses,type ModelConnectionStatus} from '../data/model-connection-status';
import {Alert,Button,Card,Disclosure,ErrorState,Field,Input,Modal,PageHeader,Select,Skeleton,Textarea} from '../ui/components';
import {Link,navigate,useLocation} from '../ui/router';
import {ModelRegistryView} from './ModelRegistryView';
import {ModelEnableAction} from './ModelEnableAction';
import {ModelFormConnection,unresolvedModelConnection} from './ModelFormConnection';
import {SavedModelKey} from './SavedModelKey';
import {useRuntimeRead} from './RuntimeInteraction';
import {applyModelProviderPreset,customModelProvider,initialModelConfiguration,initialModelReason,modelConnectionFieldErrors,modelConnectionIssues,modelProviderChoice,modelProviderHelp,modelProviderPresets} from './model-provider-presets';

const client=new ModelGovernanceClient(platform.http);
import './real-model-form.css';
export function ModelSettingsNavigation({policy=false}:{policy?:boolean}){return <nav className="security-module-tabs" aria-label="模型设置"><Link className={!policy?'active':''} href="/settings/models">模型配置</Link><Link className={policy?'active':''} href="/settings/model-policy">平台模型策略</Link><Link href="/settings/models?view=gateway">网关状态</Link></nav>;}
export function RealModelRegistry({id}:{id?:string}){
  const generation=useSyncExternalStore(accessToken.subscribe,accessToken.snapshot,accessToken.snapshot);
  return <RegistrySession key={generation} id={id} generation={generation}/>;
}
function adapt(row:MetadataRecord<ModelConfiguration>):RecordModel{return {id:row.id,module:'models',name:row.configuration.name,status:row.disabled?'disabled':'Draft',description:'未验证模型草稿',revision:row.revision,updatedAt:row.updated_at,source:'api',fields:{...row.configuration,call_settings:row.configuration.call_settings?JSON.stringify(row.configuration.call_settings):'',embedding_dimensions:row.configuration.embedding_dimensions??'',credential_reference:row.configuration.credential_reference??'',credential_ref:row.configuration.credential_reference??'',health:'unverified',verified_capabilities:'[]',model_revision:row.revision},links:[]};}
export function RegistrySession({id,generation}:{id?:string;generation:number}){
  const location=useLocation(),gateway=new URLSearchParams(location.split('?')[1]).get('view')==='gateway';
  const availability=useSyncExternalStore(accessToken.subscribe,accessToken.availabilitySnapshot,accessToken.availabilitySnapshot);
  const available=useCallback(()=>{
    if(generation!==accessToken.snapshot()||availability!==accessToken.availabilitySnapshot())return false;
    const ready=accessToken.checkAvailability()&&!!accessToken.read();
    return ready&&generation===accessToken.snapshot()&&availability===accessToken.availabilitySnapshot();
  },[generation,availability]);
  const read=useCallback(async()=>{if(!available())throw new DataError('permission','登录状态已失效');const rows=await client.models();if(!available())throw new DataError('permission','登录状态已失效');return rows;},[available]),state=useRuntimeRead(read);
  const selectedId=id??new URLSearchParams(location.split('?')[1]).get('model')??'';
  const [editing,setEditing]=useState<MetadataRecord<ModelConfiguration>>();
  const selectedRef=useRef(selectedId),lastSelection=useRef(selectedId),saveSelection=useRef<string|undefined>(undefined),active=useRef(true);selectedRef.current=selectedId;
  useEffect(()=>{active.current=true;return()=>{active.current=false;};},[]);
  const connectionRun=useRef(0),currentRows=useRef(state.data);currentRows.current=state.data;
  const [connectionOverrides,setConnectionOverrides]=useState<Record<string,ModelConnectionStatus>>({});
  const readConnections=useCallback(()=>{
    const run=++connectionRun.current,rows=state.data;
    return readModelConnectionStatuses(gateway?[]:rows??[],platform.http,()=>active.current&&run===connectionRun.current&&currentRows.current===rows&&available(),unresolvedModelConnection);
  },[state.data,available,gateway]);
  const connections=useRuntimeRead(readConnections);
  const reloadConnections=()=>{connectionRun.current++;connections.reload();};
  const reload=()=>{setConnectionOverrides({});state.reload();reloadConnections();};
  const [form,setForm]=useState(initialModelConfiguration),[reason,setReason]=useState(''),[modal,setModal]=useState<'edit'|'disable'|''>('');
  const [busy,setBusy]=useState(false),[notice,setNotice]=useState(''),[error,setError]=useState('');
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
  const secureKey=typeof window!=='undefined'&&window.isSecureContext&&window.location.protocol==='https:';
  const touch=(field:keyof ModelConfiguration|'reason')=>setTouched(previous=>({...previous,[field]:true}));
  const fieldErrors=modelConnectionFieldErrors(form);
  const visibleErrors=Object.fromEntries(Object.entries(fieldErrors).filter(([key])=>submitted||touched[key as keyof ModelConfiguration]));
  const advancedIssues=modelConfigurationIssues(form);
  const dimensionError=advancedIssues.find(issue=>issue.includes('维度'));
  const issues=[...modelConfigurationIssues(form),...modelConnectionIssues(form)];
  const [history,setHistory]=useState<MetadataRecord<ModelConfiguration>[]>([]);
  const selected=state.data?.find(row=>row.id===selectedId);
  useEffect(()=>{
    if(lastSelection.current===selectedId)return;
    lastSelection.current=selectedId;
    if(saveSelection.current!==selectedId){setModal('');setEditing(undefined);setError('');setHistory([]);}
    saveSelection.current=undefined;
  },[selectedId]);
  const select=(identity:string)=>{setModal('');setEditing(undefined);setError('');setHistory([]);setNotice('');navigate('/settings/models?model='+encodeURIComponent(identity));};
  const historyRead=useCallback(async()=>{if(!selected||!available())return [];const rows=await client.history<ModelConfiguration>('model-registry',selected.id);return available()?rows:[];},[selected,available]);
  const revisions=useRuntimeRead(historyRead);
  const open=(record?:MetadataRecord<ModelConfiguration>)=>{setEditing(record);setForm(record?structuredClone(record.configuration):initialModelConfiguration());setReason(record?'':initialModelReason);setTouched({});setSubmitted(false);setError('');setHistory([]);setSecretDirty(false);setModal('edit');};
  const current=()=>active.current&&selectedRef.current===selectedId&&available()&&active.current&&selectedRef.current===selectedId;
  async function save(checkConnection=false){
    if(saveLock.current||!current())return;setSubmitted(true);
    if(modal==='disable'&&!reason.trim()||modal==='edit'&&issues.length>0)return;
    const operation=Symbol(),credential=accessToken.credentialSnapshot();saveLock.current=operation;setBusy(true);setError('');
    let unauthorized=false;
    // Keep only the refusal kind before credentialError redacts its transport status.
    const writer=new ModelGovernanceClient({request:async(path,method,body)=>{
      try{return await platform.http.request(path,method,body);}catch(error){unauthorized=error instanceof HttpResponseError&&error.status===401;throw error;}
    }});
    try{
      const result=modal==='disable'&&editing?await writer.disable(editing,reason):await writer.saveConfiguration(form,secretInput.current?.value??'',editing);
      if(!current())return;
      if(secretInput.current)secretInput.current.value='';setSecretDirty(false);setBusy(false);
      saveSelection.current=result.id;navigate('/settings/models?model='+encodeURIComponent(result.id));if(!available()||!active.current)return;setNotice('配置已保存；修订 '+result.revision+'。'+(checkConnection?'正在同页检查测试条件；请核对条件后确认一次连接测试。':'保存没有调用模型。'));
      if(modal==='edit'){setEditing(result);setForm(structuredClone(result.configuration));setSecretDirty(false);setModal('edit');}else setModal('');
      state.reload();
    }catch(e){if(current()){if(unauthorized&&credential!==accessToken.credentialSnapshot())setError('本次保存的登录凭证已更新；普通输入已保留，请核对当前配置后再操作。');else if(e instanceof DataError&&e.code==='permission'){setModal('');setEditing(undefined);setForm(initialModelConfiguration());setHistory([]);setNotice(e.message);state.reload();}else setError(e instanceof Error?e.message:'保存失败；输入已保留');}}
    finally{if(saveLock.current===operation){saveLock.current=undefined;if(current()){if(secretInput.current)secretInput.current.value='';setSecretDirty(false);setBusy(false);}}}
  }
  const connectionChanged=(status?:'pending'|'unknown'|'unavailable')=>{
    if(!current()||!editing)return;
    const key=editing.id+':'+editing.revision;
    setConnectionOverrides(previous=>{const next={...previous};if(status)next[key]={status,message:status==='pending'?'正在核对本次测试结果。':status==='unknown'?'本次确认结果待核实；旧测试结果不能代替本次确认，不会自动重发。':'无法读取当前连接状态，请重新加载；不会自动发起测试。'};else delete next[key];return next;});
    if(!status)reloadConnections();
  };
  const editorFooter=<><Button variant="secondary" disabled={busy} onClick={()=>setModal('')}>取消</Button><Button busy={busy} onClick={()=>void save()}>{modal==='disable'?'确认停用':'保存配置'}</Button></>;
  const unavailable=()=>setNotice('真实模型验证和网关接入尚未启用；本页只保存配置。');
  return <div className="model-registry-page"><PageHeader title="模型配置" description="管理模型配置和不可变修订；保存不会调用模型。" actions={<Button onClick={()=>open()}>新增模型</Button>}/><ModelSettingsNavigation/>
    <Alert>在新增或编辑配置中填写可选 API 密钥，保存后点击“测试连接”。保存配置不会调用模型；只有精确配置的成功结果和当前安全条件均满足时才可调用。</Alert>{notice&&<Alert>{modelError(notice)}</Alert>}
    {!gateway&&!selected&&!state.loading&&<Alert>{selectedId?'所选模型不可用或无权读取；请重新选择，不会自动切换到其他模型。':'请先点击模型名称或所在行选择模型，再操作详情、API 密钥和连接测试。'}</Alert>}
    {gateway?<Card title="网关状态"><Alert>尚未接入真实网关；没有连通或健康证明。</Alert><Button disabled>同步到网关</Button></Card>:<ModelRegistryView metadataOnly enableAction={selected?.disabled&&selected.configuration.environment==='TEST'?<ModelEnableAction key={generation+':'+selected.id+':'+selected.revision} row={selected} onChanged={()=>{if(current()){setNotice('模型已启用；请编辑配置并测试当前版本。');state.reload();revisions.reload();}}}/>:undefined} connectionStates={{...connections.data,...connectionOverrides}} records={(state.data??[]).map(adapt)} loading={state.loading} error={state.error??connections.error??(Object.values(connections.data??{}).some(value=>value.status==='unavailable')?'部分模型的连接状态读取失败；请重新加载，不会重新发送测试。':'')} onReload={reload} selected={selected?adapt(selected):undefined} onSelect={select} onTest={row=>open(state.data?.find(item=>item.id===row.id))} onEdit={row=>open(state.data?.find(item=>item.id===row.id))} onImpact={row=>{setEditing(state.data?.find(item=>item.id===row.id));setReason('');setError('');setModal('disable');}} onSynchronize={unavailable} busy={busy}/>}
    {!gateway&&selected&&<Card title="修订历史">{revisions.loading?<Skeleton/>:revisions.error?<ErrorState message={modelError(revisions.error)} onRetry={revisions.reload}/>:revisions.data?.map(row=><p key={row.selected_revision}>修订 {row.selected_revision} · {row.configuration.name} · {row.reason}</p>)}</Card>}
    <Modal key={editing?.id??'new'} width={620} open={!!modal&&(!editing||editing.id===selectedId)} title={modal==='disable'?'模型停用影响':editing?'编辑模型配置':'新增模型'} dismissible={!busy} onClose={()=>{if(!busy)setModal('');}} footer={editorFooter}>
      <div className="model-config-form stack">
      {modal==='disable'?<Alert>停用后当前引用不可用于后续执行。原配置、修订与引用记录保留；完整依赖统计尚未接入。</Alert>:<>
        <p className="muted model-config-intro">保存配置后可在此测试；API 密钥可稍后补充。</p>
        <div className="model-config-fields"><ModelConnectionFields form={form} onChange={setForm} errors={visibleErrors} onBlur={touch}/></div>
        <Field label="协议" hint="仅此适配器已实现；供应商型号还须与批准的服务器配置精确匹配。"><Select disabled value={form.provider==='DeepSeek'?'deepseek-chat/1':'unsupported'}><option value="deepseek-chat/1">DeepSeek Chat · deepseek-chat/1</option><option value="unsupported">尚未支持此协议（仅保存配置）</option></Select></Field>
        {editing&&<SavedModelKey key={generation+':'+editing.id+':'+editing.revision} row={editing} generation={generation} active={modal==='edit'} dirty={secretDirty||JSON.stringify(form)!==JSON.stringify(editing.configuration)} saving={busy} onReplace={()=>secretInput.current?.focus()}/>}
        <Field label="API 密钥（可选）" hint="更换输入框始终为空；留空保留服务端已保存的密钥，输入新值后旧测试结果立即失效。"><input className="input" ref={secretInput} type="password" autoComplete="new-password" placeholder={editing?'留空保留；输入新密钥以更换':'输入 API 密钥'} maxLength={4096} disabled={!accessToken.isAvailable()||!secureKey||form.environment!=='TEST'||!!editing?.disabled||busy} onChange={()=>setSecretDirty(!!secretInput.current?.value)}/></Field>
        {!secureKey&&<Alert tone="amber">请通过可信 HTTPS 页面录入 API 密钥。</Alert>}
        {editing&&credentialTargetAllows(editing,'read')&&<ModelFormConnection key={generation+':'+editing.id+':'+editing.revision} row={editing} generation={generation} active={modal==='edit'} saving={busy} onChanged={connectionChanged} onSaveForTest={()=>save(true)} onRevoked={async()=>{if(!current())return;const latest=(await client.models()).find(row=>row.id===editing.id);if(current()&&latest){setEditing(latest);setForm(structuredClone(latest.configuration));state.reload();setNotice('API 密钥已撤销并删除存储材料；可在当前表单输入新的密钥。');}}} dirty={secretDirty||JSON.stringify(form)!==JSON.stringify(editing.configuration)}/>}
        {!editing&&<><Button variant="secondary" disabled={busy} onClick={()=>void save(true)}>测试连接</Button><p className="muted">点击先保存并检查当前配置；显示目标和费用后，由您确认发送一次测试。</p></>}
        <div className="model-config-summary"><span>{modelDisplay(form.environment)} · {form.type==='Chat'?'对话模型':modelDisplay(form.type)} · {modelDisplay(form.location)}</span><span>配置草稿 · 连接结果见测试状态</span></div>
        <Disclosure title="高级设置（环境、模型类型）">
          <div className="grid-2">
            <Field label="运行环境" hint="创建后不可更改；临时 API 密钥仅适用于测试环境。"><Select disabled={!!editing} value={form.environment} onChange={e=>setForm({...form,environment:e.target.value as ModelConfiguration['environment']})}><option value="TEST">测试环境</option><option value="PROD">生产环境</option></Select></Field>
            <Field label="部署位置"><Select value={form.location} onChange={e=>setForm({...form,location:e.target.value as ModelConfiguration['location']})}><option value="cloud">云端</option><option value="local">本地</option></Select></Field>
            <Field label="模型类型" hint="此处仅声明类型，不代表能力已验证。"><Select value={form.type} onChange={e=>{const next={...form,type:e.target.value as ModelConfiguration['type']};if(next.type!=='Embedding')delete next.embedding_dimensions;setForm(next);}}>{['Chat','Embedding','Vision','Reranker'].map(type=><option key={type} value={type}>{modelDisplay(type)}</option>)}</Select></Field>
            {form.type==='Embedding'&&<Field label="文本向量声明维度" hint="可留空；以供应商文档为准。" error={submitted||touched.embedding_dimensions?dimensionError:undefined}><Input type="number" min={1} max={65536} step={1} value={form.embedding_dimensions??''} onBlur={()=>touch('embedding_dimensions')} onChange={e=>setForm({...form,embedding_dimensions:e.target.value===''?null:Number(e.target.value)})}/></Field>}
          </div>
          <p className="muted">当前真实测试适配器仅有 deepseek-chat/1；选择其他供应商、模型类型或兼容协议不会新增支持。供应商、型号、预算与内容仍需独立准入。</p>
        </Disclosure>
        <Disclosure title="调用策略（已有默认值，可按需修改）">
          <p className="muted">随配置保存并自动绑定当前版本。服务器批准的限额会进一步收紧这些参数；价格、付款预算和外发许可由部署统一配置。</p>
          <Field label="调用超时（秒）"><Input type="number" min={1} max={120} value={(form.call_settings??defaultModelCallSettings).timeout_seconds} onChange={e=>setForm({...form,call_settings:{...(form.call_settings??defaultModelCallSettings),timeout_seconds:Number(e.target.value)}})}/></Field>
          <Field label="最大输出词元数"><Input type="number" min={1} max={393216} value={(form.call_settings??defaultModelCallSettings).max_output_tokens} onChange={e=>setForm({...form,call_settings:{...(form.call_settings??defaultModelCallSettings),max_output_tokens:Number(e.target.value)}})}/></Field>
          <p>当前适配器：非流式输出 · 自动重试 0 次。修改策略后需重新测试。</p>
        </Disclosure>
        {form.environment==='PROD'&&<Alert tone="amber">生产环境仅保存配置草稿；不支持下一步测试环境临时 API 密钥。</Alert>}
        {submitted&&advancedIssues.length>0&&<Alert tone="red">{advancedIssues.join('；')}</Alert>}
      </>}
      {modal==='disable'&&<Field label="变更说明" required error={(submitted||touched.reason)&&!reason.trim()?'请填写本次修改的原因':undefined}><Textarea maxLength={500} value={reason} onBlur={()=>touch('reason')} onChange={e=>setReason(e.target.value)}/></Field>}
      {error&&<Alert tone="red">{modelError(error)}</Alert>}
      {!!history.length&&<Alert>服务器当前修订 {history.at(-1)?.selected_revision}；原输入保留，请关闭后重新选择当前配置并核对。</Alert>}
      {error&&editing&&<Button variant="secondary" onClick={async()=>{if(!current())return;try{const rows=await client.history<ModelConfiguration>('model-registry',editing.id);if(current())setHistory(rows);}catch{if(current())setError('读取当前修订失败；输入已保留，请稍后重试。');}}}>读取当前修订并保留输入</Button>}
      </div>

    </Modal>
  </div>;
}

export function ModelConnectionFields({form,onChange,errors={},onBlur=()=>{}}:{form:ModelConfiguration;onChange:(form:ModelConfiguration)=>void;errors?:Partial<Record<keyof ModelConfiguration,string>>;onBlur?:(field:keyof ModelConfiguration)=>void}){
  const choice=modelProviderChoice(form.provider),help=modelProviderHelp(form.provider);
  return <>
    <Field label="模型供应商" required><Select value={choice} onChange={event=>onChange(applyModelProviderPreset(form,event.target.value))}>{modelProviderPresets.map(item=><option key={item.value} value={item.value}>{item.label}</option>)}<option value={customModelProvider}>自定义 / 保留既有供应商</option></Select></Field>
    {choice===customModelProvider&&<Field label="自定义供应商 / 兼容协议" required hint="保留既有标识；不会新增协议适配器。" error={errors.provider}><Input maxLength={80} autoComplete="off" value={form.provider} onBlur={()=>onBlur('provider')} onChange={event=>onChange({...form,provider:event.target.value})}/></Field>}
    <Field label="模型 ID" required error={errors.model_id}><Input maxLength={200} autoComplete="off" placeholder={help.modelExample} value={form.model_id} onBlur={()=>onBlur('model_id')} onChange={event=>onChange({...form,model_id:event.target.value})}/></Field>
    <Field label="显示名称" required error={errors.name}><Input maxLength={160} value={form.name} onBlur={()=>onBlur('name')} onChange={event=>onChange({...form,name:event.target.value})}/></Field>
    <Field label="API 地址" required hint={help.hint} error={errors.endpoint}><Input type="url" maxLength={2048} autoComplete="off" placeholder={help.endpointExample} value={form.endpoint} onBlur={()=>onBlur('endpoint')} onChange={event=>onChange({...form,endpoint:event.target.value})}/></Field>
    <details className="model-config-help"><summary>如何确认型号和地址？</summary><p>型号以供应商控制台为准；示例不是已选定型号，也不代表平台验证结果。地址不能包含 API 密钥、账号密码或查询参数。选择只记录配置声明，不授予连接或调用资格。自定义地址不会自动写入或覆盖。</p></details>
  </>;
}
