import {platformId} from './access';
import {DataError} from './contracts';

export type ModelDefaultPurpose='business_analysis'|'agent_default'|'knowledge_embedding'|'knowledge_rerank';
export type ModelDefaultType='Chat'|'Embedding'|'Reranker';
export type ModelDefaultStatus='set'|'unset'|'unavailable';
export interface ModelDefaultItem {
  purpose:ModelDefaultPurpose;registry_id:string|null;model_name:string|null;
  type_required:ModelDefaultType;status:ModelDefaultStatus;revision:number;
}
export interface ModelDefaults {items:ModelDefaultItem[]}
export const modelDefaultPurposes:ModelDefaultPurpose[]=['business_analysis','agent_default','knowledge_embedding','knowledge_rerank'];
export const modelDefaultPurposeLabels:Record<ModelDefaultPurpose,string>={
  business_analysis:'业务分析',agent_default:'智能体默认模型（新建智能体默认使用）',
  knowledge_embedding:'知识库向量',knowledge_rerank:'知识库重排'};
export const modelDefaultTypeLabels:Record<ModelDefaultType,string>={Chat:'对话',Embedding:'向量',Reranker:'重排'};

interface Transport {request(path:string,method?:string,body?:unknown):Promise<unknown>}
const invalid=()=>new DataError('validation','默认模型响应无效；未采用返回数据');
const object=(v:unknown):Record<string,unknown>=>{if(!v||typeof v!=='object'||Array.isArray(v))throw invalid();return v as Record<string,unknown>;};
const purposes=new Set<string>(modelDefaultPurposes);
const types=new Set<string>(['Chat','Embedding','Reranker']);
const statuses=new Set<string>(['set','unset','unavailable']);

export function readModelDefaultItem(value:unknown):ModelDefaultItem{
  const row=object(value);
  if(Object.keys(row).sort().join()!==['model_name','purpose','registry_id','revision','status','type_required'].sort().join())throw invalid();
  if(typeof row.purpose!=='string'||!purposes.has(row.purpose))throw invalid();
  if(typeof row.type_required!=='string'||!types.has(row.type_required))throw invalid();
  if(typeof row.status!=='string'||!statuses.has(row.status))throw invalid();
  if(!Number.isSafeInteger(row.revision)||Number(row.revision)<0)throw invalid();
  const registryId=row.registry_id===null?null:platformId(row.registry_id);
  const modelName=row.model_name===null?null:row.model_name;
  if(modelName!==null&&typeof modelName!=='string')throw invalid();
  if((registryId===null)!==(modelName===null))throw invalid();
  if(row.status==='unset'&&registryId!==null)throw invalid();
  if(row.status==='set'&&registryId===null)throw invalid();
  return {purpose:row.purpose as ModelDefaultPurpose,registry_id:registryId,model_name:modelName,
    type_required:row.type_required as ModelDefaultType,status:row.status as ModelDefaultStatus,
    revision:Number(row.revision)};
}

export function readModelDefaults(value:unknown):ModelDefaults{
  const row=object(value);
  if(Object.keys(row).join()!=='items'||!Array.isArray(row.items)||row.items.length!==modelDefaultPurposes.length)throw invalid();
  const items=row.items.map(readModelDefaultItem);
  if(new Set(items.map(i=>i.purpose)).size!==modelDefaultPurposes.length)throw invalid();
  return {items};
}

/** Prefill candidate: only a usable default whose registry is still selectable. */
export function preferredModelDefault(defaults:ModelDefaults|undefined,purpose:ModelDefaultPurpose,eligible:(registryId:string)=>boolean):string{
  if(!defaults)return '';
  const target=defaults.items.find(item=>item.purpose===purpose&&item.status==='set')?.registry_id;
  return target&&eligible(target)?target:'';
}

export class ModelDefaultsClient {
  constructor(private transport:Transport){}
  async defaults():Promise<ModelDefaults>{
    return readModelDefaults(await this.transport.request('/model-defaults'));
  }
  async save(purpose:ModelDefaultPurpose,registryId:string|null,expectedRevision:number):Promise<ModelDefaultItem>{
    return readModelDefaultItem(await this.transport.request('/model-defaults/'+purpose,'PUT',
      {registry_id:registryId,expected_revision:expectedRevision}));
  }
}
