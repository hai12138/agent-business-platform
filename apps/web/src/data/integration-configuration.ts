import {platformId} from './access';
import {DataError,type RecordModel} from './contracts';
import type {DiscoveryReceipt,NetworkPermitView,SourceKindName} from './integration-api';
import {readOpenApiDocument} from './openapi-document';
import {platform,type PlatformService} from './service';
import { randomId } from './webcrypto';

export interface ConfigurationReceipt {source?:RecordModel;binding?:Record<string,unknown>;discovery?:DiscoveryReceipt;capability?:RecordModel;permit?:NetworkPermitView}

/** One confirmed multi-command intent. Retained partial receipts never imply rollback or retry. */
export class ConfigurationIntent {
 private pending:Promise<ConfigurationReceipt>|undefined;
 private receipts:ConfigurationReceipt={};
 constructor(private readonly execute:(receipts:ConfigurationReceipt)=>Promise<void>){}
 snapshot():ConfigurationReceipt{return structuredClone(this.receipts);}
 confirm():Promise<ConfigurationReceipt>{this.pending??=this.execute(this.receipts).then(()=>this.snapshot());return this.pending;}
}

export class IntegrationConfigurationService {
 constructor(private readonly data:PlatformService){}
 eventIntent(fields:Record<string,string>):ConfigurationIntent{
  closed(fields,['name','source','service_identity_id','signing_credential_ref','environment']);
  if(this.data.modeFor('data-sources')!=='api'||this.data.modeFor('capabilities')!=='api'||fields.environment!=='TEST')throw new DataError('validation','真实事件配置需要两个 API 目录');
  const sourceId=platformId(fields.source),name=required(fields.name,'事件名称',160);
  const binding={id:randomId(),revision:1,kind:'event',source_id:sourceId,environment:'TEST',service_identity_id:platformId(fields.service_identity_id),signing_credential_ref:platformId(fields.signing_credential_ref),enabled:true};
  return new ConfigurationIntent(async receipts=>{
   const source=await this.data.get('data-sources',sourceId);
   if(source.source!=='api'||source.fields.kind!=='event'||source.status!=='enabled')throw new DataError('validation','请选择已登记且启用的事件来源');
   receipts.source=source;
   receipts.binding=await this.data.http.integrations.bind(sourceId,binding);
   receipts.capability=await this.data.http.integrations.detect(sourceId,name,'Event');
  });
 }
 sourceIntent(fields:Record<string,string>,documentText?:string,source?:RecordModel,binding?:Record<string,unknown>):ConfigurationIntent{
  if(this.data.modeFor('data-sources')!=='api')throw new DataError('validation','真实配置需要 API 数据源模式');
  const name=required(fields.name,'数据源名称',160),kind=fields.kind;
  if(binding&&!source)throw new DataError('validation','配置修订缺少所属数据源');
  if(source&&(source.source!=='api'||source.module!=='data-sources'||source.status!=='enabled'||source.name!==name||source.fields.kind!==kind))throw new DataError('conflict','数据源已停用或名称、类型不匹配，请重新读取');
  if(binding&&(binding.source_id!==source?.id||binding.kind!==kind||binding.environment!=='TEST'||binding.enabled!==true))throw new DataError('unsupported','当前绑定不支持此配置编辑');
  const saveBinding=async(receipts:ConfigurationReceipt,configuration:Record<string,unknown>,destination?:{host:string;port:number;database?:string})=>{
   if(!receipts.source)throw new DataError('validation','未取得数据源回执');
   if(destination&&fields.register_permit==='true'){
    receipts.permit=await this.data.http.integrations.pinPermit(receipts.source.id,destination);
    configuration={...configuration,approved_addresses:receipts.permit.addresses};
   }
   if(binding){
    const rows=await this.data.http.integrations.bindings(receipts.source.id),latest=rows.filter(row=>row.id===binding.id).sort((a,b)=>Number(b.revision)-Number(a.revision))[0];
    if(!latest||latest.revision!==binding.revision||latest.enabled!==true)throw new DataError('conflict','连接已有更新修订，请关闭后重新读取');
    configuration={...binding,...configuration,id:binding.id,revision:Number(binding.revision)+1};
   }
   receipts.binding=await this.data.http.integrations.bind(receipts.source.id,{...configuration,source_id:receipts.source.id});
  };
  const readSource=async()=>{
   if(!source)return this.data.http.integrations.createSource(name,kind as SourceKindName);
   const current=await this.data.get('data-sources',source.id);
   if(current.revision!==source.revision||current.status!=='enabled'||current.fields.kind!==kind)throw new DataError('conflict','数据源已变化，请关闭后重新读取');
   return current;
  };
  closed(fields,kind==='rest'?['name','kind','environment','configure_binding','origin','path','method','authentication','credential_ref','approved_addresses','api_key_name','api_key_in','timeout_seconds','register_permit']:['name','kind','environment','host','port','database','username','credential_ref','approved_addresses','tls','register_permit','schema_name','table_name','columns','operation','filters','writes','idempotency_column','row_limit','response_mapping']);
  if(kind==='rest'){
   if(fields.environment!=='TEST'||!['true','false'].includes(fields.configure_binding))throw new DataError('unsupported','请明确文档导入范围');
   if(fields.configure_binding==='false'&&['origin','path','method','authentication','credential_ref','approved_addresses','api_key_name','api_key_in','timeout_seconds'].some(key=>fields[key]?.trim()))throw new DataError('validation','仅导入文档时不得携带未使用的绑定配置');
   const document=documentText?.trim()?readOpenApiDocument(documentText):undefined;
   if(!document&&(!source||fields.configure_binding!=='true'))throw new DataError('validation','请选择 OpenAPI 文档或填写连接配置');
   if(document)supportedDiscoveryDocument(document);
   if(document&&this.data.modeFor('capabilities')!=='api')throw new DataError('validation','真实发现需要 API 能力目录模式');
   const configuration=fields.configure_binding==='true'?restConfiguration(fields):undefined;
   return new ConfigurationIntent(async receipts=>{
    receipts.source=await readSource();
    if(configuration){const url=new URL(String(configuration.origin));await saveBinding(receipts,configuration,{host:url.hostname,port:Number(url.port)||(url.protocol==='https:'?443:80)});}
    if(document)receipts.discovery=await this.data.http.integrations.discoverOpenApi(receipts.source.id,document);
   });
  }
  if(fields.environment!=='TEST'||kind!=='postgresql'&&kind!=='mysql')throw new DataError('unsupported','当前配置只接受明确的数据库');
  const port=Number(fields.port);if(!Number.isInteger(port)||port<1||port>65535)throw new DataError('validation','端口必须为 1–65535');
  const configuration={id:randomId(),revision:1,kind,environment:'TEST',host:required(fields.host,'主机',253),port,database:identifier(fields.database),username:identifier(fields.username),credential_ref:platformId(fields.credential_ref),approved_addresses:fields.register_permit==='true'&&!fields.approved_addresses?.trim()?['127.0.0.1']:addresses(fields.approved_addresses),...(kind==='postgresql'?{schema_name:identifier(fields.schema_name)}:{}),table_name:identifier(fields.table_name),columns:columns(fields.columns),...postgresOperation(fields,binding),...tlsOption(fields.tls),enabled:true};
  return new ConfigurationIntent(async receipts=>{
   receipts.source=await readSource();
   await saveBinding(receipts,configuration,{host:String(configuration.host),port,database:String(configuration.database)});
  });
 }
}

export function postgresOperation(fields:Record<string,string>,binding?:Record<string,unknown>):Record<string,unknown>{
 const operation=fields.operation??String(binding?.operation??'select');
 if(!['select','insert'].includes(operation))throw new DataError('validation','请选择查询或幂等写入');
 const mappings=(name:'filters'|'writes')=>{
  let rows:unknown;try{rows=fields[name]===undefined?binding?.[name]??[]:JSON.parse(fields[name]||'[]');}catch{throw new DataError('validation','字段映射须为 JSON 数组');}
  if(!Array.isArray(rows)||rows.length>100)throw new DataError('validation','字段映射须为不超过 100 项的数组');
  const inputs=new Set<string>(),destinations=new Set<string>();return rows.map(value=>{
   if(!value||typeof value!=='object'||Array.isArray(value)||Object.keys(value).sort().join(',')!=='column,input_field'||typeof value.input_field!=='string'||!value.input_field||value.input_field.length>100)throw new DataError('validation','映射须明确 input_field 和 column');
   const column=identifier(value.column);if(inputs.has(value.input_field)||name==='writes'&&destinations.has(column))throw new DataError('validation','字段映射不能重复');inputs.add(value.input_field);destinations.add(column);return {input_field:value.input_field,column};
  });
 };
 const filters=mappings('filters'),writes=mappings('writes'),key=fields.idempotency_column??String(binding?.idempotency_column??''),row_limit=Number(fields.row_limit??binding?.row_limit??100);
 if(!Number.isSafeInteger(row_limit)||row_limit<1||row_limit>1000)throw new DataError('validation','返回条数须为 1–1000');
 if(operation==='select'&&(writes.length||key.trim()))throw new DataError('validation','查询不能携带写入映射或幂等列');
 if(operation==='insert'&&(!writes.length||!key.trim()||filters.length))throw new DataError('validation','幂等写入须声明写入映射和唯一幂等列，不使用查询条件');
 const idempotency_column=key.trim()?identifier(key):null;
 if(writes.some(row=>row.column===idempotency_column))throw new DataError('validation','幂等列由平台请求填充，不能来自输入字段');
 let response_mapping:unknown=binding?.response_mapping??null;
 if(fields.response_mapping!==undefined){try{response_mapping=JSON.parse(fields.response_mapping||'null');}catch{throw new DataError('validation','响应映射须为 JSON 对象或 null');}}
 if(response_mapping!==null&&(!response_mapping||typeof response_mapping!=='object'||Array.isArray(response_mapping)))throw new DataError('validation','响应映射须为 JSON 对象或 null');
 return {operation,filters,writes,idempotency_column,row_limit,...(response_mapping!==null?{response_mapping}:fields.response_mapping!==undefined?{response_mapping:null}:{})};
}
function required(value:string|undefined,label:string,max:number):string{const result=value?.trim();if(!result||result.length>max||result.includes('\0'))throw new DataError('validation','请确认'+label);return result;}
function closed(fields:Record<string,string>,keys:string[]):void{if(Object.keys(fields).some(key=>!keys.includes(key)))throw new DataError('unsupported','存在未支持的配置字段；不会忽略协议、安全参数或接收明文凭据');}
function supportedDiscoveryDocument(document:Record<string,unknown>):void{
 const paths=document.paths;
 if(document.webhooks||!paths||typeof paths!=='object'||Array.isArray(paths)||!Object.keys(paths).length)throw new DataError('unsupported','真实发现仅接受路径（paths）操作；事件回调（Webhook）请使用独立事件配置');
 for(const methods of Object.values(paths)){
  if(!methods||typeof methods!=='object'||Array.isArray(methods))throw new DataError('validation','路径操作必须是对象');
  if(Object.keys(methods).some(key=>['head','options','trace'].includes(key)))throw new DataError('unsupported','真实发现仅支持 GET / POST / PUT / PATCH / DELETE；不会忽略其他操作');
 }
}
function restConfiguration(fields:Record<string,string>):Record<string,unknown>{
 const origin=required(fields.origin,'基础地址',500),path=required(fields.path,'接口路径',1000);
 let url:URL;try{url=new URL(origin);}catch{throw new DataError('validation','基础地址格式无效');}
 if(!['http:','https:'].includes(url.protocol)||url.username||url.password||url.search||url.hash||url.pathname!=='/'||!path.startsWith('/')||path.startsWith('//')||/[?#\r\n]/.test(path))throw new DataError('validation','连接必须使用不含凭据的基础地址与独立接口路径');
 if(!['GET','POST','PUT','PATCH','DELETE'].includes(fields.method)||!['none','bearer','api_key','basic'].includes(fields.authentication))throw new DataError('validation','请明确请求方法和认证方式');
 if(fields.authentication==='none'&&fields.credential_ref?.trim())throw new DataError('validation','无认证连接不能携带未使用的凭据引用');
 return {id:randomId(),revision:1,kind:'rest',environment:'TEST',origin,path,method:fields.method,approved_addresses:fields.register_permit==='true'&&!fields.approved_addresses?.trim()?['127.0.0.1']:addresses(fields.approved_addresses),authentication:fields.authentication,credential_ref:fields.authentication!=='none'?platformId(fields.credential_ref):null,...restExtras(fields),enabled:true};
}
function tlsOption(value:string|undefined):Record<string,unknown>{
 if(!value||value==='verify-full')return {};
 if(value!=='require'&&value!=='disable')throw new DataError('validation','请选择有效的加密方式');
 return {tls:value};
}
function restExtras(fields:Record<string,string>):Record<string,unknown>{
 const extras:Record<string,unknown>={};
 if(fields.authentication==='api_key'){
  if(fields.api_key_name?.trim()){
   if(!/^[A-Za-z0-9_-]{1,64}$/.test(fields.api_key_name.trim()))throw new DataError('validation','API 密钥 名称只能含字母、数字、下划线和连字符');
   extras.api_key_name=fields.api_key_name.trim();extras.api_key_in=fields.api_key_in==='query'?'query':'header';
  }
 }else if(fields.api_key_name?.trim())throw new DataError('validation','API 密钥 名称只用于 API 密钥 认证');
 if(fields.timeout_seconds?.trim()){
  const seconds=Number(fields.timeout_seconds);
  if(!Number.isInteger(seconds)||seconds<5||seconds>120)throw new DataError('validation','超时须为 5–120 秒');
  extras.timeout_seconds=seconds;
 }
 return extras;
}
function identifier(value:string|undefined):string{const result=required(value,'明确的数据库标识符',63);if(!/^[A-Za-z_][A-Za-z0-9_]*$/.test(result))throw new DataError('validation','数据库标识符格式无效');return result;}
function columns(value:string|undefined):string[]{const result=required(value,'列白名单',6400).split(',').map(identifier);if(result.length>100||new Set(result).size!==result.length)throw new DataError('validation','列白名单须为 1–100 个不重复字段');return result;}
function addresses(value:string|undefined):string[]{
 const result=required(value,'审核 IP 地址',1000).split(',').map(value=>value.trim());
 if(result.length>20||new Set(result).size!==result.length)throw new DataError('validation','审核 IP 须为 1–20 个不重复地址');
 for(const ip of result){
  const v4=/^\d{1,3}(\.\d{1,3}){3}$/.test(ip)&&ip.split('.').every(part=>Number(part)<=255);
  let v6=false;try{v6=ip.includes(':')&&new URL('http://['+ip+']/').hostname.startsWith('[');}catch{ /* Invalid literal; no DNS lookup. */ }
  if(!v4&&!v6)throw new DataError('validation','只接受明确审核的 IP 字面量，不以主机名推断许可');
 }
 return result;
}
export const integrationConfiguration=new IntegrationConfigurationService(platform);
