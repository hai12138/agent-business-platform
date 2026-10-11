import {useCallback,useEffect,useRef,useState,useSyncExternalStore} from 'react';
import {accessToken} from '../data/access';
import {DataError,type RecordModel} from '../data/contracts';
import {ModelGovernanceClient,modelConfigurationIssues,type MetadataRecord,type ModelConfiguration} from '../data/model-governance';
import {platform} from '../data/service';
import {credentialTargetAllows} from '../data/model-credentials';
import {Alert,Button,Card,Disclosure,ErrorState,Field,Input,Modal,PageHeader,Select,Skeleton,Textarea} from '../ui/components';
import {Link,navigate,useLocation} from '../ui/router';
import {ModelRegistryView} from './ModelRegistryView';
import {ModelEnableAction} from './ModelEnableAction';
import {RealModelCredentials} from './RealModelCredentials';
import {useRuntimeRead} from './RuntimeInteraction';
import {applyModelProviderPreset,customModelProvider,initialModelConfiguration,initialModelReason,modelConnectionFieldErrors,modelConnectionIssues,modelProviderChoice,modelProviderHelp,modelProviderPresets} from './model-provider-presets';

const client=new ModelGovernanceClient(platform.http);
import './real-model-form.css';
export function ModelSettingsNavigation({policy=false}:{policy?:boolean}){return <nav className="security-module-tabs" aria-label="模型设置"><Link className={!policy?'active':''} href="/settings/models">模型配置</Link><Link className={policy?'active':''} href="/settings/model-policy">平台模型策略</Link><Link href="/settings/models?view=gateway">网关状态</Link></nav>;}
export function RealModelRegistry({id}:{id?:string}){
  const generation=useSyncExternalStore(accessToken.subscribe,accessToken.snapshot,accessToken.snapshot);
  return <RegistrySession key={generation} id={id} generation={generation}/>;
}
function adapt(row:MetadataRecord<ModelConfiguration>):RecordModel{return {id:row.id,module:'models',name:row.configuration.name,status:row.disabled?'disabled':'Draft',description:'未验证模型草稿',revision:row.revision,updatedAt:row.updated_at,source:'api',fields:{...row.configuration,embedding_dimensions:row.configuration.embedding_dimensions??'',credential_reference:row.configuration.credential_reference??'',credential_ref:row.configuration.credential_reference??'',health:'unverified',verified_capabilities:'[]',model_revision:row.revision},links:[]};}
export function RegistrySession({id,generation}:{id?:string;generation:number}){
  const location=useLocation(),gateway=new URLSearchParams(location.split('?')[1]).get('view')==='gateway';
  const read=useCallback(()=>client.models(),[]),state=useRuntimeRead(read);
  const selectedId=id??new URLSearchParams(location.split('?')[1]).get('model')??'';
  const [editing,setEditing]=useState<MetadataRecord<ModelConfiguration>>();
  const selectedRef=useRef(selectedId),lastSelection=useRef(selectedId),saveSelection=useRef<string|undefined>(undefined),active=useRef(true);selectedRef.current=selectedId;
  useEffect(()=>{active.current=true;return()=>{active.current=false;};},[]);
  const [form,setForm]=useState(initialModelConfiguration),[reason,setReason]=useState(''),[modal,setModal]=useState<'edit'|'disable'|'credential'|''>('');
  const [busy,setBusy]=useState(false),[notice,setNotice]=useState(''),[error,setError]=useState('');
  const [referenceConfirmed,setReferenceConfirmed]=useState(false),[touched,setTouched]=useState<Partial<Record<keyof ModelConfiguration|'reason',boolean>>>({}),[submitted,setSubmitted]=useState(false);
  const saveLock=useRef(false);
  const touch=(field:keyof ModelConfiguration|'reason')=>setTouched(previous=>({...previous,[field]:true}));
  const fieldErrors=modelConnectionFieldErrors(form);
  const visibleErrors=Object.fromEntries(Object.entries(fieldErrors).filter(([key])=>submitted||touched[key as keyof ModelConfiguration]));
  const advancedIssues=modelConfigurationIssues(form);
  const referenceError=advancedIssues.find(issue=>issue.includes('credential://'));
  const dimensionError=advancedIssues.find(issue=>issue.includes('维度'));
  const referenceChanged=!!editing&&form.credential_reference!==editing.configuration.credential_reference;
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
  const historyRead=useCallback(()=>selected?client.history<ModelConfiguration>('model-registry',selected.id):Promise.resolve([]),[selected]);
  const revisions=useRuntimeRead(historyRead);
  const open=(record?:MetadataRecord<ModelConfiguration>)=>{setEditing(record);setForm(record?structuredClone(record.configuration):initialModelConfiguration());setReason(record?'':initialModelReason);setTouched({});setSubmitted(false);setError('');setHistory([]);setReferenceConfirmed(false);setModal('edit');};
  const current=()=>active.current&&generation===accessToken.snapshot()&&selectedRef.current===selectedId;
  async function save(){
    if(saveLock.current||!current())return;setSubmitted(true);
    if(!reason.trim()||(modal==='edit'&&(issues.length>0||referenceChanged&&!referenceConfirmed)))return;
    saveLock.current=true;setBusy(true);setError('');
    try{
      const result=modal==='disable'&&editing?await client.disable(editing,reason):await client.save('model-registry',form,reason,editing);
      if(!current())return;
      saveSelection.current=result.id;navigate('/settings/models?model='+encodeURIComponent(result.id));setNotice('配置已保存；修订 '+result.revision+'，未验证、不可运行。保存不会调用模型。');
      if(modal==='edit'&&!editing&&credentialTargetAllows(result,'read')){setEditing(result);setModal('credential');}else setModal('');
      state.reload();
    }catch(e){if(current()){if(e instanceof DataError&&e.code==='permission'){setModal('');setEditing(undefined);setForm(initialModelConfiguration());setHistory([]);setNotice(e.message);state.reload();}else setError(e instanceof Error?e.message:'保存失败；输入已保留');}}
    finally{saveLock.current=false;if(active.current&&generation===accessToken.snapshot())setBusy(false);}
  }
  const editorFooter=<><Button variant="secondary" disabled={busy} onClick={()=>setModal('')}>取消</Button><Button busy={busy} onClick={()=>void save()}>{modal==='disable'?'确认停用':!editing&&form.environment==='TEST'?'保存并配置 API Key':'保存配置'}</Button></>;
  const unavailable=()=>setNotice('真实模型验证和网关接入尚未启用；本页只保存配置。');
  const credentials=(identity:string)=>{const target=state.data?.find(row=>row.id===identity);if(target&&credentialTargetAllows(target,'read')){setEditing(target);setError('');setModal('credential');}};
  return <div className="model-registry-page"><PageHeader title="模型配置" description="管理模型配置和不可变修订；保存不会调用模型。" actions={<><Button variant="secondary" disabled={gateway||!selected||!credentialTargetAllows(selected,'read')} onClick={()=>{if(selected)credentials(selected.id);}}>API Key 与连接测试</Button><Button onClick={()=>open()}>新增模型</Button></>}/><ModelSettingsNavigation/>
    <Alert>新增 TEST 模型保存后会进入 API Key 步骤；已有模型可使用上方“API Key 与连接测试”入口。TEST 有效期 30 分钟；录入和测试分别需要权限与准入。目录若返回 403，需先取得模型目录读取权限；API Key 的查看、录入、使用和撤销还需分别授权。保存不会调用模型，当前配置仍未验证、不可运行。{selected&&<p>当前模型：{selected.configuration.name} · {selected.configuration.environment} · 修订 {selected.revision}。凭据是否可用以独立读取的状态为准。</p>}{selected?.configuration.environment==='PROD'&&<p>PROD 不支持 TEST 临时 API Key 录入或连接测试。</p>}</Alert>{notice&&<Alert>{notice}</Alert>}
    {!gateway&&!selected&&!state.loading&&<Alert>{selectedId?'所选模型不可用或无权读取；请重新选择，不会自动切换到其他模型。':'请先点击模型名称或所在行选择模型，再操作详情、API Key 和连接测试。'}</Alert>}
    {gateway?<Card title="网关状态"><Alert>尚未接入真实网关；没有连通或健康证明。</Alert><Button disabled>同步到网关</Button></Card>:<ModelRegistryView metadataOnly enableAction={selected?.disabled&&selected.configuration.environment==='TEST'?<ModelEnableAction key={generation+':'+selected.id+':'+selected.revision} row={selected} onChanged={()=>{if(current()){setNotice('请核对最新修订。启用仍不代表验证通过；API Key 与连接测试需单独操作。');state.reload();revisions.reload();}}}/>:undefined} records={(state.data??[]).map(adapt)} loading={state.loading} error={state.error??''} onReload={state.reload} selected={selected?adapt(selected):undefined} onSelect={select} onTest={row=>credentials(row.id)} onEdit={row=>open(state.data?.find(item=>item.id===row.id))} onImpact={row=>{setEditing(state.data?.find(item=>item.id===row.id));setReason('');setError('');setModal('disable');}} onSynchronize={unavailable} busy={busy}/>}
    {!gateway&&selected&&<Card title="修订历史">{revisions.loading?<Skeleton/>:revisions.error?<ErrorState message={revisions.error} onRetry={revisions.reload}/>:revisions.data?.map(row=><p key={row.selected_revision}>修订 {row.selected_revision} · {row.configuration.name} · {row.reason}</p>)}</Card>}
    <Modal key={modal==='credential'?'credential':'metadata'} width={620} open={!!modal&&(!editing||editing.id===selectedId)} title={modal==='credential'?'API Key 与连接测试 · TEST':modal==='disable'?'模型停用影响':editing?'编辑模型配置':'新增模型'} dismissible={!busy} onClose={()=>{if(!busy)setModal('');}} footer={modal==='credential'?undefined:editorFooter}>
      {modal==='credential'&&editing&&editing.id===selectedId?<RealModelCredentials key={generation+':'+editing.id+':'+editing.revision} row={editing} generation={generation} onChanged={result=>{if(!current())return;setNotice('凭据操作已记录到修订 '+result.registry_revision+'；请重新打开查看当前状态，保存不会调用模型。');setModal('');state.reload();revisions.reload();}} onReload={()=>{setModal('');state.reload();revisions.reload();}} onClose={()=>setModal('')}/>:<div className="model-config-form stack">
      {modal==='disable'?<Alert>停用后当前引用不可用于后续执行。原配置、修订与引用记录保留；完整依赖统计尚未接入。</Alert>:<>
        {!editing&&<ol className="model-config-steps" aria-label="配置步骤"><li aria-current="step"><span>1</span> 基本配置</li><li><span>2</span> API Key 与测试</li></ol>}
        <p className="muted model-config-intro">{editing?'修改后生成新修订，原版本保留。':'已填入可编辑的 DeepSeek 示例。确认后保存，下一步单独配置 API Key。'} 保存不会调用模型。</p>
        <div className="model-config-fields"><ModelConnectionFields form={form} onChange={setForm} errors={visibleErrors} onBlur={touch}/></div>
        <div className="model-config-summary"><span>{form.environment} · {form.type==='Chat'?'对话模型':form.type} · {form.location==='cloud'?'云端':'本地'}</span><span>配置草稿 · 未验证</span></div>
        <Disclosure title="高级设置（环境、模型类型、凭据引用）">
          <div className="grid-2">
            <Field label="运行环境" hint="创建后不可更改；临时 API Key 仅适用于 TEST。"><Select disabled={!!editing} value={form.environment} onChange={e=>setForm({...form,environment:e.target.value as ModelConfiguration['environment']})}><option>TEST</option><option>PROD</option></Select></Field>
            <Field label="部署位置"><Select value={form.location} onChange={e=>setForm({...form,location:e.target.value as ModelConfiguration['location']})}><option value="cloud">云端</option><option value="local">本地</option></Select></Field>
            <Field label="模型类型" hint="此处仅声明类型，不代表能力已验证。"><Select value={form.type} onChange={e=>{const next={...form,type:e.target.value as ModelConfiguration['type']};if(next.type!=='Embedding')delete next.embedding_dimensions;setForm(next);}}>{['Chat','Embedding','Vision','Reranker'].map(type=><option key={type}>{type}</option>)}</Select></Field>
            {form.type==='Embedding'&&<Field label="Embedding 声明维度" hint="可留空；以供应商文档为准。" error={submitted||touched.embedding_dimensions?dimensionError:undefined}><Input type="number" min={1} max={65536} step={1} value={form.embedding_dimensions??''} onBlur={()=>touch('embedding_dimensions')} onChange={e=>setForm({...form,embedding_dimensions:e.target.value===''?null:Number(e.target.value)})}/></Field>}
          </div>
          <Field label="已有凭据引用（可选）" hint="首次配置请留空，下一步录入 API Key。这里只接受非秘密 credential:// 标识。" error={submitted||touched.credential_reference?referenceError:undefined}><Input autoComplete="off" value={form.credential_reference??''} onBlur={()=>touch('credential_reference')} onChange={e=>{setForm({...form,credential_reference:e.target.value||null});setReferenceConfirmed(false);}}/></Field>
          {!editing&&<p className="muted">初始修订说明：{initialModelReason}。后续修改需填写变更说明。</p>}
          <p className="muted">当前真实测试适配器仅有 deepseek-chat/1；选择其他供应商、模型类型或兼容协议不会新增支持。供应商、型号、预算与内容仍需独立准入。</p>
        </Disclosure>
        {form.environment==='PROD'&&<Alert tone="amber">PROD 仅保存配置草稿；不支持下一步 TEST 临时 API Key。</Alert>}
        {referenceChanged&&<Alert><p>凭据引用已变更；旧修订保留。</p>{!referenceError&&<p>{editing?.configuration.credential_reference??'未配置'} → {form.credential_reference??'移除引用'}</p>}<label><input type="checkbox" checked={referenceConfirmed} onChange={e=>setReferenceConfirmed(e.target.checked)}/> 我已核对引用变更；这不会创建、读取或轮换密钥。</label>{submitted&&!referenceConfirmed&&<p role="alert">请确认凭据引用变更后再保存。</p>}</Alert>}
        {submitted&&advancedIssues.length>0&&<Alert tone="red">请展开高级设置，修正{referenceError?'凭据引用':'声明维度'}后保存。</Alert>}
      </>}
      {(!!editing||modal==='disable')&&<Field label="变更说明" required error={(submitted||touched.reason)&&!reason.trim()?'请填写本次修改的原因':undefined}><Textarea maxLength={500} value={reason} onBlur={()=>touch('reason')} onChange={e=>setReason(e.target.value)}/></Field>}
      {error&&<Alert tone="red">{error}</Alert>}
      {!!history.length&&<Alert>服务器当前修订 {history.at(-1)?.selected_revision}；原输入保留，请关闭后重新选择当前配置并核对。</Alert>}
      {error&&editing&&<Button variant="secondary" onClick={async()=>{try{const rows=await client.history<ModelConfiguration>('model-registry',editing.id);if(current())setHistory(rows);}catch{if(current())setError('读取当前修订失败；输入已保留，请稍后重试。');}}}>读取当前修订并保留输入</Button>}
      </div>}

    </Modal>
  </div>;
}

export function ModelConnectionFields({form,onChange,errors={},onBlur=()=>{}}:{form:ModelConfiguration;onChange:(form:ModelConfiguration)=>void;errors?:Partial<Record<keyof ModelConfiguration,string>>;onBlur?:(field:keyof ModelConfiguration)=>void}){
  const choice=modelProviderChoice(form.provider),help=modelProviderHelp(form.provider);
  return <>
    <Field label="模型供应商" required><Select value={choice} onChange={event=>onChange(applyModelProviderPreset(form,event.target.value))}>{modelProviderPresets.map(item=><option key={item.value} value={item.value}>{item.label}</option>)}<option value={customModelProvider}>自定义 / 保留既有 Provider</option></Select></Field>
    {choice===customModelProvider&&<Field label="自定义 Provider / 兼容协议" required hint="保留既有标识；不会新增协议适配器。" error={errors.provider}><Input maxLength={80} autoComplete="off" value={form.provider} onBlur={()=>onBlur('provider')} onChange={event=>onChange({...form,provider:event.target.value})}/></Field>}
    <Field label="模型 ID" required error={errors.model_id}><Input maxLength={200} autoComplete="off" placeholder={help.modelExample} value={form.model_id} onBlur={()=>onBlur('model_id')} onChange={event=>onChange({...form,model_id:event.target.value})}/></Field>
    <Field label="显示名称" required error={errors.name}><Input maxLength={160} value={form.name} onBlur={()=>onBlur('name')} onChange={event=>onChange({...form,name:event.target.value})}/></Field>
    <Field label="API 地址" required hint={help.hint} error={errors.endpoint}><Input type="url" maxLength={2048} autoComplete="off" placeholder={help.endpointExample} value={form.endpoint} onBlur={()=>onBlur('endpoint')} onChange={event=>onChange({...form,endpoint:event.target.value})}/></Field>
    <details className="model-config-help"><summary>如何确认型号和地址？</summary><p>型号以供应商控制台为准；示例不是已选定型号，也不代表平台验证结果。地址不能包含 API Key、账号密码或查询参数。选择只记录配置声明，不授予连接或调用资格。自定义地址不会自动写入或覆盖。</p></details>
  </>;
}
