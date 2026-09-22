import type { RecordModel } from '../data/contracts';
import { businessWorkspace } from '../data/business-workspace';
import { Alert, Table } from '../ui/components';

export function BusinessVersionComparison({record,source}:{record:RecordModel;source?:RecordModel}) {
  const current=businessWorkspace.blueprint(record),before=source?businessWorkspace.blueprint(source):undefined;
  const rows=[
    {section:'Workflow',before:before?.nodes.map(node=>node.name).join(' → ')??'无基础流程',after:current.nodes.map(node=>node.name).join(' → ')},
    {section:'Business Rule',before:before?.rules??'未定义',after:current.rules||'待确认'},
    {section:'Data / UI Schema',before:before?.fields.map(field=>field.code+' / '+field.type+(field.sensitive?' / 敏感':'')).join('；')??'无字段',after:current.fields.map(field=>field.code+' / '+field.type+(field.sensitive?' / 敏感':'')).join('；')||'无字段'},
    {section:'Business Permission',before:before?.permission??'未定义',after:current.permission||'待确认'},
    {section:'Role / Enterprise Binding',before:before?.nodes.map(node=>node.id+': '+node.roleRef+' / '+node.capabilityRef).join('；')??'无引用',after:current.nodes.map(node=>node.id+': '+node.roleRef+' / '+node.capabilityRef).join('；')},
    {section:'Dependency Snapshot',before:[...(before?.requiredKnowledge??[]),...(before?.extraDependencies??[])].join('；')||'无',after:[...current.requiredKnowledge,...current.extraDependencies].join('；')||'无'},
    {section:'SLA',before:before?.sla??'未定义',after:current.sla||'待确认'},
  ];
  return <><p className="muted">{source?source.name+' / '+String(source.fields.version)+' / Revision '+source.revision:'初始草稿，无已关联基础版本'} → {String(record.fields.version)} / Revision {record.revision}</p><Table rows={rows} rowKey={row=>row.section} columns={[{key:'section',title:'比较范围',render:row=>row.section},{key:'before',title:'基础快照',render:row=><span className="formal-code">{row.before}</span>},{key:'after',title:'当前草稿',render:row=><span className="formal-code">{row.after}</span>},{key:'change',title:'变化',render:row=>row.before===row.after?'未变化':'已变化'}]}/><Alert title="既有实例保留创建时版本">回滚定义不会撤销历史外部动作；安全权限撤销仍实时生效。发布当前草稿不自动迁移 Agent 引用。</Alert></>;
}
