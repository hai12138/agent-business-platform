import { DataError, type RecordModel } from './contracts';
import { platform, type PlatformService } from './service';
export async function createKnowledgeSource(library:RecordModel,type:'web'|'faq',name:string,content:string,url:string,service:PlatformService=platform){
  if(library.status==='Published')throw new DataError('conflict','已发布知识版本不可修改');
  if(!name.trim()||!content.trim())throw new DataError('validation','请填写来源标题和预览内容');
  if(type==='web'){try{if(new URL(url).protocol!=='https:')throw new Error();}catch{throw new DataError('validation','网页来源必须使用有效 HTTPS URL');}}
  return service.create('documents',{name,description:type==='faq'?'FAQ 知识来源':'网页知识来源（仅预览，不抓取网络）',status:'待解析',fields:{knowledge:library.id,source_type:type,source_url:url,content,size:new Blob([content]).size,type:'text/plain'},links:[library.id]});
}
export interface RetrievalHit { id:string; title:string; excerpt:string; source:string; score:number }
const corpus:RetrievalHit[]=[
  {id:'passage1',title:'供应商准入管理办法 · 第2章',excerpt:'供应商准入材料包含营业资质、联系人信息与相关资格证明。提交前需确认材料有效期。',source:'knowledge1',score:.93},
  {id:'passage2',title:'采购流程说明 · 第3页',excerpt:'采购申请需填写业务目的、申请金额与附件，由业务定义决定后续审批节点。',source:'knowledge1',score:.88},
  {id:'passage3',title:'设备检修操作规范',excerpt:'检修任务先核对设备编号与故障描述，确认隔离措施后开展维修。',source:'knowledge2',score:.85},
];
export async function retrieve(query:string,library:string):Promise<RetrievalHit[]> {
  if(!query.trim())throw new DataError('validation','请输入检索问题');
  const records=await platform.list('knowledge');
  if(!records.some(row=>row.id===library))throw new DataError('not_found','知识库不存在');
  const terms=query.replace(/[？?，,。]/g,' ').split(/\s+/).filter(Boolean);
  const docs=(await platform.list('documents')).filter(doc=>doc.fields.knowledge===library&&['待检索验证','已验证'].includes(doc.status));
  const candidates=[...corpus,...docs.map(doc=>({id:doc.id,title:doc.name,excerpt:String(doc.fields.content).slice(0,500),source:library,score:1}))];
  const hits=structuredClone(candidates.filter(hit=>hit.source===library && terms.some(term=>hit.title.includes(term)||hit.excerpt.includes(term)||Array.from(term).some((_,i)=>term.length>1&&hit.excerpt.includes(term.slice(i,i+2))&&term.slice(i,i+2).length===2))));
  if(records.find(row=>row.id===library)?.status!=='Published')for(const doc of docs.filter(doc=>doc.status!=='已验证'&&hits.some(hit=>hit.id===doc.id)))await platform.save({...doc,status:'已验证'});
  return hits;
}
export async function addDocument(library:RecordModel,file:File) {
  if(library.status==='Published')throw new DataError('conflict','已发布知识版本不可变，请先创建修订草稿再上传');
  if(file.size>5*1024*1024)throw new DataError('validation','预览附件限制为 5 MB');
  if(!/\.(txt|md|pdf)$/i.test(file.name))throw new DataError('validation','支持 TXT、Markdown、PDF');
  return platform.create('documents',{name:file.name,description:'知识材料上传记录',status:'待解析',fields:{knowledge:library.id,size:file.size,type:file.type,content:/\.(txt|md)$/i.test(file.name)?await file.text():'PDF 预览提取器仅模拟处理，不作为真实解析结果'},links:[library.id]});
}
export async function processDocument(document:RecordModel,fail=false) {
  const library=await platform.get('knowledge',String(document.fields.knowledge));
  if(library.status==='Published')throw new DataError('conflict','已发布知识版本不可修改');
  return platform.save({...document,status:fail?'解析失败':'待检索验证',fields:{...document.fields,parser:'mock',index_state:fail?'Error':'Ready'}});
}
export async function reviseKnowledge(library:RecordModel){
  const draft=await platform.revise(library);
  for(const doc of (await platform.list('documents')).filter(item=>item.fields.knowledge===library.id))await platform.create('documents',{name:doc.name,description:doc.description,status:'待检索验证',fields:{...doc.fields,knowledge:draft.id},links:[draft.id]});
  return draft;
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
