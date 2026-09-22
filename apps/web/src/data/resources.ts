import { DataError, type RecordModel } from './contracts';
import { platform, type PlatformService } from './service';
export async function createKnowledgeSource(library:RecordModel,type:'web'|'faq',name:string,content:string,url:string,service:PlatformService=platform){
  if(library.status==='Published')throw new DataError('conflict','已发布知识版本不可修改');
  if(!name.trim()||!content.trim())throw new DataError('validation','请填写来源标题和预览内容');
  if(type==='web'){try{if(new URL(url).protocol!=='https:')throw new Error();}catch{throw new DataError('validation','网页来源必须使用有效 HTTPS URL');}}
  return service.create('documents',{name,description:type==='faq'?'FAQ 知识来源':'网页知识来源（仅预览，不抓取网络）',status:'待解析',fields:{knowledge:library.id,source_type:type,source_url:url,content,size:new Blob([content]).size,type:'text/plain'},links:[library.id]});
}
export interface RetrievalHit { id:string; title:string; excerpt:string; source:string; score:number; version:string; index:string; location:string }
export async function retrieve(query:string,library:string,service:PlatformService=platform):Promise<RetrievalHit[]> {
  if(!query.trim())throw new DataError('validation','请输入检索问题');
  const records=await service.list('knowledge');
  if(!records.some(row=>row.id===library))throw new DataError('not_found','知识库不存在');
  const terms=query.replace(/[？?，,。]/g,' ').split(/\s+/).filter(Boolean);
  const docs=(await service.list('documents')).filter(doc=>doc.fields.knowledge===library&&['待检索验证','已验证'].includes(doc.status));
  const version=records.find(row=>row.id===library)!;
  const candidates=docs.map(doc=>({id:doc.id,title:doc.name,excerpt:String(doc.fields.content??'').slice(0,500),source:library,score:1,version:String(version.fields.version),index:String(version.fields.index_id??''),location:doc.fields.page?'第 '+String(doc.fields.page)+' 页':String(doc.fields.source_type==='faq'?'FAQ 正文':'正文片段')}));
  const hits=structuredClone(candidates.filter(hit=>hit.source===library && terms.some(term=>hit.title.includes(term)||hit.excerpt.includes(term)||Array.from(term).some((_,i)=>term.length>1&&hit.excerpt.includes(term.slice(i,i+2))&&term.slice(i,i+2).length===2))));
  return hits;
}
export async function addDocument(library:RecordModel,file:File) {
  if(library.status==='Published')throw new DataError('conflict','已发布知识版本不可变，请先创建修订草稿再上传');
  if(file.size>5*1024*1024)throw new DataError('validation','预览附件限制为 5 MB');
  if(!/\.(txt|md|pdf)$/i.test(file.name))throw new DataError('validation','支持 TXT、Markdown、PDF');
  return platform.create('documents',{name:file.name,description:'知识材料上传记录',status:'待解析',fields:{knowledge:library.id,size:file.size,type:file.type,content:/\.(txt|md)$/i.test(file.name)?await file.text():'PDF 预览提取器仅模拟处理，不作为真实解析结果'},links:[library.id]});
}
export async function processDocument(document:RecordModel,fail=false,service:PlatformService=platform) {
  const library=await service.get('knowledge',String(document.fields.knowledge));
  if(library.status==='Published')throw new DataError('conflict','已发布知识版本不可修改');
  let active=await service.save({...document,status:'解析中',fields:{...document.fields,parser:'mock',index_state:'Pending',task_id:document.fields.task_id||crypto.randomUUID(),failure_reason:''}});
  try {
    await service.save({...library,fields:{...library.fields,verification_confirmed:false,verification_index:''}});
    await new Promise(resolve=>setTimeout(resolve,450));
    if(fail)return service.save({...active,status:'解析失败',fields:{...active.fields,index_state:'Error',failure_reason:'解析失败，请检查源文件后重试'}});
    active=await service.save({...active,status:'索引中',fields:{...active.fields,index_state:'Building'}});
    await new Promise(resolve=>setTimeout(resolve,450));
    const latest=await service.get('knowledge',library.id);const index='index_'+crypto.randomUUID();
    if(latest.status==='Published')throw new DataError('conflict','处理期间版本已发布，请重新建立草稿');
    await service.save({...latest,fields:{...latest.fields,index_id:index,verification_confirmed:false,verification_index:''}});
    return service.save({...active,status:'待检索验证',fields:{...active.fields,index_id:index,index_state:'Ready'}});
  }catch(reason){
    const current=await service.get('documents',document.id);
    if(current.revision===active.revision)await service.save({...current,status:'解析失败',fields:{...current.fields,index_state:'Error',failure_reason:reason instanceof Error?reason.message:'处理失败'}});
    throw reason;
  }
}
export async function reviseKnowledge(library:RecordModel){
  const draft=await platform.revise(library);
  const changed=await platform.save({...draft,fields:{...draft.fields,index_id:'index_'+crypto.randomUUID(),verification_confirmed:false,verification_index:'',previous_version:library.id}});
  for(const doc of (await platform.list('documents')).filter(item=>item.fields.knowledge===library.id))await platform.create('documents',{name:doc.name,description:doc.description,status:'待检索验证',fields:{...doc.fields,knowledge:draft.id},links:[draft.id]});
  return changed;
}
export async function validateResource(record:RecordModel){
  if(record.module==='capabilities'){
    if(!record.fields.input||!record.fields.output||!record.fields.provider)throw new DataError('validation','请填写输入、输出与 Provider Binding');
    const provider=await platform.get('data-sources',String(record.fields.provider));
    if(provider.status!=='enabled')throw new DataError('conflict','Provider 已停用');
  }
  if(record.module==='data-sources'&&!record.fields.endpoint)throw new DataError('validation','Endpoint 不能为空');
  return '预览结构校验通过；未发送外部 Provider 请求。';
}
export async function dependencies(id:string) {
  const modules=['businesses','agents','capabilities','knowledge','deployments','channels','assets'] as const;
  const all=(await Promise.all(modules.map(module=>platform.list(module)))).flat();
  return all.filter(row=>row.links.includes(id)||Object.values(row.fields).includes(id));
}

export interface KnowledgeConfirmation { coverage:boolean; validity:boolean; access:boolean }
function requireConfirmation(value:KnowledgeConfirmation) {
  if(!value.coverage||!value.validity||!value.access)throw new DataError('validation','请核实内容覆盖、有效期与访问权限');
}
async function current(record:RecordModel,service:PlatformService) {
  const latest=await service.get(record.module,record.id);
  if(latest.revision!==record.revision)throw new DataError('conflict','记录已被修改，请刷新后重新确认');
  return latest;
}
export async function confirmKnowledgeVerification(library:RecordModel,query:string,confirmation:KnowledgeConfirmation,service:PlatformService=platform) {
  requireConfirmation(confirmation);
  const latest=await current(library,service);
  if(latest.status==='Published')throw new DataError('conflict','已发布知识版本不可修改');
  const docs=(await service.list('documents')).filter(doc=>doc.fields.knowledge===library.id);
  if(!latest.fields.index_id||!docs.length||docs.some(doc=>!['待检索验证','已验证'].includes(doc.status)))throw new DataError('conflict','全部文档必须完成解析与索引');
  const hits=await retrieve(query,library.id,service);
  if(!hits.length)throw new DataError('validation','没有可用引用，不能确认检索验证');
  for(const doc of docs)if(doc.status!=='已验证')await service.save({...doc,status:'已验证',fields:{...doc.fields,verification_index:latest.fields.index_id}});
  return service.save({...latest,fields:{...latest.fields,verification_index:latest.fields.index_id,verification_confirmed:true,verification_query:query,verification_citations:JSON.stringify(hits.map(hit=>hit.id)),verified_at:new Date().toISOString()}});
}
export async function bindKnowledgeRequirement(requirement:RecordModel,library:RecordModel,confirmation:KnowledgeConfirmation,service:PlatformService=platform) {
  requireConfirmation(confirmation);
  const latest=await current(requirement,service);
  const version=await service.get('knowledge',library.id);
  if(version.status!=='Published')throw new DataError('validation','只能绑定已发布的知识版本');
  if(latest.module!=='requirements'||latest.fields.origin!=='business-analysis')throw new DataError('validation','只接受业务分析生成的知识需求');
  if(version.fields.expires_at&&Date.parse(String(version.fields.expires_at))<Date.now())throw new DataError('conflict','知识版本已过有效期');
  return service.save({...latest,status:'Confirmed',fields:{...latest.fields,knowledge:version.id,version:String(version.fields.version),coverage_confirmed:true,validity_confirmed:true,access_confirmed:true,bound_at:new Date().toISOString()},links:[...new Set([...latest.links.filter(id=>id!==latest.fields.knowledge),version.id,String(latest.fields.business)])]});
}
export async function createKnowledgeLibrary(input:{name:string;description:string;model:string;reranker:string;access:string;sourceType:string},service:PlatformService=platform) {
  const model=await service.get('models',input.model);
  if(model.status!=='enabled'||model.fields.type!=='Embedding')throw new DataError('validation','请选择已启用的向量模型');
  if(input.reranker){const reranker=await service.get('models',input.reranker);if(reranker.status!=='enabled'||reranker.fields.type!=='Reranker')throw new DataError('validation','请选择已启用的重排模型');}
  if(!input.access.trim())throw new DataError('validation','请选择访问范围');
  return service.create('knowledge',{name:input.name,description:input.description,status:'Draft',fields:{version:'0.1.0-draft',model:input.model,reranker:input.reranker,access:input.access,source_type:input.sourceType,index_id:'',verification_confirmed:false}});
}
export async function saveKnowledgeSettings(library:RecordModel,fields:Record<string,string>,service:PlatformService=platform) {
  const latest=await current(library,service);
  if(latest.status==='Published')throw new DataError('conflict','请在知识草稿中修改设置');
  if(!fields.manager_role||!fields.retrieval_role)throw new DataError('validation','请选择管理角色与检索角色');
  const manager=await service.get('platform-roles',fields.manager_role);const reader=await service.get('business-roles',fields.retrieval_role);
  if(manager.status!=='enabled'||reader.status!=='enabled')throw new DataError('validation','请选择启用的管理与检索角色');
  return service.save({...latest,name:fields.name||latest.name,fields:{...latest.fields,...fields,access:reader.name,verification_confirmed:false,verification_index:''}});
}
export async function rebuildKnowledgeIndex(library:RecordModel,modelId:string,service:PlatformService=platform) {
  const latest=await current(library,service);
  const model=await service.get('models',modelId);
  if(latest.status==='Published')throw new DataError('conflict','请先建立知识草稿，旧索引继续服务');
  if(model.status!=='enabled'||model.fields.type!=='Embedding')throw new DataError('validation','请选择已启用的向量模型');
  const docs=(await service.list('documents')).filter(doc=>doc.fields.knowledge===latest.id);
  for(const doc of docs)if(['待检索验证','已验证'].includes(doc.status))await service.save({...doc,status:'待检索验证'});
  return service.save({...latest,fields:{...latest.fields,model:modelId,index_id:'index_'+crypto.randomUUID(),verification_confirmed:false,verification_index:''}});
}
