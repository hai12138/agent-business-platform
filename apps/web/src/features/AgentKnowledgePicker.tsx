import { useEffect, useState } from 'react';
import { AgentAssemblyClient, type KnowledgeOption } from '../data/agent-assembly';
import { platform } from '../data/service';
import { Alert, Button, Checkbox, Empty, Input, Modal, Skeleton } from '../ui/components';

export interface KnowledgeReference { resource_id: string; version: string }

/** Lists published knowledge bases the person can read; a new selection pins the published version the server resolved. */
export function AgentKnowledgePicker({ selected, busy, onConfirm, onClose }: { selected: readonly KnowledgeReference[]; busy: boolean; onConfirm: (next: KnowledgeReference[]) => void; onClose: () => void }) {
  const [options, setOptions] = useState<KnowledgeOption[]>(), [error, setError] = useState(''), [query, setQuery] = useState('');
  const [chosen, setChosen] = useState<string[]>(() => selected.map(item => item.resource_id));
  useEffect(() => {
    let valid = true;
    void new AgentAssemblyClient(platform.http).knowledgeOptions().then(rows => { if (valid) setOptions(rows); })
      .catch(reason => { if (valid) setError(reason instanceof Error ? reason.message : '知识库读取失败'); });
    return () => { valid = false; };
  }, []);
  const shown = (options ?? []).filter(option => (option.name + ' ' + option.description).toLowerCase().includes(query.toLowerCase()));
  const confirm = () => {
    // Already selected references keep their exact version; only newly chosen ones pin the published version.
    const kept = selected.filter(item => chosen.includes(item.resource_id));
    const picked = (options ?? []).filter(option => chosen.includes(option.assetId) && !selected.some(item => item.resource_id === option.assetId)).map(option => ({ resource_id: option.assetId, version: option.publishedVersion }));
    onConfirm([...kept, ...picked]);
  };
  return <Modal open title="选择知识库" dismissible={!busy} onClose={onClose} footer={<><Button variant="secondary" disabled={busy} onClick={onClose}>取消</Button><Button busy={busy} disabled={!options} onClick={confirm}>应用知识库选择</Button></>}>
    <p className="muted">仅列出你可读取、已有可用内容的测试知识库；智能体始终使用知识库当前可用的全部文档，新文档处理完即可被检索。</p>
    <Input aria-label="搜索知识库" placeholder="搜索知识库…" value={query} disabled={busy} onChange={event => setQuery(event.target.value)} />
    {error && <Alert tone="red">{error}</Alert>}
    {!options && !error && <Skeleton rows={3} />}
    {options && !shown.length && <Empty title="没有可选的知识库" description="仅列出你可读取且可用的测试知识库。" />}
    <div className="stack spaced agent-bounded-list" tabIndex={0} role="region" aria-label="知识库列表">{shown.map(option => <div className="formal-choice" key={option.assetId}>
      <Checkbox label={option.name + ' · 已发布版本 ' + option.publishedVersion} checked={chosen.includes(option.assetId)} disabled={busy} onChange={event => setChosen(previous => event.target.checked ? [...previous, option.assetId] : previous.filter(id => id !== option.assetId))} />
      {option.description && <small>{option.description}</small>}</div>)}</div>
  </Modal>;
}
