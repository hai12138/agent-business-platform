import { useEffect, useState } from 'react';
import { ContentClient, type ContentAsset } from '../data/content';
import { platform } from '../data/service';
import { Alert, Button, Checkbox, Empty, Input, Modal, Skeleton } from '../ui/components';

export interface KnowledgeReference { resource_id: string; version: string }
const MAX_PAGES = 10;

/** Lists enabled TEST knowledge bases the person can read; the exact reference uses the asset's current selected revision. The server validates publication on save. */
export function AgentKnowledgePicker({ selected, busy, onConfirm, onClose }: { selected: readonly KnowledgeReference[]; busy: boolean; onConfirm: (next: KnowledgeReference[]) => void; onClose: () => void }) {
  const [assets, setAssets] = useState<ContentAsset[]>(), [error, setError] = useState(''), [query, setQuery] = useState('');
  const [chosen, setChosen] = useState<string[]>(() => selected.map(item => item.resource_id));
  useEffect(() => {
    let valid = true;
    void (async () => {
      const client = new ContentClient(platform.http), rows: ContentAsset[] = [];
      let offset: number | null = 0;
      for (let page = 0; offset !== null && page < MAX_PAGES; page += 1) { const result: Awaited<ReturnType<ContentClient['page']>> = await client.page(offset); rows.push(...result.items); offset = result.next_offset; }
      if (valid) setAssets(rows.filter(asset => !asset.disabled && asset.environment === 'TEST' && asset.sources.length > 0));
    })().catch(reason => { if (valid) setError(reason instanceof Error ? reason.message : '知识库读取失败'); });
    return () => { valid = false; };
  }, []);
  const shown = (assets ?? []).filter(asset => (asset.name + ' ' + asset.description).toLowerCase().includes(query.toLowerCase()));
  const confirm = () => {
    // Already selected references keep their exact version; only newly chosen ones pin the current revision.
    const kept = selected.filter(item => chosen.includes(item.resource_id));
    const picked = (assets ?? []).filter(asset => chosen.includes(asset.id) && !selected.some(item => item.resource_id === asset.id)).map(asset => ({ resource_id: asset.id, version: String(asset.selected_revision) }));
    onConfirm([...kept, ...picked]);
  };
  return <Modal open title="选择知识库" dismissible={!busy} onClose={onClose} footer={<><Button variant="secondary" disabled={busy} onClick={onClose}>取消</Button><Button busy={busy} disabled={!assets} onClick={confirm}>应用知识库选择</Button></>}>
    <p className="muted">选择后固定引用该知识库当前的版本；是否已发布由保存时的服务端校验决定。</p>
    <Input aria-label="搜索知识库" placeholder="搜索知识库…" value={query} disabled={busy} onChange={event => setQuery(event.target.value)} />
    {error && <Alert tone="red">{error}</Alert>}
    {!assets && !error && <Skeleton rows={3} />}
    {assets && !shown.length && <Empty title="没有可选的知识库" description="仅列出你可读取且可用的测试知识库。" />}
    <div className="stack spaced agent-bounded-list" tabIndex={0} role="region" aria-label="知识库列表">{shown.map(asset => <div className="formal-choice" key={asset.id}>
      <Checkbox label={asset.name + ' · 版本 ' + asset.selected_revision} checked={chosen.includes(asset.id)} disabled={busy} onChange={event => setChosen(previous => event.target.checked ? [...previous, asset.id] : previous.filter(id => id !== asset.id))} />
      {asset.description && <small>{asset.description}</small>}</div>)}</div>
  </Modal>;
}
