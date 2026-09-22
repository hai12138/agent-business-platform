import type { Module,RecordModel } from './contracts';
export interface RecordQuery {keyword?:string;status?:string;owner?:string;page?:number;pageSize?:number;sort?:'updated-desc'|'updated-asc'|'name'}
export function queryRecords(records:readonly RecordModel[],query:RecordQuery){
 const keyword=(query.keyword??'').trim().toLocaleLowerCase();
 const rows=records.filter(row=>(!query.status||row.status===query.status)&&(!query.owner||row.fields.owner_id===query.owner||row.fields.owner===query.owner)&&(!keyword||(row.id+' '+row.name+' '+row.description+' '+Object.values(row.fields).join(' ')).toLocaleLowerCase().includes(keyword)));
 rows.sort((a,b)=>{const primary=query.sort==='name'?a.name.localeCompare(b.name,'zh-CN'):query.sort==='updated-asc'?a.updatedAt.localeCompare(b.updatedAt):b.updatedAt.localeCompare(a.updatedAt);return primary||a.id.localeCompare(b.id);});
 const pageSize=Number.isInteger(query.pageSize)&&query.pageSize!>0?Math.min(query.pageSize!,100):8;
 const total=rows.length,pages=Math.max(1,Math.ceil(total/pageSize));const page=Math.min(pages,Math.max(1,Number.isInteger(query.page)?query.page!:1));
 return {rows:rows.slice((page-1)*pageSize,page*pageSize),total,page,pageSize};
}
interface ListState {rows:RecordModel[];error:string;loading:boolean}
/** Public read-model boundary: logical cancellation discards old responses, never converts a failed read to zero rows. */
export class RecordListQuery {
 private version=0;private state:ListState={rows:[],error:'',loading:true};private listeners=new Set<()=>void>();
 constructor(private source:{list(module:Module):Promise<RecordModel[]>},private module:Module){}
 snapshot=()=>this.state;
 subscribe=(listener:()=>void)=>{this.listeners.add(listener);return()=>{this.listeners.delete(listener);};};
 private update(state:ListState){this.state=state;this.listeners.forEach(listener=>listener());}
 cancel=()=>{this.version++;};
 refresh=async()=>{
  const version=++this.version;this.update({...this.state,loading:true,error:''});
  try{const rows=await this.source.list(this.module);if(version===this.version)this.update({rows,error:'',loading:false});}
  catch(reason){if(version===this.version)this.update({...this.state,error:reason instanceof Error?reason.message:'加载失败',loading:false});}
 };
}
