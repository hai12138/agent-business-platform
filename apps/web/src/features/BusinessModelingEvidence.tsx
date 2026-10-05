import {BusinessDependencyEvidence} from './BusinessDependencyEvidence';
import type { RecordModel } from '../data/contracts';
import type { BusinessBlueprint,BusinessVersion } from '../data/business-modeling-contract';
import { realBlueprint,proposalDefinition } from '../data/business-api';
import { describeDefinition,definitionLabels } from '../data/business-modeling-view';
import { Alert,Button,Modal,Table } from '../ui/components';

export function StructuredProposalDiff({record,proposal}:{record:RecordModel;proposal:RecordModel}){
 const definition=proposalDefinition(proposal);
 return <StructuredDefinitionDiff before={realBlueprint(record)} after={definition.proposed} sections={definition.diff.map(item=>item.section)} statement={proposal.description}/>;
}
export function StructuredDefinitionDiff({before,after,sections,statement}:{before:BusinessBlueprint;after:BusinessBlueprint;sections:string[];statement:string}){
 const previous=describeDefinition(before),next=describeDefinition(after);
 return <><Alert title={statement}>结构化建议尚未写入正式草稿。接受后通过服务验证并生成新 Revision；不会创建企业全局资源或授予角色。</Alert><div className="formal-diff spaced"><div><h3>当前定义</h3>{sections.map(section=><p className="spaced formal-code" key={section}><strong>{definitionLabels[section]??section}</strong><br/>{previous[section]??'请核实结构化定义'}</p>)}</div><div><h3>变更后</h3>{sections.map(section=><p className="spaced formal-code" key={section}><strong>{definitionLabels[section]??section}</strong><br/>{next[section]??'请核实结构化定义'}</p>)}</div></div><Alert title="影响范围">仅更新当前 Active Draft。未验证的必需依赖仍阻止冻结；已有版本保持不变。</Alert></>;
}
export function FrozenResult({version,onClose}:{version:BusinessVersion|undefined;onClose:()=>void}){
 return <Modal open={!!version} title="已冻结用于测试" onClose={onClose} footer={<Button variant="secondary" onClick={onClose}>关闭</Button>}>{version&&<><Alert tone="green" title={'Frozen · Revision '+version.revision}>不可变测试候选已保存；不是发布，不代表 Production Ready，也不会生成 Published Business Capability。</Alert><p className="spaced formal-code">Version ID：{version.id}<br/>SHA-256：{version.integrity_hash}</p><p className="spaced">依赖引用：{version.dependencies.length} · 证据：{version.readiness.evidence_origin}</p><BusinessDependencyEvidence rows={version.dependencies} captured/><Table rows={Object.entries(describeDefinition(version.blueprint)).map(([section,value])=>({section,value}))} rowKey={r=>r.section} columns={[{key:'section',title:'快照范围',render:r=>definitionLabels[r.section]??r.section},{key:'value',title:'固定定义',render:r=><span className="formal-code">{r.value}</span>}]}/></>}</Modal>;
}
