import { useEffect, useState } from 'react';
import { loadGate, publishGateState, type PublishGateState, type QaVersion } from '../data/data-qa';
import { formatDateTime } from '../ui/datetime';
import { Alert, Button, Field, Modal, Select } from '../ui/components';

const idle: PublishGateState = { loading: false, error: '', gate: undefined };

/** 发布 dialog: reads the publish gate of the selected version itself, independent of any tab. */
export function PublishDialog({ open, modelId, candidates, pick, busy, onPick, onClose, onPublish }: {
  open: boolean; modelId: string; candidates: QaVersion[]; pick: string; busy: boolean; onPick: (id: string) => void; onClose: () => void; onPublish: () => void;
}) {
  const [gate, setGate] = useState<PublishGateState>(idle);
  useEffect(() => {
    if (!open || !pick) { setGate(idle); return undefined; }
    let live = true;
    setGate({ loading: true, error: '', gate: undefined });
    loadGate(modelId, pick)
      .then(found => { if (live) setGate({ loading: false, error: '', gate: found }); })
      .catch(reason => { if (live) setGate({ loading: false, error: reason instanceof Error ? reason.message : '请稍后重试', gate: undefined }); });
    return () => { live = false; };
  }, [open, modelId, pick]);
  const state = publishGateState(gate, pick);
  return <Modal open={open} title="发布问数模型" onClose={onClose} footer={<><Button variant="secondary" onClick={onClose}>取消</Button><Button busy={busy} disabled={!state.canPublish} onClick={onPublish}>发布</Button></>}>
    <Field label="选择已冻结的版本"><Select value={pick} onChange={event => onPick(event.target.value)}>{candidates.map(v => <option key={v.id} value={v.id}>版本 {v.revision}（{formatDateTime(v.frozen_at)}）</option>)}</Select></Field>
    {state.message && <Alert tone={gate.error ? 'red' : 'amber'}>{state.message}</Alert>}
    <p className="muted">发布会生成该版本的查询视图，之后智能体和用户按该版本提问；发布新版本会取代当前发布版本。</p>
  </Modal>;
}
