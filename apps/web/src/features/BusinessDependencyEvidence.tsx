import {displayBusinessResourceKind} from './business-display';
import type { Dependency } from '../data/business-modeling-contract';
import { Table } from '../ui/components';

export function BusinessDependencyEvidence({rows,captured=false}:{rows:Dependency[];captured?:boolean}){
 return <div className="spaced"><h3>{captured?'固定快照精确依赖':'当前草稿精确依赖'}</h3>
  <p className="muted">引用定义不代表资源可执行。{captured?'以下为冻结时保留的引用；当前权限仍单独检查。':'检查事实由服务返回；同一引用位置可能包含多个资源，不推断逐项就绪状态。'}</p>
  {rows.length?<Table rows={rows.map((row,index)=>({...row,index}))} rowKey={row=>String(row.index)} columns={[
   {key:'kind',title:'类型',render:row=>displayBusinessResourceKind(row.kind)},
   {key:'identity',title:'资源 ID',render:row=><span className="formal-code">{row.resource_id}</span>},
   {key:'version',title:'精确版本',render:row=>row.version},
   {key:'path',title:'引用位置',render:row=><span className="formal-code">{row.path}</span>},
  ]}/>:<p>没有精确依赖引用。</p>}
 </div>;
}
