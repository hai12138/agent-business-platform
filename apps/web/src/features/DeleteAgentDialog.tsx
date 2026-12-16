import { useEffect, useState } from 'react';
import { HttpResponseError } from '../data/contracts';
import type { AgentAssemblyClient, AgentUsage } from '../data/agent-assembly';
import { Alert, Button, Checkbox, Modal, Skeleton } from '../ui/components';

export const deleteAgentError = (reason: unknown): string => {
  if (reason instanceof HttpResponseError) {
    if (reason.status === 403) return '当前账号无权删除此智能体。';
    if (reason.status === 409) return '该智能体仍在使用或状态刚刚变化，请关闭后重新读取。';
    if (reason.status === 404) return '没有找到这个智能体，可能已被删除。';
  }
  return '删除未完成，请稍后重试。';
};

/** Soft delete of an agent: refused while it is published or switched on, never touches history. */
export function DeleteAgentDialog({ client, agentId, name, onClose, onDeleted }: {
  client: Pick<AgentAssemblyClient, 'usages' | 'remove'>; agentId: string; name: string; onClose: () => void; onDeleted: () => void;
}) {
  const [usages, setUsages] = useState<AgentUsage[]>();
  const [confirmed, setConfirmed] = useState(false), [busy, setBusy] = useState(false), [error, setError] = useState('');
  useEffect(() => {
    let live = true;
    client.usages(agentId).then(rows => { if (live) setUsages(rows); }).catch(reason => { if (live) { setUsages([]); setError(deleteAgentError(reason)); } });
    return () => { live = false; };
  }, [client, agentId]);
  async function submit() {
    if (busy || !confirmed || usages?.length) return;
    setBusy(true); setError('');
    try { await client.remove(agentId); onDeleted(); }
    catch (reason) { setError(deleteAgentError(reason)); setConfirmed(false); }
    finally { setBusy(false); }
  }
  const inUse = !!usages?.length;
  return <Modal open title={'删除智能体 · ' + name} dismissible={!busy} onClose={onClose}><div className="stack">
    {!usages ? <Skeleton /> : inUse
      ? <Alert tone="red" title="该智能体仍在使用，不能删除">
        <p>请先在「发布与运行」中取消发布、停用后再删除：</p>
        <ul>{usages.map(item => <li key={item.kind + item.label}>{item.label}</li>)}</ul>
      </Alert>
      : <><Alert tone="amber">删除后该智能体不再出现在列表和选择处，也不能再发布或收发消息；已有的版本、对话记录、审计和计量会保留，不可恢复。</Alert>
        <Checkbox label="我已确认删除该智能体" checked={confirmed} disabled={busy} onChange={event => setConfirmed(event.target.checked)} /></>}
    {error && <Alert tone="red">{error}</Alert>}
    <footer className="modal-footer"><Button variant="secondary" disabled={busy} onClick={onClose}>取消</Button><Button variant="danger" busy={busy} disabled={!confirmed || inUse || !usages} onClick={() => void submit()}>删除智能体</Button></footer>
  </div></Modal>;
}
