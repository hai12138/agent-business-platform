import {useState} from 'react';
import {HttpResponseError,type RecordModel} from '../data/contracts';
import {integrationConfiguration,type ConfigurationIntent,type ConfigurationReceipt} from '../data/integration-configuration';
import {applyDefaults,bindingDefaults,type BindingDefaults} from '../data/openapi-defaults';
import {readApiDocumentFile,type Candidate} from '../data/resource-registry';
import {Alert,Button,Checkbox,Field,Input,Modal,Select,Table,Textarea} from '../ui/components';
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

function connectionFields(api:boolean,source?:RecordModel,binding?:Record<string,unknown>,databaseKind:'postgresql'|'mysql'='postgresql'):Record<string,string>{
 const fields:Record<string,string>={kind:api?'rest':databaseKind,...(api&&binding?{timeout_seconds:'30'}:{}),environment:'TEST',register_permit:'true',...(source?{name:source.name}:{}),...(api?{configure_binding:binding?'true':'false'}:{operation:'select',row_limit:'100',filters:'[]',writes:'[]',idempotency_column:''})};
 if(binding)for(const key of api?['origin','path','method','authentication','credential_ref','approved_addresses','api_key_name','api_key_in','timeout_seconds']:['host','port','database','username','credential_ref','approved_addresses',...(databaseKind==='mysql'?[]:['schema_name']),'table_name','columns','operation','filters','writes','idempotency_column','row_limit','response_mapping','tls']){
  const value=binding[key];fields[key]=key==='response_mapping'?JSON.stringify(value??null,null,2):['filters','writes'].includes(key)?JSON.stringify(value??[],null,2):Array.isArray(value)?value.join(','):value==null?'':String(value);
 }
 return fields;
}

/** The platform resolves the host and pins its addresses (an administrator action recorded in the audit); typed addresses stay possible. */
function PermitChoice({fields,change,locked}:{fields:Record<string,string>;change:(key:string,value:string)=>void;locked:boolean}){
 const auto=fields.register_permit==='true';
 return <div className="resource-note">
  <Checkbox label="由平台解析主机并登记出网许可（推荐）" checked={auto} disabled={locked} onChange={event=>change('register_permit',event.target.checked?'true':'false')}/>
  <p className="muted">{auto?'保存时按主机和端口解析并固定地址，需要数据源管理权限；之后可在编辑里再次保存以重新解析。':'手动填写下面的审核 IP 地址；运维也可在部署配置里登记许可。'}</p>
  {!auto&&<Field label="审核 IP 地址" required hint="逗号分隔的 IP 字面量。"><Input aria-label="审核 IP 地址" disabled={locked} value={fields.approved_addresses??''} onChange={event=>change('approved_addresses',event.target.value)}/></Field>}
 </div>;
}

/** Plaintext is only for private networks: the platform refuses it for public addresses. */
function TlsChoice({fields,change,locked}:{fields:Record<string,string>;change:(key:string,value:string)=>void;locked:boolean}){
 const mode=fields.tls||'verify-full';
 return <Field label="连接加密" hint="公网地址必须校验证书；仅内网（10/8、172.16/12、192.168/16 或本机）可选其他方式。"><div className="stack">
  <Select aria-label="连接加密" disabled={locked} value={mode} onChange={event=>change('tls',event.target.value)}>
   <option value="verify-full">加密并校验证书（默认）</option><option value="require">加密但不校验证书（仅内网）</option><option value="disable">不加密（仅内网）</option>
  </Select>
  {mode!=='verify-full'&&<Alert tone="amber" title={mode==='disable'?'数据与密码以明文在网络上传输':'无法防止中间人伪造服务器'}>仅在可信的内网使用。若解析到的地址含公网地址，保存会被拒绝。</Alert>}
 </div></Field>;
}

/** CR-S4-002: bounded fields in the existing I02/I04 modal, no backend contract extension. */
export function RealConnectionDialog({type,onClose,onSaved,source,binding}:{type:string;onClose:()=>void;onSaved:(source:RecordModel)=>void;source?:RecordModel;binding?:Record<string,unknown>}){
 const api=type==='REST API',databaseKind:'postgresql'|'mysql'=!api&&(type==='MySQL'||source?.fields.kind==='mysql')?'mysql':'postgresql';
 const [fields,setFields]=useState<Record<string,string>>(()=>connectionFields(api,source,binding,databaseKind));
 const [document,setDocument]=useState(''),[filename,setFilename]=useState(''),[candidates,setCandidates]=useState<Candidate[]>([]);
 const [busy,setBusy]=useState(false),[error,setError]=useState(''),[intent,setIntent]=useState<ConfigurationIntent|null>(null),[receipt,setReceipt]=useState<ConfigurationReceipt|null>(null),[complete,setComplete]=useState(false);
 const [credentialAvailable,setCredentialAvailable]=useState(false),[defaults,setDefaults]=useState<BindingDefaults>({operations:[]});
 const needsCredential=!api||fields.configure_binding==='true'&&['bearer','api_key','basic'].includes(fields.authentication??'');
 const locked=busy||intent!==null,change=(key:string,value:string)=>setFields(current=>({...current,[key]:value}));
 const shared={fields,change,locked};
 const close=()=>{if(receipt?.source)onSaved(receipt.source);onClose();};
 async function save(){
  if(locked||needsCredential&&!credentialAvailable)return;setBusy(true);setError('');let current:ConfigurationIntent|undefined;
  try{const reused=!source?receipt?.source:undefined;current=source?integrationConfiguration.sourceIntent(fields,document,source,binding):reused?integrationConfiguration.sourceIntent(fields,document,reused):integrationConfiguration.sourceIntent(fields,document);setIntent(current);const result=await current.confirm();setReceipt(result);setComplete(true);if(!source&&!api&&result.source){onSaved(result.source);onClose();}}
  catch(reason){setError(message(reason));if(current){const partial=current.snapshot();setReceipt(partial);if(partial.source&&!partial.binding&&reason instanceof HttpResponseError&&reason.status>=400&&reason.status<500)setIntent(null);}}
  finally{setBusy(false);}
 }
 return <Modal open title={source?(api?'编辑 API 接口':'编辑数据库配置'):api?'导入 API 文档与能力发现':'添加 '+(databaseKind==='mysql'?'MySQL':'PostgreSQL')+' 数据库'} width={api?820:720} onClose={close} dismissible={!busy} scrollBody footer={<><Button variant="secondary" disabled={busy} onClick={close}>{intent?'关闭':'取消'}</Button><Button busy={busy} onClick={()=>void save()} disabled={intent!==null||needsCredential&&!credentialAvailable||api&&!document&&(!source||fields.configure_binding!=='true')}>{source?'保存配置':api?'保存候选能力':'保存数据源'}</Button></>}>
  {source&&<p className="muted">保存为新配置修订，已发布业务保持原绑定。</p>}
  <form className="stack spaced" onSubmit={event=>{event.preventDefault();void save();}}>
   <div className="resource-form">
    <ConfigurationField name="name" label="数据源名称" {...shared} locked={locked||!!source}/>
    <Field label={api?'连接类型':'数据库类型'}><Input readOnly value={api?'REST API':databaseKind==='mysql'?'MySQL':'PostgreSQL'}/></Field>
   </div>
   {api?<>
    <Field label="OpenAPI JSON / YAML 文档" required={!source} hint="本地解析，不访问远程引用；只上传脱敏测试文档。"><Input aria-label="OpenAPI JSON / YAML 文档" type="file" required={!source} disabled={locked} accept=".json,.yaml,.yml" onChange={async event=>{const file=event.target.files?.[0];setDocument('');setFilename('');setCandidates([]);if(!file)return;setBusy(true);setError('');try{const parsed=await readApiDocumentFile(file);const found=bindingDefaults(parsed.text);setDefaults(found);setFields(current=>current.configure_binding==='true'?applyDefaults(current,found):current);setDocument(parsed.text);setFilename(file.name);setCandidates(parsed.candidates);}catch(reason){setError(message(reason));}finally{setBusy(false);}}}/></Field>
    {filename&&<><div className="resource-note"><strong>{filename} · OpenAPI 文档</strong><p>以下是本地解析候选，不是已登记或已验证能力。</p></div><Table rows={candidates} rowKey={row=>row.name} columns={[{key:'name',title:'能力名称',render:row=>row.name},{key:'kind',title:'接口 / 类型',render:row=>(row.endpoint??'待确认')+' · '+resourceDisplay(row.kind)},{key:'state',title:'状态',render:()=> '待提交发现'}]}/></>}
    <Checkbox label="同时保存明确审核的 REST 绑定" checked={fields.configure_binding==='true'} disabled={locked} onChange={event=>setFields((current):Record<string,string>=>event.target.checked?applyDefaults({...current,configure_binding:'true'},defaults):{name:current.name,kind:'rest',environment:'TEST',configure_binding:'false'})}/>
    {fields.configure_binding==='true'&&<div className="resource-form">
     <ConfigurationField name="origin" label="基础地址" {...shared}/><ConfigurationField name="path" label="接口路径" {...shared}/>
     {defaults.operations.length>1&&<Field label="选用的接口" hint="来自导入的文档；也可手动填写路径和方法。"><Select aria-label="选用的接口" disabled={locked} value={(fields.method??'')+' '+(fields.path??'')} onChange={event=>{const [method,...rest]=event.target.value.split(' ');setFields(current=>({...current,method,path:rest.join(' ')}));}}><option value=" ">选择接口</option>{defaults.operations.map(op=><option key={op.method+op.path} value={op.method+' '+op.path}>{op.method+' '+op.path}</option>)}</Select></Field>}
     {fields.origin?.startsWith('http://')&&<Alert tone="amber" title="普通 http 不加密">数据和凭据会以明文在网络上传输，仅允许用于本机或内网地址（10/8、172.16/12、192.168/16）；解析到公网地址时保存会被拒绝，请改用 https。</Alert>}
     <Field label="请求方法" required><Select aria-label="请求方法" required disabled={locked} value={fields.method??''} onChange={event=>change('method',event.target.value)}><option value="">明确选择</option>{['GET','POST','PUT','PATCH','DELETE'].map(value=><option key={value}>{value}</option>)}</Select></Field>
     <Field label="认证方式" required><Select aria-label="认证方式" required disabled={locked} value={fields.authentication??''} onChange={event=>{setFields(current=>({...current,authentication:event.target.value,credential_ref:''}));}}><option value="">明确选择</option><option value="none">无认证</option><option value="bearer">持有者令牌</option><option value="api_key">API 密钥</option><option value="basic">Basic 账号密码</option></Select></Field>
     {fields.authentication==='api_key'&&<><ConfigurationField name="api_key_name" label="API 密钥 请求头或参数名" {...shared} hint="留空则使用凭据里记录的名称。"/><Field label="API 密钥 位置"><Select aria-label="API 密钥 位置" disabled={locked} value={fields.api_key_in??'header'} onChange={event=>change('api_key_in',event.target.value)}><option value="header">请求头</option><option value="query">查询参数</option></Select></Field></>}
     {['bearer','api_key','basic'].includes(fields.authentication??'')&&<IntegrationCredentialSelect kind={fields.authentication as 'bearer'|'api_key'|'basic'} sourceId={source?.id} value={fields.credential_ref??''} disabled={locked} onChange={value=>change('credential_ref',value)} onAvailable={setCredentialAvailable}/>}
     <ConfigurationField name="timeout_seconds" label="超时（秒）" {...shared} hint="5–120，默认 30。"/>
     {PermitChoice({fields,change,locked})}
    </div>}
   </>:<div className="resource-form">
    <ConfigurationField name="host" label="主机" {...shared}/><ConfigurationField name="port" label={databaseKind==='mysql'?'端口（默认 3306）':'端口（默认 5432）'} {...shared}/>
    <ConfigurationField name="database" label="数据库名称" {...shared}/><IntegrationCredentialSelect kind="database_password" sourceId={source?.id} value={fields.credential_ref??''} disabled={locked} onChange={value=>change('credential_ref',value)} onAvailable={setCredentialAvailable}/>
    <ConfigurationField name="username" label="数据库账号" {...shared}/>
    {PermitChoice({fields,change,locked})}
    {TlsChoice({fields,change,locked})}
    {databaseKind==='postgresql'&&<ConfigurationField name="schema_name" label="Schema 名称" {...shared}/>}<ConfigurationField name="table_name" label="表名称" {...shared}/>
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

export {EventConfigurationDialog as RealEventDialog} from './EventConfigurationDialog';
