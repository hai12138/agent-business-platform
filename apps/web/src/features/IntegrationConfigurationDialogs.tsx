import {useState} from 'react';
import type {RecordModel} from '../data/contracts';
import {useRecords} from '../data/hooks';
import {integrationConfiguration,type ConfigurationIntent,type ConfigurationReceipt} from '../data/integration-configuration';
import {readApiDocumentFile,type Candidate} from '../data/resource-registry';
import {Alert,Button,Checkbox,ErrorState,Field,Input,Modal,Select,Table,Textarea} from '../ui/components';
import {resourceDisplay,resourceError} from './resource-display';
import {IntegrationCredentialSelect} from './IntegrationCredentialSelect';

const message=(error:unknown)=>resourceError(error instanceof Error?error.message:'配置保存失败');
type TextFields={fields:Record<string,string>;change:(key:string,value:string)=>void;locked:boolean};
function ConfigurationField({name,label,fields,change,locked,hint}:{name:string;label:string;hint?:string}&TextFields){
 return <Field label={label} required hint={hint}><Input aria-label={label} required disabled={locked} value={fields[name]??''} onChange={event=>change(name,event.target.value)}/></Field>;
}
function Receipt({value,complete}:{value:ConfigurationReceipt;complete:boolean}){
 return <Alert title={complete?'配置保存回执':'已取得的分步回执'} tone={complete?'blue':'amber'}>
  {value.source&&<p>来源：{value.source.id} · 修订 {value.source.revision}</p>}
  {value.binding&&<p>绑定：{String(value.binding.id)} · 修订 {String(value.binding.revision)}</p>}
  {value.discovery&&<p>发现回执：{value.discovery.id} · {value.discovery.candidates.length} 项已发现</p>}
  {value.capability&&<p>候选：{value.capability.id} · {resourceDisplay(value.capability.status)}</p>}

 </Alert>;
}

function connectionFields(api:boolean,source?:RecordModel,binding?:Record<string,unknown>):Record<string,string>{
 const fields:Record<string,string>={kind:api?'rest':'postgresql',environment:'TEST',...(source?{name:source.name}:{}),...(api?{configure_binding:binding?'true':'false'}:{operation:'select',row_limit:'100',filters:'[]',writes:'[]',idempotency_column:''})};
 if(binding)for(const key of api?['origin','path','method','authentication','credential_ref','approved_addresses']:['host','port','database','username','credential_ref','approved_addresses','schema_name','table_name','columns','operation','filters','writes','idempotency_column','row_limit','response_mapping']){
  const value=binding[key];fields[key]=key==='response_mapping'?JSON.stringify(value??null,null,2):['filters','writes'].includes(key)?JSON.stringify(value??[],null,2):Array.isArray(value)?value.join(','):value==null?'':String(value);
 }
 return fields;
}

/** CR-S4-002: bounded fields in the existing I02/I04 modal, no backend contract extension. */
export function RealConnectionDialog({type,onClose,onSaved,source,binding}:{type:string;onClose:()=>void;onSaved:(source:RecordModel)=>void;source?:RecordModel;binding?:Record<string,unknown>}){
 const api=type==='REST API';
 const [fields,setFields]=useState<Record<string,string>>(()=>connectionFields(api,source,binding));
 const [document,setDocument]=useState(''),[filename,setFilename]=useState(''),[candidates,setCandidates]=useState<Candidate[]>([]);
 const [busy,setBusy]=useState(false),[error,setError]=useState(''),[intent,setIntent]=useState<ConfigurationIntent|null>(null),[receipt,setReceipt]=useState<ConfigurationReceipt|null>(null),[complete,setComplete]=useState(false);
 const [credentialAvailable,setCredentialAvailable]=useState(false);
 const needsCredential=!api||fields.configure_binding==='true'&&fields.authentication==='bearer';
 const locked=busy||intent!==null,change=(key:string,value:string)=>setFields(current=>({...current,[key]:value}));
 const shared={fields,change,locked};
 const close=()=>{if(receipt?.source)onSaved(receipt.source);onClose();};
 async function save(){
  if(locked||needsCredential&&!credentialAvailable)return;setBusy(true);setError('');let current:ConfigurationIntent|undefined;
  try{current=source?integrationConfiguration.sourceIntent(fields,document,source,binding):integrationConfiguration.sourceIntent(fields,document);setIntent(current);const result=await current.confirm();setReceipt(result);setComplete(true);}
  catch(reason){setError(message(reason));if(current)setReceipt(current.snapshot());}
  finally{setBusy(false);}
 }
 return <Modal open title={source?(api?'编辑 API 接口':'编辑数据库配置'):api?'导入 API 文档与能力发现':'添加数据库'} width={api?820:720} onClose={close} dismissible={!busy} scrollBody footer={<><Button variant="secondary" disabled={busy} onClick={close}>{intent?'关闭':'取消'}</Button><Button busy={busy} onClick={()=>void save()} disabled={intent!==null||needsCredential&&!credentialAvailable||api&&!document&&(!source||fields.configure_binding!=='true')}>{source?'保存配置':api?'保存候选能力':'保存数据源'}</Button></>}>
  <p className="muted">{source?'保存为新配置修订，已发布业务保持原绑定。':'仅限测试环境。'}</p>
  <form className="stack spaced" onSubmit={event=>{event.preventDefault();void save();}}>
   <div className="resource-form">
    <ConfigurationField name="name" label="数据源名称" {...shared} locked={locked||!!source}/>
    <Field label={api?'连接类型':'数据库类型'}><Input readOnly value={api?'REST API':'PostgreSQL'}/></Field>
    <Field label="运行环境"><Input aria-label="运行环境" readOnly value="测试环境"/></Field>
   </div>
   {api?<>
    <Field label="OpenAPI JSON / YAML 文档" required={!source} hint="本地解析，不访问远程引用；只上传脱敏测试文档。"><Input aria-label="OpenAPI JSON / YAML 文档" type="file" required={!source} disabled={locked} accept=".json,.yaml,.yml" onChange={async event=>{const file=event.target.files?.[0];setDocument('');setFilename('');setCandidates([]);if(!file)return;setBusy(true);setError('');try{const parsed=await readApiDocumentFile(file);setDocument(parsed.text);setFilename(file.name);setCandidates(parsed.candidates);}catch(reason){setError(message(reason));}finally{setBusy(false);}}}/></Field>
    {filename&&<><div className="resource-note"><strong>{filename} · OpenAPI 文档</strong><p>以下是本地解析候选，不是已登记或已验证能力。</p></div><Table rows={candidates} rowKey={row=>row.name} columns={[{key:'name',title:'能力名称',render:row=>row.name},{key:'kind',title:'接口 / 类型',render:row=>(row.endpoint??'待确认')+' · '+resourceDisplay(row.kind)},{key:'state',title:'状态',render:()=> '待提交发现'}]}/></>}
    <Checkbox label="同时保存明确审核的 REST 绑定" checked={fields.configure_binding==='true'} disabled={locked} onChange={event=>setFields((current):Record<string,string>=>event.target.checked?{...current,configure_binding:'true'}:{name:current.name,kind:'rest',environment:'TEST',configure_binding:'false'})}/>
    {fields.configure_binding==='true'&&<div className="resource-form">
     <ConfigurationField name="origin" label="基础地址" {...shared}/><ConfigurationField name="path" label="接口路径" {...shared}/>
     <Field label="请求方法" required><Select aria-label="请求方法" required disabled={locked} value={fields.method??''} onChange={event=>change('method',event.target.value)}><option value="">明确选择</option>{['GET','POST','PUT','PATCH','DELETE'].map(value=><option key={value}>{value}</option>)}</Select></Field>
     <Field label="认证方式" required><Select aria-label="认证方式" required disabled={locked} value={fields.authentication??''} onChange={event=>{setFields(current=>({...current,authentication:event.target.value,credential_ref:''}));}}><option value="">明确选择</option><option value="none">无认证</option><option value="bearer">持有者令牌凭据引用</option></Select></Field>
     {fields.authentication==='bearer'&&<IntegrationCredentialSelect kind="bearer" sourceId={source?.id} value={fields.credential_ref??''} disabled={locked} onChange={value=>change('credential_ref',value)} onAvailable={setCredentialAvailable}/>}
     <ConfigurationField name="approved_addresses" label="审核 IP 地址" {...shared} hint="逗号分隔；不是网络许可申请或 DNS 自动授权。"/>
    </div>}
   </>:<div className="resource-form">
    <ConfigurationField name="host" label="主机" {...shared}/><ConfigurationField name="port" label="端口" {...shared}/>
    <ConfigurationField name="database" label="数据库名称" {...shared}/><IntegrationCredentialSelect kind="database_password" sourceId={source?.id} value={fields.credential_ref??''} disabled={locked} onChange={value=>change('credential_ref',value)} onAvailable={setCredentialAvailable}/>
    <ConfigurationField name="username" label="数据库账号" {...shared}/><ConfigurationField name="approved_addresses" label="审核 IP 地址" {...shared}/>
    <ConfigurationField name="schema_name" label="Schema 名称" {...shared}/><ConfigurationField name="table_name" label="表名称" {...shared}/>
    <Field label="数据库操作" required><Select aria-label="数据库操作" disabled={locked} value={fields.operation??'select'} onChange={e=>setFields(current=>({...current,operation:e.target.value,filters:'[]',writes:'[]',idempotency_column:''}))}><option value="select">查询</option><option value="insert">幂等写入</option></Select></Field>
    <ConfigurationField name="row_limit" label="最多返回条数" {...shared}/>
    <Field label={fields.operation==='insert'?'写入字段映射':'查询条件映射'} hint='JSON 数组，每项包含 input_field 与 column。'><Textarea aria-label={fields.operation==='insert'?'写入字段映射':'查询条件映射'} disabled={locked} rows={5} value={fields[fields.operation==='insert'?'writes':'filters']??'[]'} onChange={e=>change(fields.operation==='insert'?'writes':'filters',e.target.value)}/></Field>
    {fields.operation==='insert'&&<ConfigurationField name="idempotency_column" label="唯一幂等列" {...shared} hint="选择已建唯一约束的列，由平台请求标识填充。"/>}
    <Field label="响应映射 JSON" hint="将查询行映射为契约输出；留空使用原始 rows/count。"><Textarea aria-label="响应映射 JSON" disabled={locked} rows={5} value={fields.response_mapping??''} onChange={e=>change('response_mapping',e.target.value)}/></Field>
    <ConfigurationField name="columns" label="列白名单" {...shared} hint="逗号分隔的明确列名；不使用星号或 SQL。"/>
   </div>}

   {receipt&&<Receipt value={receipt} complete={complete}/>}{error&&<Alert tone="red">{error}</Alert>}

  </form>
 </Modal>;
}

export function RealEventDialog({onClose,onSaved}:{onClose:()=>void;onSaved:()=>void}){
 const sources=useRecords('data-sources'),[fields,setFields]=useState<Record<string,string>>({environment:'TEST'});
 const [busy,setBusy]=useState(false),[error,setError]=useState(''),[intent,setIntent]=useState<ConfigurationIntent|null>(null),[receipt,setReceipt]=useState<ConfigurationReceipt|null>(null),[complete,setComplete]=useState(false);
 const [credentialAvailable,setCredentialAvailable]=useState(false);
 const locked=busy||intent!==null,change=(key:string,value:string)=>setFields(current=>({...current,[key]:value})),shared={fields,change,locked};
 async function save(){if(locked||!credentialAvailable)return;setBusy(true);setError('');let current:ConfigurationIntent|undefined;try{current=integrationConfiguration.eventIntent(fields);setIntent(current);setReceipt(await current.confirm());setComplete(true);}catch(reason){setError(message(reason));if(current)setReceipt(current.snapshot());}finally{setBusy(false);}}
 const close=()=>{if(receipt?.binding)onSaved();onClose();};
 return <Modal open title="配置外部事件接入" width={720} onClose={close} dismissible={!busy}>
  <p className="muted">保存回调来源与候选，事件契约需另行配置。</p>
  <form className="stack spaced" onSubmit={event=>{event.preventDefault();void save();}}>
   <div className="resource-form"><ConfigurationField name="name" label="事件名称" {...shared}/>
    <Field label="来源系统" required><Select aria-label="来源系统" required disabled={locked||sources.loading} value={fields.source??''} onChange={event=>change('source',event.target.value)}><option value="">选择已登记事件来源</option>{sources.rows.filter(row=>row.source==='api'&&row.fields.kind==='event'&&row.status==='enabled').map(row=><option key={row.id} value={row.id}>{row.name}</option>)}</Select></Field>
    <ConfigurationField name="service_identity_id" label="服务身份 ID" {...shared} hint="明确的已登记机器主体 UUID；不可使用人员 ID。"/>
    {fields.source&&<IntegrationCredentialSelect kind="callback_secret" sourceId={fields.source} value={fields.signing_credential_ref??''} disabled={locked} onChange={value=>change('signing_credential_ref',value)} onAvailable={setCredentialAvailable}/>}
    <Field label="运行环境"><Input readOnly value="测试环境"/></Field>
    <Field label="回调地址"><Input readOnly value="/v1/capability-invocations/{invocation_id}/callbacks"/></Field>
    <Field label="幂等事件标识"><Input readOnly value="event_id（UUID）"/></Field>
    <Field label="实例关联字段"><Input readOnly value="invocation_id + 精确 capability / provider 版本"/></Field>
    <Field label="顺序与超时策略"><Input readOnly value="固定契约 / HMAC-SHA256 / 时间窗口与当前状态检查；冲突隔离"/></Field>
   </div>
   {sources.error&&<ErrorState message={resourceError(sources.error)} onRetry={sources.reload}/>}

   {receipt&&<Receipt value={receipt} complete={complete}/>}{error&&<Alert tone="red">{error}</Alert>}
   <footer className="modal-footer"><Button variant="secondary" disabled={busy} onClick={close}>{intent?'关闭':'取消'}</Button><Button type="submit" busy={busy} disabled={intent!==null||!credentialAvailable||Boolean(sources.error)}>保存事件配置</Button></footer>
  </form>
 </Modal>;
}
