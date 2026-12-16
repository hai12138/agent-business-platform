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

/** 删除文档: not retrievable from the moment it is confirmed; deleted in the knowledge engine too, irreversibly. */
export function DeleteDocumentDialog({ name, busy, error, onClose, onConfirm }: { name: string; busy: boolean; error?: string; onClose: () => void; onConfirm: () => void }) {
  const [confirmed, setConfirmed] = useState(false);
  return <Modal open title={'删除文档 · ' + name} dismissible={!busy} onClose={onClose}><div className="stack">
    <Alert tone="amber">删除后立即不再被检索，并从知识引擎中删除，无法恢复。文档会同时从当前知识库移除并自动重新处理；历史修订和审计记录保留。</Alert>
    <Checkbox label="我已确认删除该文档" checked={confirmed} disabled={busy} onChange={event => setConfirmed(event.target.checked)} />
    {error && <Alert tone="red">{error}</Alert>}
    <footer className="modal-footer"><Button variant="secondary" disabled={busy} onClick={onClose}>取消</Button><Button variant="danger" busy={busy} disabled={!confirmed} onClick={onConfirm}>删除文档</Button></footer>
  </div></Modal>;
}

/** Documents already excluded from retrieval whose deletion in the knowledge engine is not finished. */
export function PendingDeletions({ items, busy, onRetry }: { items: readonly { file_id: string; label: string; engine_state: string }[]; busy: boolean; onRetry: (fileId: string) => void }) {
  if (!items.length) return null;
  return <Alert tone="amber" title="知识引擎中的删除未完成">
    <p>以下文档已经不会再被检索，但还没有从知识引擎中删除。请重试删除，不会自动重试：</p>
    <ul>{items.map(item => <li key={item.file_id}>{item.label}{item.engine_state === 'pending' ? '（处理中）' : ''} <Button variant="secondary" disabled={busy} onClick={() => onRetry(item.file_id)}>重试删除</Button></li>)}</ul>
  </Alert>;
}
