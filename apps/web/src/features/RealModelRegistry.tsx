import {useCallback,useState,useSyncExternalStore} from 'react';
import {accessToken} from '../data/access';
import {DataError,type RecordModel} from '../data/contracts';
import {ModelGovernanceClient,modelConfigurationIssues,type MetadataRecord,type ModelConfiguration} from '../data/model-governance';
import {platform} from '../data/service';
import {credentialTargetAllows} from '../data/model-credentials';
import {Alert,Button,Card,ErrorState,Field,Input,Modal,PageHeader,Select,Skeleton,Textarea} from '../ui/components';
import {Link,useLocation} from '../ui/router';
import {ModelRegistryView} from './ModelRegistryView';
import {RealModelCredentials} from './RealModelCredentials';
import {useRuntimeRead} from './RuntimeInteraction';
import {customModelProvider,modelConnectionIssues,modelProviderChoice,modelProviderHelp,modelProviderPresets} from './model-provider-presets';

const client=new ModelGovernanceClient(platform.http);
const initial:ModelConfiguration={name:'',provider:'OpenAI-compatible',model_id:'',endpoint:'',type:'Chat',location:'cloud',environment:'TEST',credential_reference:null};
export function ModelSettingsNavigation({policy=false}:{policy?:boolean}){return <nav className="security-module-tabs" aria-label="模型设置"><Link className={!policy?'active':''} href="/settings/models">模型配置</Link><Link className={policy?'active':''} href="/settings/model-policy">平台模型策略</Link><Link href="/settings/models?view=gateway">网关状态</Link></nav>;}
export function RealModelRegistry({id}:{id?:string}){
  const generation=useSyncExternalStore(accessToken.subscribe,accessToken.snapshot,accessToken.snapshot);
  return <RegistrySession key={generation+':'+(id??'')} id={id} generation={generation}/>;
}
function adapt(row:MetadataRecord<ModelConfiguration>):RecordModel{return {id:row.id,module:'models',name:row.configuration.name,status:row.disabled?'disabled':'Draft',description:'未验证模型草稿',revision:row.revision,updatedAt:row.updated_at,source:'api',fields:{...row.configuration,embedding_dimensions:row.configuration.embedding_dimensions??'',credential_reference:row.configuration.credential_reference??'',credential_ref:row.configuration.credential_reference??'',health:'unverified',verified_capabilities:'[]',model_revision:row.revision},links:[]};}
function RegistrySession({id,generation}:{id?:string;generation:number}){
  const location=useLocation(),gateway=new URLSearchParams(location.split('?')[1]).get('view')==='gateway';
  const read=useCallback(()=>client.models(),[]),state=useRuntimeRead(read);
  const [selectedId,setSelected]=useState(id??''),[editing,setEditing]=useState<MetadataRecord<ModelConfiguration>>();
  const [form,setForm]=useState(initial),[reason,setReason]=useState(''),[modal,setModal]=useState<'edit'|'disable'|'credential'|''>('');
  const [busy,setBusy]=useState(false),[notice,setNotice]=useState(''),[error,setError]=useState('');
  const [referenceConfirmed,setReferenceConfirmed]=useState(false);
  const referenceChanged=!!editing&&form.credential_reference!==editing.configuration.credential_reference;
  const issues=[...modelConfigurationIssues(form),...modelConnectionIssues(form)];
  const [history,setHistory]=useState<MetadataRecord<ModelConfiguration>[]>([]);
  const selected=state.data?.find(row=>row.id===selectedId)??(id?undefined:state.data?.[0]);
  const historyRead=useCallback(()=>selected?client.history<ModelConfiguration>('model-registry',selected.id):Promise.resolve([]),[selected]);
  const revisions=useRuntimeRead(historyRead);
  const open=(record?:MetadataRecord<ModelConfiguration>)=>{setEditing(record);setForm(record?structuredClone(record.configuration):{...initial});setReason('');setError('');setHistory([]);setReferenceConfirmed(false);setModal('edit');};
  const current=()=>generation===accessToken.snapshot();
  async function save(){if(busy||!reason.trim()||(modal==='edit'&&(issues.length>0||referenceChanged&&!referenceConfirmed)))return;setBusy(true);setError('');try{
    const result=modal==='disable'&&editing?await client.disable(editing,reason):await client.save('model-registry',form,reason,editing);
    if(!current())return;setSelected(result.id);setModal('');setNotice('配置已保存；修订 '+result.revision+'，未验证、不可运行。TEST 模型可通过“API Key 与连接测试”另行录入临时密钥。');state.reload();
  }catch(e){if(current()){if(e instanceof DataError&&e.code==='permission'){setModal('');setEditing(undefined);setForm({...initial});setHistory([]);setNotice(e.message);state.reload();}else setError(e instanceof Error?e.message:'保存失败；输入已保留');}}finally{if(current())setBusy(false);}}
  const unavailable=()=>setNotice('真实模型验证和网关接入尚未启用；本页只保存配置。');
  return <div className="model-registry-page"><PageHeader title="模型配置" description="管理模型配置和不可变修订；保存不会调用模型。" actions={<><Button variant="secondary" disabled={gateway||!selected||!credentialTargetAllows(selected,'read')} onClick={()=>{if(selected){setEditing(selected);setError('');setModal('credential');}}}>API Key 与连接测试</Button><Button onClick={()=>open()}>新增模型</Button></>}/><ModelSettingsNavigation/>
    <Alert>先保存模型配置，再选择模型并打开“API Key 与连接测试”，查看状态、录入或撤销临时密钥。TEST 有效期 30 分钟；录入和测试分别需要权限与准入。目录若返回 403，需先取得模型目录读取权限；API Key 的查看、录入、使用和撤销还需分别授权。保存不会调用模型，当前配置仍未验证、不可运行。{selected&&<p>当前模型：{selected.configuration.name} · {selected.configuration.environment} · 修订 {selected.revision}。凭据是否可用以独立读取的状态为准。</p>}{selected?.configuration.environment==='PROD'&&<p>PROD 不支持 TEST 临时 API Key 录入或连接测试。</p>}</Alert>{notice&&<Alert>{notice}</Alert>}
    {gateway?<Card title="网关状态"><Alert>尚未接入真实网关；没有连通或健康证明。</Alert><Button disabled>同步到网关</Button></Card>:<ModelRegistryView metadataOnly records={(state.data??[]).map(adapt)} loading={state.loading} error={state.error??''} onReload={state.reload} selected={selected?adapt(selected):undefined} onSelect={setSelected} onTest={unavailable} onEdit={row=>open(state.data?.find(item=>item.id===row.id))} onImpact={row=>{setEditing(state.data?.find(item=>item.id===row.id));setReason('');setError('');setModal('disable');}} onSynchronize={unavailable} busy={busy}/>}
    {!gateway&&selected&&<Card title="修订历史">{revisions.loading?<Skeleton/>:revisions.error?<ErrorState message={revisions.error} onRetry={revisions.reload}/>:revisions.data?.map(row=><p key={row.selected_revision}>修订 {row.selected_revision} · {row.configuration.name} · {row.reason}</p>)}</Card>}
    <Modal width={680} open={!!modal} title={modal==='credential'?'模型凭据与连接测试 · TEST':modal==='disable'?'模型停用影响':editing?'编辑模型 · 修订草稿':'新增模型'} onClose={()=>{if(!busy)setModal('');}}>
      {modal==='credential'&&editing?<RealModelCredentials key={generation+':'+editing.id+':'+editing.revision} row={editing} generation={generation} onChanged={result=>{setNotice('凭据操作已记录到修订 '+result.registry_revision+'；请重新打开查看当前状态，保存不会调用模型。');setModal('');state.reload();revisions.reload();}} onReload={()=>{setModal('');state.reload();revisions.reload();}} onClose={()=>setModal('')}/>:<div className="stack">{modal==='disable'?<Alert>停用后当前引用不可用于后续执行。原配置、修订与引用记录保留；完整依赖统计尚未接入。</Alert>:<div className="grid-2">
        <ModelConnectionFields form={form} onChange={setForm}/>
        <Field label="运行环境"><Select disabled={!!editing} value={form.environment} onChange={e=>setForm({...form,environment:e.target.value as ModelConfiguration['environment']})}><option>TEST</option><option>PROD</option></Select></Field>
        <Field label="部署位置"><Select value={form.location} onChange={e=>setForm({...form,location:e.target.value as ModelConfiguration['location']})}><option value="cloud">云端</option><option value="local">本地</option></Select></Field>
        <Field label="模型类型"><Select value={form.type} onChange={e=>{const next={...form,type:e.target.value as ModelConfiguration['type']};if(next.type!=='Embedding')delete next.embedding_dimensions;setForm(next);}}>{['Chat','Embedding','Vision','Reranker'].map(type=><option key={type}>{type}</option>)}</Select></Field>
        {form.type==='Embedding'&&<Field label="Embedding 声明维度" hint="可留空；填写供应方文档中的维度，保存仅校验配置，不验证实际输出。"><Input type="number" min={1} max={65536} step={1} value={form.embedding_dimensions??''} onChange={e=>setForm({...form,embedding_dimensions:e.target.value===''?null:Number(e.target.value)})}/></Field>}
        <Field label="凭据引用（可选）" hint="首次配置可留空。保存后从“API Key 与连接测试”录入；此处仅接受非秘密 credential:// 标识，不能粘贴 API Key。"><Input autoComplete="off" value={form.credential_reference??''} onChange={e=>{setForm({...form,credential_reference:e.target.value||null});setReferenceConfirmed(false);}}/></Field>
      </div>}
      {modal==='edit'&&referenceChanged&&<Alert><p>引用替换：{editing?.configuration.credential_reference??'未配置'} → {form.credential_reference??'移除引用'}</p><label><input type="checkbox" checked={referenceConfirmed} onChange={e=>setReferenceConfirmed(e.target.checked)}/> 我已核对引用变更；这不会创建、读取或轮换密钥，也不会改写旧修订。</label></Alert>}
      {modal==='edit'&&issues.map(issue=><Alert key={issue} tone="red">{issue}</Alert>)}
      <Field label="修订说明" required><Textarea value={reason} onChange={e=>setReason(e.target.value)}/></Field>{error&&<Alert tone="red">{error}</Alert>}
      {!!history.length&&<Alert>服务器当前修订 {history.at(-1)?.selected_revision}；原输入保留，请关闭后重新选择当前配置并核对。</Alert>}
      {error&&editing&&<Button variant="secondary" onClick={async()=>{try{const rows=await client.history<ModelConfiguration>('model-registry',editing.id);if(current())setHistory(rows);}catch(e){if(current())setError(String(e));}}}>读取当前修订并保留输入</Button>}
      <footer className="modal-footer"><Button variant="secondary" disabled={busy} onClick={()=>setModal('')}>取消</Button><Button busy={busy} disabled={!reason.trim()||(modal==='edit'&&(issues.length>0||referenceChanged&&!referenceConfirmed))} onClick={()=>void save()}>{modal==='disable'?'确认停用':'保存配置'}</Button></footer></div>}
    </Modal>
  </div>;
}

export function ModelConnectionFields({form,onChange}:{form:ModelConfiguration;onChange:(form:ModelConfiguration)=>void}){
  const choice=modelProviderChoice(form.provider),help=modelProviderHelp(form.provider);
  return <>
    <Field label="Provider / 兼容协议" required hint="选择只记录配置声明，不授予连接、调用或能力验证资格。"><Select value={choice} onChange={event=>onChange({...form,provider:event.target.value===customModelProvider?'':event.target.value})}>{modelProviderPresets.map(item=><option key={item.value} value={item.value}>{item.label}</option>)}<option value={customModelProvider}>自定义 / 保留既有 Provider</option></Select></Field>
    {choice===customModelProvider&&<Field label="自定义 Provider / 兼容协议" required hint="保留已有非秘密标识；保存自定义名称不会新增协议适配器。"><Input maxLength={80} autoComplete="off" value={form.provider} onChange={event=>onChange({...form,provider:event.target.value})}/></Field>}
    <Field label="显示名称" required hint="用于平台内识别，例如“企业对话模型 TEST”。"><Input maxLength={160} value={form.name} onChange={event=>onChange({...form,name:event.target.value})}/></Field>
    <Field label="Model ID" required hint="填写供应商控制台或部署配置中的精确标识；例如 my-chat-model 是格式示例，不是已选定型号。"><Input maxLength={200} autoComplete="off" placeholder="my-chat-model" value={form.model_id} onChange={event=>onChange({...form,model_id:event.target.value})}/></Field>
    <Field label="Base URL / API 地址" required hint={help.hint+' 不包含 API Key、账号密码或查询参数；地址示例不会自动写入。'}><Input type="url" maxLength={2048} autoComplete="off" placeholder={help.endpointExample} value={form.endpoint} onChange={event=>onChange({...form,endpoint:event.target.value})}/></Field>
  </>;
}
