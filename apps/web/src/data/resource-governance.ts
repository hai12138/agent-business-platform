import {platformId} from './access';
import {DataError} from './contracts';
import {HttpRepository} from './http';

export const resourceKinds={business:'业务',agent:'智能体',capability:'企业能力',data_source:'数据源',knowledge:'知识',file:'文件',model:'模型',model_policy:'模型策略',business_policy:'业务权限策略',egress_policy:'出网策略',business_role:'业务角色',platform_role:'平台角色',plugin:'插件',channel:'通知渠道',service:'服务身份',release:'发布部署',channel_binding:'渠道入口',workflow_deployment:'流程部署'} as const;
export type ResourceKind=keyof typeof resourceKinds;
export interface Asset {key:string;kind:ResourceKind;id:string;version:string;name:string;state:string;current:boolean;owner_id:string|null;href:string}
export interface AssetPage {items:Asset[];total:number;next_offset:number|null;observed_at:string;scope:'authorized_resources'}
export interface AssetGraph {asset:Asset;versions:Asset[];dependencies:Asset[];dependents:Asset[];impacted:Asset[];edges:{source:string;target:string;relation:string;path:string}[];observed_at:string;scope:'authorized_resources';mutation_authorized:false}
export interface AssetQuery {query?:string;kind?:ResourceKind;state?:string;owner_id?:string;history?:boolean;policies?:boolean;offset?:number;limit?:number}
const invalid=()=>new DataError('validation','资源查询回执格式无效');
function obj(value:unknown):Record<string,unknown>{if(!value||typeof value!=='object'||Array.isArray(value))throw invalid();return value as Record<string,unknown>;}
function text(value:unknown):string{if(typeof value!=='string')throw invalid();return value;}
function count(value:unknown):number{if(typeof value!=='number'||!Number.isSafeInteger(value)||value<0)throw invalid();return value;}
function stamp(value:unknown):string{const s=text(value);if(!Number.isFinite(Date.parse(s)))throw invalid();return s;}
function scope(value:unknown):'authorized_resources'{if(value!=='authorized_resources')throw invalid();return value;}
export function parseAsset(value:unknown):Asset{
 const a=obj(value),kind=text(a.kind);if(!Object.hasOwn(resourceKinds,kind)||typeof a.current!=='boolean')throw invalid();
 const id=platformId(text(a.id)),version=text(a.version),key=text(a.key),href=text(a.href);
 if(!version||key!==`${kind}/${id}/${version}`||!/^\/(businesses|agents|resources|settings|security|releases|testing)([/?]|$)/.test(href)||href.includes('\\'))throw invalid();
 return {key,kind:kind as ResourceKind,id,version,name:text(a.name),state:text(a.state),current:a.current,owner_id:a.owner_id===null?null:platformId(text(a.owner_id)),href};
}
function list(value:unknown):Asset[]{if(!Array.isArray(value))throw invalid();const rows=value.map(parseAsset);if(new Set(rows.map(r=>r.key)).size!==rows.length)throw invalid();return rows;}
export function parseAssetPage(value:unknown):AssetPage{const p=obj(value);return {items:list(p.items),total:count(p.total),next_offset:p.next_offset===null?null:count(p.next_offset),observed_at:stamp(p.observed_at),scope:scope(p.scope)};}
export function parseAssetGraph(value:unknown):AssetGraph{
 const p=obj(value);if(p.mutation_authorized!==false||!Array.isArray(p.edges))throw invalid();
 const result:AssetGraph={asset:parseAsset(p.asset),versions:list(p.versions),dependencies:list(p.dependencies),dependents:list(p.dependents),impacted:list(p.impacted),edges:p.edges.map(value=>{const e=obj(value);return {source:text(e.source),target:text(e.target),relation:text(e.relation),path:text(e.path)};}),observed_at:stamp(p.observed_at),scope:scope(p.scope),mutation_authorized:false};
 const keys=new Set([result.asset,...result.dependencies,...result.impacted].map(a=>a.key));if(result.edges.some(e=>!keys.has(e.source)||!keys.has(e.target)))throw invalid();return result;
}
export const assetLocation=(asset:Pick<Asset,'id'|'kind'|'version'>)=>'/resources/assets/'+asset.id+'?'+new URLSearchParams({kind:asset.kind,version:asset.version});
export class ResourceGovernanceClient {
 constructor(private readonly http:Pick<HttpRepository,'request'>=new HttpRepository(import.meta.env.VITE_API_BASE_URL??'/api')){}
 async list(query:AssetQuery,signal?:AbortSignal):Promise<AssetPage>{const p=new URLSearchParams();Object.entries(query).forEach(([key,value])=>{if(value!==undefined&&value!=='')p.set(key,String(value));});return parseAssetPage(await this.http.request('/resources/catalog?'+p,'GET',undefined,'json',signal));}
 async graph(kind:ResourceKind,id:string,version?:string,signal?:AbortSignal):Promise<AssetGraph>{platformId(id);return parseAssetGraph(await this.http.request('/resources/graph/'+kind+'/'+id+(version?'?'+new URLSearchParams({version}):''),'GET',undefined,'json',signal));}
}
export const resourceGovernance=new ResourceGovernanceClient();
