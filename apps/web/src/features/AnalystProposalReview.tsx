import type { AnalystProposal } from '../data/analyst-contract';
import { analystDraftDefinition } from '../data/analyst-workspace';
import type { RecordModel } from '../data/contracts';
import { Alert, Button, Modal } from '../ui/components';
import { ProposalAcceptButton,StructuredReviewDiff } from './BusinessModelingEvidence';
import { reviewDefinitionDiff,unavailableDefinitionReview } from '../data/business-modeling-view';

/** B05 keeps Human review separate from the retained model proposal and its generation. */
export function AnalystProposalReview({ draft, proposal, open, busy, error, onClose, onDecide }: {
  draft: RecordModel; proposal: AnalystProposal; open: boolean; busy: boolean; error: string;
  onClose: () => void; onDecide: (accept: boolean) => Promise<boolean>;
}) {
  const pending = proposal.status === 'pending';
  let review=unavailableDefinitionReview();
  if(pending){try{review=reviewDefinitionDiff(analystDraftDefinition(draft),proposal.proposed,proposal.diff.map(item=>item.section));}catch{/* A missing/invalid stored definition cannot be confirmed. */}}
  async function decide(accept: boolean) { if (await onDecide(accept)) onClose(); }
  return <Modal open={open} title="业务变更提案" width={780} onClose={onClose} dismissible={!busy}
    footer={<><Button variant="secondary" disabled={!pending} busy={busy} onClick={() => void decide(false)}>拒绝</Button><Button variant="secondary" disabled={busy} onClick={onClose}>继续修改</Button><ProposalAcceptButton reviewable={review.reviewable} disabled={!pending} busy={busy} onAccept={() => void decide(true)}>接受变更</ProposalAcceptButton></>}>
    <p className="muted">{draft.name} / 草稿 · 来自业务分析师的修改建议</p>
    {pending ? <StructuredReviewDiff review={review} statement={proposal.interview.statement}/>
      : <Alert tone={proposal.status === 'confirmed' ? 'green' : 'amber'}>{proposal.status === 'confirmed' ? '该提案已确认；当前草稿与历史均已保留。' : '该提案已拒绝；可继续描述修改要求，草稿保持不变。'}</Alert>}
    <p className="muted spaced">接受后形成新的 Draft Revision。资源绑定、冻结、测试与发布仍是独立步骤。</p>
    {error && <Alert tone="red">{error}</Alert>}
  </Modal>;
}
