import {displayBusinessEvidence} from './business-display';
import {BusinessDependencyEvidence} from './BusinessDependencyEvidence';
import {TestWorkflowDeploy} from './TestWorkflowDeploy';
import type { RecordModel } from '../data/contracts';
import type { BusinessBlueprint,BusinessVersion } from '../data/business-modeling-contract';
import { describeDefinition,definitionLabels,reviewDefinitionDiff,reviewProposalDefinition,type DefinitionReview } from '../data/business-modeling-view';
import type { ReactNode } from 'react';
import { Alert,Button,Modal,Table } from '../ui/components';

export function StructuredProposalDiff({record,proposal,review}:{record:RecordModel;proposal:RecordModel;review?:DefinitionReview}){
 return <StructuredReviewDiff review={review??reviewProposalDefinition(record,proposal)} statement={proposal.description}/>;
}
export function StructuredDefinitionDiff({before,after,sections,statement}:{before:BusinessBlueprint;after:BusinessBlueprint;sections:string[];statement:string}){
 return <StructuredReviewDiff review={reviewDefinitionDiff(before,after,sections)} statement={statement}/>;
}
export function StructuredReviewDiff({review,statement,customer=false}:{review:DefinitionReview;statement:string;customer?:boolean}){
 const {previous,next,sections}=review;
 if(!review.reviewable)return <Alert tone="red" title="差异待核实">{review.error}</Alert>;
 return <><Alert title={statement}>结构化建议尚未写入正式草稿。接受后通过服务验证并生成新修订；不会创建企业全局资源或授予角色。</Alert><div className="formal-diff spaced"><div><h3>当前定义</h3>{sections.map(section=><p className="spaced formal-code" key={section}><strong>{definitionLabels[section]}</strong><br/>{customer?customerDetail(previous[section]):previous[section]}</p>)}</div><div><h3>变更后</h3>{sections.map(section=><p className="spaced formal-code" key={section}><strong>{definitionLabels[section]}</strong><br/>{customer?customerDetail(next[section]):next[section]}</p>)}</div></div><Alert title="影响范围">仅更新当前草稿。未验证的必需依赖仍阻止冻结；已有版本保持不变。</Alert></>;
}
function customerDetail(value:string){return value.replace(/\b[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\b/gi,'资源引用');}
export function ProposalAcceptButton({reviewable,disabled=false,busy=false,onAccept,children}:{reviewable:boolean;disabled?:boolean;busy?:boolean;onAccept:()=>void;children:ReactNode}){
 const blocked=!reviewable||disabled||busy;
 return <Button disabled={blocked} busy={busy} onClick={()=>{if(!blocked)onAccept();}}>{children}</Button>;
}
export function FrozenResult({version,onClose}:{version:BusinessVersion|undefined;onClose:()=>void}){
 return <Modal open={!!version} title="已冻结用于测试" onClose={onClose} footer={<Button variant="secondary" onClick={onClose}>关闭</Button>}>{version&&<><Alert tone="green" title={'已冻结 · 修订 '+version.revision}>不可变测试候选已保存；不是发布，不代表生产就绪，也不会生成已发布业务能力。</Alert><p className="spaced formal-code">版本 ID：{version.id}<br/>完整性摘要：{version.integrity_hash}</p><p className="spaced">依赖引用：{version.dependencies.length} · 证据：{displayBusinessEvidence(version.readiness.evidence_origin)}</p><TestWorkflowDeploy businessId={version.business_id} versionId={version.id} revision={version.revision} integrityHash={version.integrity_hash}/><BusinessDependencyEvidence rows={version.dependencies} captured/><Table rows={Object.entries(describeDefinition(version.blueprint)).map(([section,value])=>({section,value}))} rowKey={r=>r.section} columns={[{key:'section',title:'快照范围',render:r=>definitionLabels[r.section]??r.section},{key:'value',title:'固定定义',render:r=><span className="formal-code">{r.value}</span>}]}/></>}</Modal>;
}
