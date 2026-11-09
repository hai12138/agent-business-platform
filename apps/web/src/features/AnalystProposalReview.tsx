import type { AnalystProposal } from '../data/analyst-contract';
import { analystDraftDefinition } from '../data/analyst-workspace';
import type { RecordModel } from '../data/contracts';
import { Alert, Button, Modal } from '../ui/components';
import { ProposalAcceptButton,StructuredReviewDiff } from './BusinessModelingEvidence';
import { reviewDefinitionDiff,unavailableDefinitionReview } from '../data/business-modeling-view';
import { AnalystProposalRevision } from './AnalystProposalRevision';
import { useRef,useState } from 'react';

interface ReviewProps {
  draft: RecordModel; proposal: AnalystProposal; open: boolean; busy: boolean; error: string;
  onClose: () => void; onDecide: (accept: boolean) => Promise<boolean>;
  onRevise?: (request:string)=>Promise<boolean>;
  readRequired?: boolean; onRead?: () => Promise<void>; readOnly?: boolean;
}

/** B05 keeps Human review separate from the retained model proposal and its generation. */
export function AnalystProposalReview(props:ReviewProps) {
  const {draft,proposal,onRevise}=props;
  const pending = proposal.status === 'pending';
  let review=unavailableDefinitionReview();
  if(pending){try{review=reviewDefinitionDiff(analystDraftDefinition(draft),proposal.proposed,proposal.diff.map(item=>item.section));}catch{/* A missing/invalid stored definition cannot be confirmed. */}}
  return onRevise?<EditableReview key={proposal.id} {...props} review={review}/>:reviewDialog(props,review,false,()=>undefined);
}

function EditableReview(props:ReviewProps&{review:ReturnType<typeof unavailableDefinitionReview>}){
  const [editing,setEditing]=useState(false),dirty=useRef(false);
  const changed=(value:boolean)=>{dirty.current=value;setEditing(value);};
  return reviewDialog({...props,onDecide:accept=>accept&&dirty.current?Promise.resolve(false):props.onDecide(accept)},props.review,editing,changed);
}

function reviewDialog({draft,proposal,open,busy,error,onClose,onDecide,onRevise,readRequired=false,onRead,readOnly=false}:ReviewProps,review:ReturnType<typeof unavailableDefinitionReview>,editing:boolean,onEditingChange:(dirty:boolean)=>void){
  const pending=proposal.status==='pending';
  async function decide(accept: boolean) { if (await onDecide(accept)) onClose(); }
  return <Modal open={open} title="业务变更提案" scrollBody width={780} onClose={onClose} dismissible={!busy&&!editing}
    footer={<>{readRequired&&onRead&&<Button variant="secondary" busy={busy} onClick={()=>void onRead()}>读取提案和草稿</Button>}<Button variant="secondary" disabled={readOnly||!pending||editing||readRequired} busy={busy} onClick={() => void decide(false)}>拒绝</Button><Button variant="secondary" disabled={busy||editing} onClick={onClose}>继续修改</Button><ProposalAcceptButton reviewable={review.reviewable} disabled={readOnly||!pending||editing||readRequired} busy={busy} onAccept={() => void decide(true)}>接受变更</ProposalAcceptButton></>}>
    <p className="muted">{draft.name} / 草稿 · 来自业务分析助手的修改建议</p>
    {pending ? <><StructuredReviewDiff review={review} statement={proposal.interview.statement} customer={!!onRevise}/>{!readOnly&&review.reviewable&&onRevise&&<AnalystProposalRevision key={proposal.id} proposal={proposal} busy={busy||readRequired} onRevise={onRevise} onClose={onClose} onEditingChange={onEditingChange}/>}</>
      : <Alert tone={proposal.status === 'confirmed' ? 'green' : 'amber'}>{proposal.status === 'confirmed' ? '该提案已确认；当前草稿与历史均已保留。' : '该提案已拒绝；可继续描述修改要求，草稿保持不变。'}</Alert>}
    <p className="muted spaced">接受后保存为新的草稿修订。</p>
    {error && <Alert tone="red">{error}</Alert>}
  </Modal>;
}
