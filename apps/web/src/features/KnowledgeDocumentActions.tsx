import { useState } from 'react';
import { Alert, Button, Checkbox, Modal } from '../ui/components';

/** 终止处理: two clicks (the second names the consequence); the platform stops waiting and never publishes this run. */
export function StopProcessingButton({ busy, onStop }: { busy: boolean; onStop: () => void | Promise<unknown> }) {
  const [asking, setAsking] = useState(false);
  if (!asking) return <Button variant="secondary" disabled={busy} onClick={() => setAsking(true)}>终止处理</Button>;
  return <span className="stop-processing-confirm" role="group" aria-label="确认终止处理">
    <small className="muted">终止后不会发布本次处理结果，可随时重新处理；已提交到知识引擎的解析可能仍会在后台结束。</small>{' '}
    <Button busy={busy} onClick={() => { void onStop(); setAsking(false); }}>确认终止</Button>{' '}
    <Button variant="secondary" disabled={busy} onClick={() => setAsking(false)}>取消</Button>
  </span>;
}

/** 删除文档: the document leaves the knowledge base's sources (a new draft revision); history keeps the old revisions. */
export function DeleteDocumentDialog({ name, only, busy, onClose, onConfirm }: { name: string; only: boolean; busy: boolean; onClose: () => void; onConfirm: () => void }) {
  const [confirmed, setConfirmed] = useState(false);
  return <Modal open title={'删除文档 · ' + name} dismissible={!busy} onClose={onClose}><div className="stack">
    {only
      ? <Alert tone="red">这是知识库里唯一的文档，不能单独删除。可以先上传新文档，或停用整个知识库。</Alert>
      : <><Alert tone="amber">文档会从当前知识库移除并自动重新处理；处理完成后，智能体不再引用该文档。历史修订和审计记录保留，已移除的文档文件本身不会被清除。</Alert>
        <Checkbox label="我已确认删除该文档" checked={confirmed} disabled={busy} onChange={event => setConfirmed(event.target.checked)} /></>}
    <footer className="modal-footer"><Button variant="secondary" disabled={busy} onClick={onClose}>取消</Button><Button variant="danger" busy={busy} disabled={only || !confirmed} onClick={onConfirm}>删除文档</Button></footer>
  </div></Modal>;
}
