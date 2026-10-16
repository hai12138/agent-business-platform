import type {Dependency} from '../data/business-modeling-contract';
import {realBlueprint} from '../data/business-api';
import {configurationDiff} from '../data/business-configuration-view';
import type { RecordModel } from '../data/contracts';
import { businessWorkspace } from '../data/business-workspace';
import { Alert, Table } from '../ui/components';
import {displayBusinessVersion,displayBusinessFieldType,displayBusinessResourceKind,displayBusinessSection} from './business-display';

export function BusinessVersionComparison({record,source,dependencies,sourceDependencies}:{record:RecordModel;source?:RecordModel;dependencies?:Dependency[];sourceDependencies?:Dependency[]}) {
  const current=businessWorkspace.blueprint(record),before=source?businessWorkspace.blueprint(source):undefined;
  const rows=[
    {section:'Workflow',before:before?.nodes.map(node=>node.name).join(' → ')??'无基础流程',after:current.nodes.map(node=>node.name).join(' → ')},
    {section:'Business Rule',before:before?.rules||'待确认',after:current.rules||'待确认'},
    {section:'Data / UI Schema',before:before?.fields.map(field=>field.code+' / '+field.type+(field.sensitive?' / 敏感':'')).join('；')||'无字段',after:current.fields.map(field=>field.code+' / '+field.type+(field.sensitive?' / 敏感':'')).join('；')||'无字段'},
    {section:'Business Permission',before:before?.permission||'待确认',after:current.permission||'待确认'},
    {section:'Role / Enterprise Binding',before:before?.nodes.map(node=>node.id+': '+node.roleRef+' / '+node.capabilityRef).join('；')??'无引用',after:current.nodes.map(node=>node.id+': '+node.roleRef+' / '+node.capabilityRef).join('；')},
    {section:'Dependency Snapshot',before:[...(before?.requiredKnowledge??[]),...(before?.extraDependencies??[])].join('；')||'无',after:[...current.requiredKnowledge,...current.extraDependencies].join('；')||'无'},
    {section:'SLA',before:before?.sla??'未定义',after:current.sla||'待确认'},
  ];
  const configuration=record.source==='api'?configurationDiff(source?.source==='api'?realBlueprint(source).configuration:undefined,realBlueprint(record).configuration):[];
  const exact=(items:Dependency[])=>items.map(item=>`${item.kind} ${item.resource_id} @ ${item.version} [${item.path}]`).join('\n')||'无精确依赖';
  const ready=dependencies!==undefined&&(!source||sourceDependencies!==undefined);
  const dependency=record.source==='api'?{section:'Dependency Snapshot',before:source?(sourceDependencies?exact(sourceDependencies):'精确依赖待核实'):'无基础快照',after:dependencies?exact(dependencies):'精确依赖待核实',changed:ready?(!source||exact(sourceDependencies!)!==exact(dependencies)):null}:undefined;
  const comparison=[...rows.filter(row=>!dependency||row.section!=='Dependency Snapshot').filter(row=>!configuration.length||row.section!=='SLA').map(row=>({...row,changed:row.before!==row.after})),...configuration,...(dependency?[dependency]:[])];
  const displayValue=(row:typeof comparison[number],side:'before'|'after')=>{
    if(row.section==='Data / UI Schema')return (side==='before'?before:current)?.fields.map(field=>field.code+' / '+displayBusinessFieldType(field.type)+(field.sensitive?' / 敏感':'')).join('；')||'无字段';
    if(dependency&&row.section==='Dependency Snapshot'){
      const items=side==='before'?sourceDependencies:dependencies;
      if(items&&(side==='after'||source))return items.map(item=>`${displayBusinessResourceKind(item.kind)} ${item.resource_id} @ ${item.version} [${item.path}]`).join('\n')||'无精确依赖';
    }
    return row[side];
  };
  return <><p className="muted">{source?source.name+' / '+displayBusinessVersion(source)+' / 修订 '+source.revision:'初始草稿，无已关联基础版本'} → {displayBusinessVersion(record)} / 修订 {record.revision}</p><Table rows={comparison} rowKey={row=>row.section} columns={[{key:'section',title:'比较范围',render:row=>displayBusinessSection(row.section)},{key:'before',title:'基础快照',render:row=><span className="formal-code">{displayValue(row,'before')}</span>},{key:'after',title:'当前草稿',render:row=><span className="formal-code">{displayValue(row,'after')}</span>},{key:'change',title:'变化',render:row=>row.changed===null?'待核实':row.changed?'已变化':'未变化'}]}/><Alert title="既有实例保留创建时版本">回滚定义不会撤销历史外部动作；安全权限撤销仍实时生效。发布当前草稿不自动迁移智能体引用。</Alert></>;
}
