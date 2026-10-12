import { DataError, type Module, type RecordModel, type Scalar } from './contracts';
import { platform, type PlatformService } from './service';
import { previewDatabaseFields, previewDatabaseSample } from './resource-fixtures';
import { API_DOCUMENT_MAX_BYTES, readOpenApiDocument } from './openapi-document';
export interface Candidate {name:string;kind:'Query'|'Action'|'Event';input:string;output:string;mapping?:FieldMapping[];sample?:Record<string,unknown>;requestSample?:Record<string,unknown>;endpoint?:string;requestSchema?:Record<string,unknown>;responseSchema?:Record<string,unknown>;authentication?:string[]}
export interface FieldMapping {source:string;target:string;required:boolean;transform:string;type?:string;enum?:Scalar[]}
export interface SchemaTable {name:string;fields:{name:string;type:string;required:boolean;sensitivity:string}[];relations?:{from:string;to:string;kind:'declared'|'candidate';description:string}[]}
export function readJson<T>(value:Scalar|undefined,fallback:T):T { try{return JSON.parse(String(value??'')) as T;}catch{return fallback;} }
const modules:Module[]=['businesses','agents','platform-roles','business-roles','knowledge','requirements','data-sources','capabilities','events','plugins','assets','models','policies','deployments','channels','instances','work','documents','tests'];
async function fresh(record:RecordModel,service:PlatformService){const latest=await service.get(record.module,record.id);if(latest.revision!==record.revision)throw new DataError('conflict','记录已被修改，请刷新后重新确认');return latest;}
function includesReference(value:unknown,id:string):boolean {
 if(value===id)return true;if(Array.isArray(value))return value.some(item=>includesReference(item,id));
 if(value&&typeof value==='object')return Object.values(value).some(item=>includesReference(item,id));
 if(typeof value==='string'&&(value.startsWith('{')||value.startsWith('['))){try{return includesReference(JSON.parse(value),id);}catch{return false;}}
 return false;
}
export async function registryAssets(service:PlatformService=platform) {return (await Promise.all(modules.filter(module=>!['requirements','documents','work'].includes(module)).map(module=>service.list(module)))).flat();}
export function directResourceDependencies(record:RecordModel,all:RecordModel[]){return all.filter(row=>row.id!==record.id&&(record.links.includes(row.id)||Object.values(record.fields).some(value=>includesReference(value,row.id))));}
export function resourceDependents(id:string,all:RecordModel[]){const ids=new Set([id]);const result:RecordModel[]=[];let changed=true;while(changed){changed=false;for(const row of all)if(!ids.has(row.id)&&[...ids].some(target=>row.links.includes(target)||Object.values(row.fields).some(value=>includesReference(value,target)))){ids.add(row.id);result.push(row);changed=true;}}return result;}
export async function resourceImpact(id:string,service:PlatformService=platform) {
 if(modules.some(module=>service.modeFor(module)==='api'))throw new DataError('unsupported','真实跨资源依赖查询尚无完整 API Contract；不会以预览引用数判断删除安全');
 const all=(await Promise.all(modules.map(module=>service.list(module)))).flat();const ids=new Set([id]);const result:RecordModel[]=[];
 let changed=true;while(changed){changed=false;for(const row of all)if(!ids.has(row.id)&&[...ids].some(target=>row.links.includes(target)||Object.values(row.fields).some(value=>includesReference(value,target)))){ids.add(row.id);result.push(row);changed=true;}}
 return result;
}
export async function discoverCandidates(source:RecordModel,service:PlatformService=platform,selectedNames?:string[]) {
 const latest=await fresh(source,service);if(['Deprecated','disabled'].includes(latest.status))throw new DataError('conflict','已弃用或停用的数据源禁止新增候选');
 const candidates=readJson<Candidate[]>(latest.fields.discovery_candidates,[]);
 if(!candidates.length)throw new DataError('validation','尚无候选契约，请导入 API 文档或配置结构发现范围');
 if(selectedNames&&!selectedNames.length)throw new DataError('validation','请选择至少一个候选');
 if(selectedNames?.some(name=>!candidates.some(row=>row.name===name)))throw new DataError('validation','候选已改变，请重新发现');
 const existing=await service.list('capabilities');const result:RecordModel[]=[];
 for(const candidate of candidates.filter(row=>!selectedNames||selectedNames.includes(row.name))){const found=existing.find(row=>row.fields.provider===source.id&&row.name===candidate.name&&row.fields.scope==='enterprise');if(found){result.push(found);continue;}
 result.push(await service.create('capabilities',{name:candidate.name,description:'由数据源发现，等待人工 Review 与测试；未授权生产执行',status:'Draft',fields:{scope:'enterprise',kind:candidate.kind,provider:source.id,input:candidate.input,output:candidate.output,version:'0.1.0-draft',candidate_state:'Needs Confirmation',contract_validation:'待验证',mapping:JSON.stringify(candidate.mapping??[]),sample:JSON.stringify(candidate.sample??{}),request_sample:JSON.stringify(candidate.requestSample??{}),endpoint:candidate.endpoint??'',request_schema:JSON.stringify(candidate.requestSchema??{}),response_schema:JSON.stringify(candidate.responseSchema??{}),authentication:JSON.stringify(candidate.authentication??[])},links:[source.id]}));}
 return result;
}
export async function inspectSourceSchema(source:RecordModel,service:PlatformService=platform) {
 const latest=await fresh(source,service);
 if(['Deprecated','disabled'].includes(latest.status))throw new DataError('conflict','已弃用或停用来源不能启动新发现');
 const schema=readJson<SchemaTable[]>(latest.fields.schema,[]);
 if(!schema.length)throw new DataError('validation','当前来源没有结构元数据，请先导入或配置受控范围');
 return schema;
}
export async function simulateSourceQuery(source:RecordModel,service:PlatformService=platform) {
 if(source.source==='api'||service.modeFor('data-sources')==='api')throw new DataError('unsupported','真实查询需要已确认契约和独立测试回执，不能使用预览样例');
 await inspectSourceSchema(source,service);
 const candidates=readJson<Candidate[]>(source.fields.discovery_candidates,[]);
 if(!candidates.length)throw new DataError('validation','没有可测试的候选');
 return {environment:'Simulation / Mock',source:source.id,result:candidates[0].sample??previewDatabaseSample,productionWrite:false};
}
export async function deprecateResource(record:RecordModel,reason:string,service:PlatformService=platform) {
 const latest=await fresh(record,service);if(record.module!=='data-sources')throw new DataError('validation','请在资源所属模块进行版本治理');
 if(!reason.trim())throw new DataError('validation','请记录弃用原因');
 return service.save({...latest,status:'Deprecated',fields:{...latest.fields,deprecation_reason:reason,deprecated_at:new Date().toISOString()}});
}
export async function deleteUnusedConnection(record:RecordModel,service:PlatformService=platform) {
 const latest=await fresh(record,service);if(latest.module!=='data-sources'||latest.fields.environment!=='TEST')throw new DataError('validation','仅允许删除无依赖的测试连接配置');
 if((await resourceImpact(latest.id,service)).length)throw new DataError('conflict','资源仍被业务、部署或运行实例引用，禁止删除');
 await service.remove(latest);
}
export function mapEnterpriseOutput(input:Record<string,unknown>,mapping:FieldMapping[]) {
 if(!mapping.length)throw new DataError('validation','请配置字段映射');
 const output:Record<string,unknown>={};
 for(const field of mapping){if(!field.source||!field.target)throw new DataError('validation','映射字段不能为空');
 let value=field.source.split('.').reduce<unknown>((current,key)=>current&&typeof current==='object'?Reflect.get(current,key):undefined,input);
 if((value===undefined||value===null)&&field.required)throw new DataError('validation','缺少必填来源字段：'+field.source);
 if(value!=null&&(field.transform==='去除首尾空格'||field.transform==='敏感信息脱敏')){
  if(typeof value!=='string')throw new DataError('validation','转换只接受字符串：'+field.source);
  value=field.transform==='去除首尾空格'?value.trim():value.replace(/.(?=.{4})/g,'*');
 }
 if(value!=null&&field.type){const valid=field.type==='array'?Array.isArray(value):field.type==='integer'?typeof value==='number'&&Number.isInteger(value):field.type==='number'?typeof value==='number'&&Number.isFinite(value):field.type==='object'?typeof value==='object'&&!Array.isArray(value):typeof value===field.type;if(!valid)throw new DataError('validation','字段类型不符合契约：'+field.source+' / '+field.type);}
 if(value!=null&&field.enum&&!field.enum.includes(value as Scalar))throw new DataError('validation','字段枚举不在契约范围：'+field.source);
 output[field.target]=value==null?null:value;
 }return output;
}
export async function saveEnterpriseMapping(record:RecordModel,mapping:FieldMapping[],sample:Record<string,unknown>,service:PlatformService=platform) {
 if(record.source==='api'||service.modeFor('capabilities')==='api')return service.http.integrations.saveMapping(await fresh(record,service),mapping);
 const latest=await fresh(record,service);if(latest.fields.scope!=='enterprise')throw new DataError('validation','资源目录只编辑 Enterprise Capability');
 if(latest.status==='Published')throw new DataError('conflict','已发布契约不可变，请先进入修订草稿');
 for(const locked of readJson<FieldMapping[]>(latest.fields.mapping,[]).filter(field=>field.required)){const next=mapping.find(field=>field.target===locked.target);if(!next?.required||next.type!==locked.type)throw new DataError('validation','必要输出字段和类型不得移除或降级：'+locked.target);}
 mapEnterpriseOutput(sample,mapping);
 return service.save({...latest,fields:{...latest.fields,mapping:JSON.stringify(mapping),sample:JSON.stringify(sample),contract_validation:'待验证',candidate_state:'Needs Confirmation'}});
}
export async function validateEnterpriseMapping(record:RecordModel,service:PlatformService=platform) {
 const latest=await fresh(record,service);if(latest.fields.scope!=='enterprise')throw new DataError('validation','只接受 Enterprise Capability');
 const mapping=readJson<FieldMapping[]>(latest.fields.mapping,[]);const sample=readJson<Record<string,unknown>>(latest.fields.sample,{});
 const output=mapEnterpriseOutput(sample,mapping);
 if(!mapping.some(field=>field.required))throw new DataError('validation','请指定必要输出字段与拒绝用例');
 let rejected=false;try{mapEnterpriseOutput({},mapping);}catch{rejected=true;}
 if(!rejected)throw new DataError('validation','缺失必要来源字段必须拒绝');
 if(latest.status!=='Published')await service.save({...latest,fields:{...latest.fields,contract_validation:'通过',mapping_validated:true,validation_evidence:JSON.stringify({normal:output,missingRequired:'DENY',productionAuthorized:false})}});
 return {output,checks:[{name:'正常响应字段映射',result:'PASS'},{name:'缺少必要来源字段',result:'预期拒绝 PASS'},{name:'生产执行授权',result:'未授予'}]};
}
export async function saveEventConfiguration(input:Record<string,string>,service:PlatformService=platform) {
 for(const key of ['name','source','signature_ref','event_id','correlation'])if(!input[key]?.trim())throw new DataError('validation','请填写事件来源、鉴权、幂等标识和实例关联');
 if(!input.signature_ref.startsWith('credential://'))throw new DataError('validation','鉴权只接受 credential:// 凭据引用');
 const source=await service.get('data-sources',input.source);
 if(['Deprecated','disabled'].includes(source.status))throw new DataError('conflict','已弃用或停用的来源不得新建事件 Binding');
 const event=await service.create('events',{name:input.name,description:'外部事件契约草稿；未接收生产事件',status:'Draft',fields:input,links:[source.id]});
 await service.create('capabilities',{name:input.name,description:'External Event Candidate；需验签、关联、幂等和乱序校验，不自动推进业务',status:'Draft',fields:{scope:'enterprise',kind:'Event',provider:source.id,event_config:event.id,version:'0.1.0-draft',input:input.event_id+', signature, timestamp, sequence, '+input.correlation,output:'event_id, instance_reference',candidate_state:'Needs Confirmation',contract_validation:'待验证',mapping:JSON.stringify([{source:input.event_id,target:'event_id',required:true,transform:'保持原值'},{source:input.correlation,target:'instance_reference',required:true,transform:'保持原值'}]),sample:JSON.stringify({[input.event_id]:'preview-event',[input.correlation]:'preview-instance'})},links:[source.id,event.id]});
 return event;
}
function object(value:unknown):Record<string,unknown>{return value&&typeof value==='object'&&!Array.isArray(value)?value as Record<string,unknown>:{};}
export function inspectApiDocument(apiDocument:string):Candidate[] {
 const schema=readOpenApiDocument(apiDocument);
 if(!/^3\.(0|1)\.\d+$/.test(String(schema.openapi)))throw new DataError('validation','OpenAPI 文档：只支持 3.0.x / 3.1.x');
 const candidates:Candidate[]=[];
 const securitySchemes=object(object(schema.components).securitySchemes);
 function sampleFor(value:unknown):unknown {
  const field=object(value);if(Object.hasOwn(field,'example'))return field.example;
  if(Array.isArray(field.enum)&&field.enum.length)return field.enum[0];
  if(field.type==='object'||field.properties)return Object.fromEntries(Object.entries(object(field.properties)).map(([name,child])=>[name,sampleFor(child)]));
  return field.type==='number'||field.type==='integer'?0:field.type==='boolean'?false:field.type==='array'?[]:'preview';
 }
 function mediaExample(media:Record<string,unknown>,contract:Record<string,unknown>) {
  if(Object.hasOwn(media,'example'))return media.example;
  const examples=Object.values(object(media.examples));if(examples.length&&Object.hasOwn(object(examples[0]),'value'))return object(examples[0]).value;
  return sampleFor(contract);
 }
 function readOperations(paths:Record<string,unknown>,event=false) {
  for(const [path,methods]of Object.entries(paths))for(const [method,operation]of Object.entries(object(methods))){
   if(!['get','post','put','patch','delete','head','options'].includes(method))continue;
   if(candidates.length>=200)throw new DataError('validation','OpenAPI 文档：候选操作超过 200 项');
   const details=object(operation);
   if(Object.keys(object(details.callbacks)).length)throw new DataError('validation','OpenAPI 文档：当前子集不解析 callbacks，请转为独立 3.1 webhooks 定义');
   const responses=object(details.responses);const response=object(Object.entries(responses).find(([code])=>/^2\d\d$/.test(code))?.[1]);
   const outputMedia=object(object(response.content)['application/json']);const outputSchema=object(outputMedia.schema);
   const properties=object(outputSchema.properties);const required=Array.isArray(outputSchema.required)?outputSchema.required:[];
   const parameterMap=new Map<string,Record<string,unknown>>();
   for(const value of [...(Array.isArray(object(methods).parameters)?object(methods).parameters as unknown[]:[]),...(Array.isArray(details.parameters)?details.parameters:[])]){const parameter=object(value);if(!parameter.name)throw new DataError('validation','OpenAPI 文档：参数缺少名称');parameterMap.set(String(parameter.in)+':'+String(parameter.name),parameter);}
   const parameters=[...parameterMap.values()];
   const inputMedia=object(object(object(details.requestBody).content)['application/json']);const inputSchema=object(inputMedia.schema);
   const requestSample=Object.fromEntries(parameters.map(parameter=>[String(parameter.name),parameter.example??sampleFor(parameter.schema)]));
   if(Object.keys(inputSchema).length)requestSample.body=mediaExample(inputMedia,inputSchema);
   const authentication:string[]=[];const security=details.security??schema.security??[];
   if(!Array.isArray(security))throw new DataError('validation','OpenAPI 文档：security 声明必须为序列');
   for(const requirement of security)for(const name of Object.keys(object(requirement))){const declaration=object(securitySchemes[name]);if(!declaration.type)throw new DataError('validation','OpenAPI 文档：认证声明没有对应 securityScheme');authentication.push(name+' ('+String(declaration.type)+(declaration.scheme?'/'+String(declaration.scheme):'')+')');}
   const inputParts=parameters.map(parameter=>String(parameter.name)+': '+String(object(parameter.schema).type||'待确认'));
   if(Object.keys(inputSchema).length)inputParts.push('body: '+JSON.stringify(inputSchema));
   const name=String(details.summary||method.toUpperCase()+' '+path);
   if(candidates.some(candidate=>candidate.name===name))throw new DataError('validation','OpenAPI 文档：候选名称重复，请区分 summary：'+name);
   candidates.push({name,kind:event?'Event':['get','head','options'].includes(method)?'Query':'Action',endpoint:event?'Webhook '+path:method.toUpperCase()+' '+path,
    input:inputParts.join(', ')||'按请求 Schema 人工确认',output:Object.keys(properties).join(', ')||'按响应 Schema 人工确认',
    mapping:Object.keys(properties).map(name=>{const field=object(properties[name]);return {source:name,target:name,required:required.includes(name),transform:'保持原值',...(typeof field.type==='string'?{type:field.type}:{}),...(Array.isArray(field.enum)?{enum:field.enum as Scalar[]}:{} )};}),
    sample:object(mediaExample(outputMedia,outputSchema)),requestSample,requestSchema:inputSchema,responseSchema:outputSchema,authentication:[...new Set(authentication)],
   });
  }
 }
 readOperations(object(schema.paths));readOperations(object(schema.webhooks),true);
 if(!candidates.length)throw new DataError('validation','OpenAPI 文档没有支持的操作定义');
 return candidates;
}
export async function readApiDocumentFile(file:File):Promise<{text:string;candidates:Candidate[]}> {
 if(!/\.(json|ya?ml)$/i.test(file.name))throw new DataError('validation','请选择 OpenAPI JSON / YAML 文档');
 if(file.size>API_DOCUMENT_MAX_BYTES)throw new DataError('validation','OpenAPI 文档大小超过 1 MB');
 let text:string;try{text=new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer());}catch{throw new DataError('validation','OpenAPI 文档必须为有效 UTF-8');}
 return {text,candidates:inspectApiDocument(text)};
}
export async function registerDataSource(input:Record<string,string>,apiDocument:string,service:PlatformService=platform) {
 if(!input.name?.trim()||!input.endpoint?.trim()||!input.credential_ref?.startsWith('credential://'))throw new DataError('validation','请填写名称、连接地址与 credential:// 凭据引用');
 const candidates:Candidate[]=[];const tables:SchemaTable[]=[];
 if(input.type==='REST API'){
  candidates.push(...inspectApiDocument(apiDocument));
 }else {
  if(!input.database||!input.discovery_scope)throw new DataError('validation','请填写数据库名称和受控发现范围');
  const scopes=input.discovery_scope.split(',').map(value=>value.trim());
  if(scopes.some(value=>!/^\w+\.\w+$/.test(value)))throw new DataError('validation','发现范围须为明确的 schema.table，多个范围用逗号分隔');
  for(const scope of scopes){const name=scope.split('.')[1];tables.push({name,fields:previewDatabaseFields});candidates.push({name:'查询 '+name,kind:'Query',input:'id: string',output:previewDatabaseFields.map(field=>field.name+': '+field.type).join(', '),mapping:previewDatabaseFields.map(field=>({source:field.name,target:field.name,required:field.required,transform:'保持原值'})),sample:previewDatabaseSample});}
 }
 return service.create('data-sources',{name:input.name,description:'独立接入的测试连接，发现不等于授权或 Business Binding',status:'Draft',fields:{...input,health:'待验证',discovery_mode:'Simulation / Mock',schema:JSON.stringify(tables),discovery_candidates:JSON.stringify(candidates)}});
}
