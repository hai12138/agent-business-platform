import {useCallback,useState,useSyncExternalStore} from 'react';
import {accessToken} from '../data/access';
import {DataError,type RecordModel} from '../data/contracts';
import {ModelGovernanceClient,modelConfigurationIssues,type MetadataRecord,type ModelConfiguration} from '../data/model-governance';
import {platform} from '../data/service';
import {Alert,Button,Card,ErrorState,Field,Input,Modal,PageHeader,Select,Skeleton,Textarea} from '../ui/components';
import {Link,useLocation} from '../ui/router';
import {ModelRegistryView} from './ModelRegistryView';
import {RealModelCredentials} from './RealModelCredentials';
import {useRuntimeRead} from './RuntimeInteraction';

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
  const issues=modelConfigurationIssues(form);
  const [history,setHistory]=useState<MetadataRecord<ModelConfiguration>[]>([]);
  const selected=state.data?.find(row=>row.id===selectedId)??(id?undefined:state.data?.[0]);
  const historyRead=useCallback(()=>selected?client.history<ModelConfiguration>('model-registry',selected.id):Promise.resolve([]),[selected]);
  const revisions=useRuntimeRead(historyRead);
  const open=(record?:MetadataRecord<ModelConfiguration>)=>{setEditing(record);setForm(record?structuredClone(record.configuration):{...initial});setReason('');setError('');setHistory([]);setReferenceConfirmed(false);setModal('edit');};
  const current=()=>generation===accessToken.snapshot();
  async function save(){if(busy||!reason.trim()||(modal==='edit'&&(issues.length>0||referenceChanged&&!referenceConfirmed)))return;setBusy(true);setError('');try{
    const result=modal==='disable'&&editing?await client.disable(editing,reason):await client.save('model-registry',form,reason,editing);
    if(!current())return;setSelected(result.id);setModal('');setNotice('配置已保存；修订 '+result.revision+'，未验证、不可运行');state.reload();
  }catch(e){if(current()){if(e instanceof DataError&&e.code==='permission'){setModal('');setEditing(undefined);setForm({...initial});setHistory([]);setNotice(e.message);state.reload();}else setError(e instanceof Error?e.message:'保存失败；输入已保留');}}finally{if(current())setBusy(false);}}
  const unavailable=()=>setNotice('真实模型验证和网关接入尚未启用；本页只保存配置。');
  return <div className="model-registry-page"><PageHeader title="模型配置" description="管理模型配置和不可变修订；保存不会调用模型。" actions={<><Button variant="secondary" disabled>批量测试连接</Button><Button onClick={()=>open()}>新增模型</Button></>}/><ModelSettingsNavigation/>
    <Alert>未验证、不可运行。模型配置只保留凭据引用；TEST 临时凭据需本人另行录入，保存不会调用模型。</Alert>{notice&&<Alert>{notice}</Alert>}
    {gateway?<Card title="网关状态"><Alert>尚未接入真实网关；没有连通或健康证明。</Alert><Button disabled>同步到网关</Button></Card>:<ModelRegistryView metadataOnly records={(state.data??[]).map(adapt)} loading={state.loading} error={state.error??''} onReload={state.reload} selected={selected?adapt(selected):undefined} onSelect={setSelected} onTest={unavailable} onEdit={row=>open(state.data?.find(item=>item.id===row.id))} onImpact={row=>{setEditing(state.data?.find(item=>item.id===row.id));setReason('');setError('');setModal('disable');}} onSynchronize={unavailable} busy={busy}/>}
    {!gateway&&selected&&<Card title="修订历史" actions={<Button variant="secondary" disabled={selected.disabled||selected.configuration.environment!=='TEST'||selected.selected_revision!==selected.revision} onClick={()=>{setEditing(selected);setError('');setModal('credential');}}>凭据与连接测试</Button>}>{revisions.loading?<Skeleton/>:revisions.error?<ErrorState message={revisions.error} onRetry={revisions.reload}/>:revisions.data?.map(row=><p key={row.selected_revision}>修订 {row.selected_revision} · {row.configuration.name} · {row.reason}</p>)}</Card>}
    <Modal width={680} open={!!modal} title={modal==='credential'?'模型凭据与连接测试 · TEST':modal==='disable'?'模型停用影响':editing?'编辑模型 · 修订草稿':'新增模型'} onClose={()=>{if(!busy)setModal('');}}>
      {modal==='credential'&&editing?<RealModelCredentials key={generation+':'+editing.id+':'+editing.revision} row={editing} generation={generation} onChanged={result=>{setNotice('凭据操作已记录到修订 '+result.registry_revision+'；请重新打开查看当前状态，保存不会调用模型。');setModal('');state.reload();revisions.reload();}} onReload={()=>{setModal('');state.reload();revisions.reload();}} onClose={()=>setModal('')}/>:<div className="stack">{modal==='disable'?<Alert>停用后当前引用不可用于后续执行。原配置、修订与引用记录保留；完整依赖统计尚未接入。</Alert>:<div className="grid-2">
        {([['provider','Provider / 兼容协议'],['name','显示名称'],['model_id','Model ID'],['endpoint','Base URL']] as const).map(([key,label])=><Field key={key} label={label} required><Input value={form[key]} onChange={e=>setForm({...form,[key]:e.target.value})}/></Field>)}
        <Field label="运行环境"><Select disabled={!!editing} value={form.environment} onChange={e=>setForm({...form,environment:e.target.value as ModelConfiguration['environment']})}><option>TEST</option><option>PROD</option></Select></Field>
        <Field label="部署位置"><Select value={form.location} onChange={e=>setForm({...form,location:e.target.value as ModelConfiguration['location']})}><option value="cloud">云端</option><option value="local">本地</option></Select></Field>
        <Field label="模型类型"><Select value={form.type} onChange={e=>{const next={...form,type:e.target.value as ModelConfiguration['type']};if(next.type!=='Embedding')delete next.embedding_dimensions;setForm(next);}}>{['Chat','Embedding','Vision','Reranker'].map(type=><option key={type}>{type}</option>)}</Select></Field>
        {form.type==='Embedding'&&<Field label="Embedding 声明维度" hint="可留空；填写供应方文档中的维度，保存仅校验配置，不验证实际输出。"><Input type="number" min={1} max={65536} step={1} value={form.embedding_dimensions??''} onChange={e=>setForm({...form,embedding_dimensions:e.target.value===''?null:Number(e.target.value)})}/></Field>}
        <Field label="凭据引用" hint="可留空；只填写非秘密 credential:// 引用，不能填写密钥。"><Input value={form.credential_reference??''} onChange={e=>{setForm({...form,credential_reference:e.target.value||null});setReferenceConfirmed(false);}}/></Field>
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
