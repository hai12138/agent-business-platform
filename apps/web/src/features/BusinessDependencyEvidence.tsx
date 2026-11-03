import {displayBusinessResourceKind} from './business-display';
import type { Dependency } from '../data/business-modeling-contract';
import { Table } from '../ui/components';

export function BusinessDependencyEvidence({rows,captured=false}:{rows:Dependency[];captured?:boolean}){
 return <div className="spaced"><h3>{captured?'固定快照精确依赖':'当前草稿精确依赖'}</h3>
  {rows.length?<Table rows={rows.map((row,index)=>({...row,index}))} rowKey={row=>String(row.index)} columns={[
   {key:'kind',title:'类型',render:row=>displayBusinessResourceKind(row.kind)},
   {key:'identity',title:'资源 ID',render:row=><span className="formal-code">{row.resource_id}</span>},
   {key:'version',title:'精确版本',render:row=>row.version},
   {key:'path',title:'引用位置',render:row=><span className="formal-code">{row.path}</span>},
  ]}/>:<p>没有精确依赖引用。</p>}
 </div>;
}
