import { platformId } from './access';
import { DataError, type RecordModel } from './contracts';
import type { FieldMapping } from './resource-registry';

interface Transport { request(path:string,method?:string,body?:unknown):Promise<unknown> }
export type IntegrationModule='data-sources'|'capabilities';
export type IntegrationCredentialKind='bearer'|'database_password'|'callback_secret'|'api_key'|'basic';
export type StoredCredentialKind='bearer'|'database_password'|'api_key'|'basic';
export interface IntegrationCredentialReference {id:string;name:string;kind:IntegrationCredentialKind;available:boolean;stored:boolean}
/** Plaintext fields of one credential; only ever sent to the platform or returned by an audited reveal. */
export type CredentialSecret={password?:string;token?:string;value?:string;username?:string;name?:string;in?:'header'|'query'};
export interface StoredCredentialView {id:string;name:string;kind:StoredCredentialKind;sourceId:string|null;revision:number;masked:Record<string,string>}
export interface RevealedCredential {id:string;kind:StoredCredentialKind;revision:number;secret:Record<string,string>}
export interface NetworkPermitView {id:string;sourceId:string;host:string;port:number;database:string|null;addresses:string[];revision:number;resolvedAt:string}
export type SourceKindName='rest'|'postgresql'|'mysql'|'event';
export const databaseKinds=['postgresql','mysql'] as const;
export interface DiscoveryReceipt {id:string;sourceId:string;kind:'openapi'|'postgresql';candidates:{id:string;name:string;kind:'Query'|'Action'|'Event';locator:string}[];metadata?:{bindingId:string;revision:number;relation:string;columns:{name:string;type:string;nullable:boolean}[]}}
export interface DiscoveryBinding {id:string;revision:number;sourceId:string;relation:string;columns:string[];enabled:boolean}
export interface DiscoveryJobReceipt {id:string;requestId:string;bindingId:string;bindingRevision:number;state:'queued'|'running'|'completed'|'failed'|'rejected';resultId:string|null}
export interface CapabilityTestReceipt {
 id:string; requestId:string; revision:number; capabilityId:string; version:number;
 state:'queued'|'dispatching'|'passed'|'failed'|'result_unknown'|'rejected';
 output:Record<string,unknown>; updatedAt:string;
}

/** Platform-owned catalog; versioned view keys are not platform resource identifiers. */
export class IntegrationRepository {
 constructor(private readonly http:Transport) {}
 async credentialReferences(kind:IntegrationCredentialKind,sourceId?:string):Promise<IntegrationCredentialReference[]>{
  const rows=await this.http.request('/data-sources/credential-references?kind='+kind+(sourceId?'&source_id='+platformId(sourceId):''));
  if(!Array.isArray(rows)||rows.length>500)throw invalid();
  const seen=new Set<string>();return rows.map(value=>{
   const row=object(value),id=platformId(row.id);
   if(row.kind!==kind||row.environment!=='TEST'||typeof row.available!=='boolean'||seen.has(id)||Object.keys(row).some(key=>!['id','name','kind','environment','available','stored'].includes(key)))throw invalid();
   const name=text(row.name);if(!name.trim()||name.length>160)throw invalid();seen.add(id);
   return {id,name,kind,available:row.available,stored:row.stored===true};
  });
 }
 async createCredential(input:{name:string;kind:StoredCredentialKind;secret:CredentialSecret;sourceId?:string}):Promise<StoredCredentialView>{
  return storedCredential(await this.http.request('/integration-credentials','POST',{name:input.name,kind:input.kind,secret:input.secret,...(input.sourceId?{source_id:platformId(input.sourceId)}:{})}));
 }
 async replaceCredential(id:string,input:{secret:CredentialSecret;name?:string}):Promise<StoredCredentialView>{
  return storedCredential(await this.http.request('/integration-credentials/'+platformId(id),'PUT',{secret:input.secret,...(input.name?{name:input.name}:{})}));
 }
 async disableCredential(id:string):Promise<StoredCredentialView>{
  return storedCredential(await this.http.request('/integration-credentials/'+platformId(id)+'/disable','POST',{}));
 }
 async revealCredential(id:string):Promise<RevealedCredential>{
  const row=object(await this.http.request('/integration-credentials/'+platformId(id)+'/reveal','POST',{}));
  const secret=object(row.secret);if(Object.values(secret).some(value=>typeof value!=='string'))throw invalid();
  return {id:platformId(row.id),kind:choice(row.kind,['bearer','database_password','api_key','basic']),revision:positive(row.revision),secret:secret as Record<string,string>};
 }
 async pinPermit(sourceId:string,input:{host:string;port:number;database?:string}):Promise<NetworkPermitView>{
  return permitView(await this.http.request('/data-sources/'+platformId(sourceId)+'/network-permit','PUT',{host:input.host,port:input.port,...(input.database?{database:input.database}:{})}));
 }
 async permits(sourceId:string):Promise<NetworkPermitView[]>{
  const rows=await this.http.request('/data-sources/'+platformId(sourceId)+'/network-permits');if(!Array.isArray(rows)||rows.length>100)throw invalid();return rows.map(permitView);
 }
 async resolvePermit(sourceId:string,permitId:string):Promise<NetworkPermitView>{
  return permitView(await this.http.request('/data-sources/'+platformId(sourceId)+'/network-permits/'+platformId(permitId)+'/resolve','POST',{}));
 }
 async bindings(sourceId:string):Promise<Record<string,unknown>[]> {
  const rows=await this.http.request('/data-sources/'+platformId(sourceId)+'/bindings');if(!Array.isArray(rows))throw invalid();
  const keys=new Set<string>();
  return rows.map(value=>{const row=object(value),key=platformId(row.id)+'@'+positive(row.revision);
   if(row.source_id!==sourceId||row.environment!=='TEST'||typeof row.enabled!=='boolean'||keys.has(key))throw invalid();
   choice(row.kind,['rest','postgresql','mysql','event']);keys.add(key);return row;
  });
 }
 async discoveryBindings(sourceId:string):Promise<DiscoveryBinding[]>{
  const rows=await this.http.request('/data-sources/'+platformId(sourceId)+'/bindings');if(!Array.isArray(rows))throw invalid();
  const latest=new Map<string,Record<string,unknown>>();
  for(const value of rows){const row=object(value),id=platformId(row.id),revision=positive(row.revision);if(row.source_id!==sourceId||row.environment!=='TEST')throw invalid();const previous=latest.get(id);if(!previous||revision>positive(previous.revision))latest.set(id,row);else if(revision===previous.revision)throw invalid();}
  return [...latest.values()].filter(row=>(row.kind==='postgresql'||row.kind==='mysql')&&row.operation==='select').map(row=>{
   if(typeof row.enabled!=='boolean'||!Array.isArray(row.columns))throw invalid();
   return {id:platformId(row.id),revision:positive(row.revision),sourceId,relation:text(row.schema_name)+'.'+text(row.table_name),columns:row.columns.map(text),enabled:row.enabled};
  });
 }
 async discoveryHistory(sourceId:string):Promise<DiscoveryReceipt[]>{
  const rows=await this.http.request('/data-sources/'+platformId(sourceId)+'/discovery');if(!Array.isArray(rows))throw invalid();return rows.map(row=>discoveryReceipt(row,sourceId));
 }
 async prepareDiscovery(binding:DiscoveryBinding,requestId:string):Promise<DiscoveryJobReceipt>{
  return discoveryJob(await this.http.request('/data-sources/'+platformId(binding.sourceId)+'/discovery/postgresql','POST',{request_id:platformId(requestId),binding_id:platformId(binding.id),binding_revision:positive(binding.revision)}),binding,requestId);
 }
 async discoveryResult(binding:DiscoveryBinding,requestId:string,id:string):Promise<DiscoveryJobReceipt>{
  const row=discoveryJob(await this.http.request('/data-sources/'+platformId(binding.sourceId)+'/discovery/jobs/'+platformId(id)),binding,requestId);if(row.id!==id)throw invalid();return row;
 }
 async discoveryRequest(binding:DiscoveryBinding,requestId:string):Promise<DiscoveryJobReceipt>{
  return discoveryJob(await this.http.request('/data-sources/'+platformId(binding.sourceId)+'/discovery/requests/'+platformId(requestId)),binding,requestId);
 }
 async detect(sourceId:string,name:string,kind:'Query'|'Action'|'Event',requestId?:string):Promise<RecordModel>{
  const row=capabilityRecord(await this.http.request('/enterprise-capabilities','POST',{source_id:platformId(sourceId),name,kind,...(requestId?{request_id:platformId(requestId)}:{})}));
  if(row.fields.provider!==sourceId||row.fields.kind!==kind||row.status!=='Detected')throw invalid();return row;
 }
 async creationRequest(requestId:string):Promise<RecordModel>{return capabilityRecord(await this.http.request('/enterprise-capability-requests/'+platformId(requestId)));}
 async discoverOpenApi(sourceId:string,document:Record<string,unknown>):Promise<DiscoveryReceipt>{
  return discoveryReceipt(await this.http.request('/data-sources/'+platformId(sourceId)+'/discovery/openapi','POST',{document}),sourceId);
 }
 async createSource(name:string,kind:SourceKindName,requestId?:string):Promise<RecordModel>{
  const row=sourceRecord(await this.http.request('/data-sources','POST',{name,kind,...(requestId?{request_id:platformId(requestId)}:{})}));
  if(row.fields.kind!==kind||row.name!==name)throw invalid();return row;
 }
 async sourceCreationRequest(requestId:string):Promise<RecordModel>{return sourceRecord(await this.http.request('/data-sources/requests/'+platformId(requestId)));}
 async bind(sourceId:string,configuration:Record<string,unknown>):Promise<Record<string,unknown>>{
  if(configuration.source_id!==platformId(sourceId)||configuration.environment!=='TEST')throw invalid();
  const row=object(await this.http.request('/data-sources/'+sourceId+'/bindings','POST',configuration));
  if(row.source_id!==sourceId||row.id!==configuration.id||row.revision!==configuration.revision||row.kind!==configuration.kind||row.environment!=='TEST')throw invalid();
  return row;
 }
 async mapping(record:RecordModel):Promise<FieldMapping[]>{
  if(record.source!=='api'||record.module!=='capabilities')throw invalid();
  const value=JSON.parse(text(record.fields.contract));if(value===null)return [];
  const contract=object(value),provider=object(contract.provider),properties=object(object(contract.output_schema).properties);
  if(platformId(provider.source_id)!==record.fields.provider)throw invalid();
  const rows=await this.http.request('/data-sources/'+platformId(provider.source_id)+'/bindings');
  if(!Array.isArray(rows))throw invalid();
  const matches=rows.map(object).filter(row=>row.id===provider.binding_id&&row.revision===provider.revision);
  if(matches.length!==1||matches[0].source_id!==provider.source_id||matches[0].environment!==contract.environment)throw invalid();
  const binding=matches[0];
  if(!['rest','postgresql','mysql'].includes(text(binding.kind)))throw new DataError('unsupported','事件契约由独立事件配置管理，不使用响应字段映射');
  const fields=object(binding.response_mapping).fields;if(!Array.isArray(fields))throw invalid();
  return fields.map(value=>{
   const field=object(value),path=field.source,target=text(field.target),schema=object(properties[target]);
   if(!Array.isArray(path)||!path.length||path.some(part=>typeof part!=='string'||!/^[A-Za-z_][A-Za-z0-9_]*$/.test(part)))throw new DataError('unsupported','当前编辑器不改写数组索引或带分隔符的字段路径；原契约保持不变');
   if(typeof field.required!=='boolean')throw invalid();
   const transform=choice(field.transform,['identity','trim','mask_phone']);
   return {source:path.join('.'),target,required:field.required,transform:{identity:'保持原值',trim:'去除首尾空格',mask_phone:'按手机号规则脱敏'}[transform],type:text(schema.type)};
  });
 }
 async transition(record:RecordModel,action:'review'|'publish'|'revise'|'disable'|'deprecate'):Promise<RecordModel>{
  if(record.source!=='api'||record.module!=='capabilities')throw new DataError('validation','真实能力操作只接受平台精确版本');
  const result=capabilityRecord(await this.http.request(capabilityPath(record.id)+'/'+action,'POST',{expected_revision:positive(record.revision)}));
  if(result.fields.capability_id!==record.fields.capability_id||action!=='revise'&&result.id!==record.id||action==='revise'&&Number(result.fields.version)<=Number(record.fields.version))throw invalid();
  return result;
 }
 async saveMapping(record:RecordModel,mapping:FieldMapping[]):Promise<RecordModel>{
  if(record.source!=='api'||record.module!=='capabilities'||!['Candidate','Review','Test'].includes(record.status))throw new DataError('conflict','请先确认完整候选契约；已发布版本必须另建修订');
  const contract=object(JSON.parse(text(record.fields.contract))),provider=object(contract.provider);
  if(contract.environment!=='TEST'||platformId(provider.source_id)!==record.fields.provider)throw invalid();
  const schema=object(contract.output_schema),properties=object(schema.properties),required=schema.required;
  if(!Array.isArray(required)||required.some(key=>typeof key!=='string')||!mapping.length||mapping.length>100||new Set(mapping.map(field=>field.target)).size!==mapping.length)throw invalid();
  if(required.some(key=>!mapping.some(field=>field.target===key&&field.required)))throw new DataError('validation','必要输出字段不得移除或降级');
  const fields=mapping.map(field=>{
   const target=object(properties[field.target]);
   if(field.type&&field.type!==target.type)throw new DataError('validation','字段类型必须保持已确认契约');
   if(!/^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*$/.test(field.source))throw new DataError('unsupported','当前映射编辑接受明确的对象字段路径；复杂路径保持原契约');
   const transform=field.transform==='保持原值'?'identity':field.transform==='去除首尾空格'?'trim':field.transform==='按手机号规则脱敏'?'mask_phone':null;
   if(!transform)throw new DataError('unsupported','真实契约仅接受明确的恒等、去空格或手机号脱敏转换');
   return {source:field.source.split('.'),target:field.target,required:field.required,transform};
  });
  const path='/data-sources/'+platformId(provider.source_id)+'/bindings';
  const rows=await this.http.request(path);if(!Array.isArray(rows))throw invalid();
  const bindings=rows.map(object),binding=bindings.find(row=>row.id===provider.binding_id&&row.revision===provider.revision);
  if(!binding||binding.source_id!==provider.source_id||binding.environment!=='TEST'||binding.enabled!==true||!['rest','postgresql','mysql'].includes(text(binding.kind)))throw new DataError('conflict','当前精确提供方绑定不可编辑');
  const revision=Math.max(...bindings.filter(row=>row.id===binding.id).map(row=>positive(row.revision)))+1;
  if(revision!==positive(binding.revision)+1)throw new DataError('conflict','提供方绑定已有更新修订，请先核对当前配置；不会恢复旧连接或停用状态');
  const next={...binding,revision,response_mapping:{fields}};
  const saved=object(await this.http.request(path,'POST',next));
  if(saved.id!==binding.id||saved.revision!==revision||saved.source_id!==provider.source_id)throw invalid();
  // Separate immutable binding receipt is retained if the subsequent revision-bound save fails.
  const result=capabilityRecord(await this.http.request(capabilityPath(record.id)+'/contract','PUT',{expected_revision:record.revision,contract:{...contract,provider:{...provider,revision}}}));
  if(result.id!==record.id)throw invalid();
  return result;
 }
 async prepareTest(key:string,requestId:string,input:Record<string,unknown>):Promise<CapabilityTestReceipt>{
  const result=testReceipt(await this.http.request(capabilityPath(key)+'/tests','POST',{request_id:platformId(requestId),input:object(input)}),key);
  if(result.requestId!==requestId)throw invalid();
  return result;
 }
 async configureContract(record:RecordModel,contract:Record<string,unknown>):Promise<RecordModel>{
  if(record.source!=='api'||record.module!=='capabilities'||!['Detected','Candidate','Review','Test'].includes(record.status))throw new DataError('conflict','请使用未发布的能力版本');
  const provider=object(contract.provider);
  if(contract.environment!=='TEST'||contract.kind!==record.fields.kind||provider.source_id!==record.fields.provider)throw invalid();
  const result=capabilityRecord(await this.http.request(capabilityPath(record.id)+'/contract','PUT',{expected_revision:positive(record.revision),contract}));
  if(result.id!==record.id||result.revision!==record.revision+1||result.status!=='Candidate')throw invalid();return result;
 }
 async attachTest(runId:string,key:string):Promise<RecordModel>{
  const result=capabilityRecord(await this.http.request('/capability-tests/'+platformId(runId)+'/attach','POST',{}));
  if(result.id!==key||result.status!=='Test')throw invalid();return result;
 }
 async testResult(id:string,key:string):Promise<CapabilityTestReceipt>{
  const result=testReceipt(await this.http.request('/capability-tests/'+platformId(id)),key);
  if(result.id!==id)throw invalid();
  return result;
 }
 async testRequest(key:string,requestId:string):Promise<CapabilityTestReceipt>{
  const row=testReceipt(await this.http.request(capabilityPath(key)+'/test-requests/'+platformId(requestId)),key);
  if(row.requestId!==requestId)throw invalid();return row;
 }
 async list(module:IntegrationModule):Promise<RecordModel[]> {
  const result:RecordModel[]=[];
  for(let offset=0;offset<10000;offset+=100){
   const body=await this.http.request((module==='data-sources'?'/data-sources':'/enterprise-capabilities')+'?limit=100&offset='+offset);
   if(!Array.isArray(body)||body.length>100)throw invalid();
   result.push(...body.map(row=>module==='data-sources'?sourceRecord(row):capabilityRecord(row)));
   if(body.length<100){if(new Set(result.map(row=>row.id)).size!==result.length)throw invalid();return result;}
  }
  throw new DataError('validation','目录超过当前读取范围，请缩小查询；未返回截断的成功结果');
 }
 async get(module:IntegrationModule,id:string):Promise<RecordModel> {
  const row=module==='data-sources'?sourceRecord(await this.http.request('/data-sources/'+platformId(id))):capabilityRecord(await this.http.request(capabilityPath(id)));
  if(row.id!==id)throw invalid();
  return row;
 }
}

function invalid(){return new DataError('validation','集成服务返回的契约格式无效');}
function discoveryReceipt(value:unknown,sourceId:string):DiscoveryReceipt{
 const row=object(value);if(row.source_id!==sourceId||!Array.isArray(row.candidates))throw invalid();
 let metadata:DiscoveryReceipt['metadata'];
 if(row.metadata!=null){const data=object(row.metadata),binding=object(data.binding);if(binding.source_id!==sourceId||!Array.isArray(data.columns))throw invalid();metadata={bindingId:platformId(binding.binding_id),revision:positive(binding.revision),relation:text(data.schema_name)+'.'+text(data.table_name),columns:data.columns.map(value=>{const field=object(value);if(typeof field.nullable!=='boolean')throw invalid();return {name:text(field.name),type:text(field.data_type),nullable:field.nullable};})};}
 return {id:platformId(row.id),sourceId,kind:choice(row.kind,['openapi','postgresql']),metadata,candidates:row.candidates.map(value=>{const item=object(value);return {id:platformId(item.capability_id),name:text(item.name),kind:choice(item.kind,['Query','Action','Event']),locator:text(item.locator)};})};
}
function discoveryJob(value:unknown,binding:DiscoveryBinding,requestId:string):DiscoveryJobReceipt{
 const row=object(value),reference=object(row.binding);
 if(row.request_id!==requestId||reference.source_id!==binding.sourceId||reference.binding_id!==binding.id||reference.revision!==binding.revision)throw invalid();
 return {id:platformId(row.id),requestId,bindingId:binding.id,bindingRevision:binding.revision,state:choice(row.state,['queued','running','completed','failed','rejected']),resultId:row.result_id===null?null:platformId(row.result_id)};
}
function testReceipt(value:unknown,key:string):CapabilityTestReceipt{
 const row=object(value),reference=object(row.capability),capabilityId=platformId(reference.capability_id),version=positive(reference.version);
 if(capabilityId+'@'+version!==key)throw invalid();
 const state=choice(row.state,['queued','dispatching','passed','failed','result_unknown','rejected']);
 return {id:platformId(row.id),requestId:platformId(row.request_id),revision:positive(row.revision),capabilityId,version,state,output:state==='passed'?object(row.output):{},updatedAt:text(row.updated_at)};
}
function object(value:unknown):Record<string,unknown>{if(!value||typeof value!=='object'||Array.isArray(value))throw invalid();return value as Record<string,unknown>;}
function text(value:unknown):string{if(typeof value!=='string')throw invalid();return value;}
function positive(value:unknown):number{if(typeof value!=='number'||!Number.isSafeInteger(value)||value<1)throw invalid();return value;}
function choice<T extends string>(value:unknown,choices:readonly T[]):T{if(typeof value!=='string'||!choices.includes(value as T))throw invalid();return value as T;}
function capabilityPath(key:string):string{
 const parts=key.split('@');if(parts.length!==2||!/^[1-9]\d*$/.test(parts[1]))throw invalid();
 return '/enterprise-capabilities/'+platformId(parts[0])+'/versions/'+positive(Number(parts[1]));
}
function sourceRecord(value:unknown):RecordModel{
 const row=object(value),kind=choice(row.kind,['rest','postgresql','mysql','event']);
 if(typeof row.enabled!=='boolean')throw invalid();
 return {id:platformId(row.id),module:'data-sources',name:text(row.name),revision:positive(row.revision),status:row.enabled?'enabled':'disabled',source:'api',updatedAt:text(row.updated_at),description:'平台数据源；连接与执行状态由独立证据确认',links:[],fields:{kind,type:{rest:'REST API',postgresql:'PostgreSQL',mysql:'MySQL',event:'Event'}[kind],health:'尚未读取连接验证证据',endpoint:'由独立提供方绑定指定',environment:'按绑定区分'}};
}
function capabilityRecord(value:unknown):RecordModel{
 const row=object(value),id=platformId(row.id),version=positive(row.version),source=platformId(row.source_id);
 const kind=choice(row.kind,['Query','Action','Event']),state=choice(row.state,['Detected','Candidate','Review','Test','Published','Disabled','Deprecated']);
 const contract=row.contract===null?null:object(row.contract);
 const evidence=row.test_evidence===null?null:object(row.test_evidence);
 if(evidence&&typeof evidence.passed!=='boolean')throw invalid();
 return {id:id+'@'+version,module:'capabilities',name:text(row.name),revision:positive(row.revision),status:state,source:'api',updatedAt:text(row.updated_at),description:contract?text(contract.semantics):'待确认的发现候选',links:[source],fields:{capability_id:id,version,scope:'enterprise',kind,provider:source,candidate_state:state,contract_validation:evidence?(evidence.passed?'通过':'未通过'):'待验证',contract:JSON.stringify(contract),input:contract?JSON.stringify(object(contract.input_schema)):'待确认',output:contract?JSON.stringify(object(contract.output_schema)):'待确认',contract_digest:row.contract_digest===null?'':text(row.contract_digest),test_evidence:JSON.stringify(evidence)}};
}

function storedCredential(value:unknown):StoredCredentialView{
 const row=object(value),masked=object(row.masked);
 if(Object.values(masked).some(item=>typeof item!=='string'))throw invalid();
 return {id:platformId(row.id),name:text(row.name),kind:choice(row.kind,['bearer','database_password','api_key','basic']),sourceId:row.source_id===null||row.source_id===undefined?null:platformId(row.source_id),revision:positive(row.revision),masked:masked as Record<string,string>};
}
function permitView(value:unknown):NetworkPermitView{
 const row=object(value);if(!Array.isArray(row.addresses)||row.addresses.some(item=>typeof item!=='string'))throw invalid();
 return {id:platformId(row.id),sourceId:platformId(row.source_id),host:text(row.host),port:positive(row.port),database:typeof row.database==='string'?row.database:null,addresses:row.addresses as string[],revision:positive(row.revision),resolvedAt:text(row.resolved_at)};
}
