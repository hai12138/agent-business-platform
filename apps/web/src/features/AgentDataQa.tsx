import { useEffect, useState } from 'react';
import { assemblableModels, listModels, loadPublication, loadVersions, toggleAssembled, type AssemblableModel } from '../data/data-qa';
import { Alert, Button, Checkbox, Empty, Skeleton } from '../ui/components';

/** 问数能力: published 问数 models of the agent's tenant; the agent follows each model's latest published version. */
export function AgentDataQa({ selected, disabled, onChange }: { selected: readonly string[]; disabled?: boolean; onChange: (next: string[]) => void }) {
  const [models, setModels] = useState<AssemblableModel[]>();
  const [error, setError] = useState('');
  useEffect(() => {
    let live = true;
    (async () => {
      const rows = await listModels();
      const detailed = await Promise.all(rows.map(async model => ({ model, versions: await loadVersions(model.id).catch(() => []), publication: await loadPublication(model.id).catch(() => undefined) })));
      if (live) setModels(assemblableModels(detailed));
    })().catch(reason => { if (live) setError(reason instanceof Error ? reason.message : '读取问数模型失败'); });
    return () => { live = false; };
  }, []);
  const unknown = selected.filter(id => models && !models.some(model => model.id === id));
  return <>
    <p className="muted">选择已发布的问数模型，智能体会按各模型当前发布的版本回答数据问题；未发布的模型不能装配。</p>
    {error && <Alert tone="red">{error}</Alert>}
    {!models && !error ? <Skeleton /> : !models?.length ? <Empty title="没有可装配的问数模型" description="在 问数 → 问数模型 中发布后再来装配。" /> :
      models.map(model => <div key={model.id} className="actions"><Checkbox label={model.name + ' · 当前版本 ' + (model.versionRevision ?? '—') + ' · ' + model.metricCount + ' 个指标'} checked={selected.includes(model.id)} disabled={disabled} onChange={event => onChange(toggleAssembled(selected, model.id, event.target.checked))} /></div>)}
    {!!unknown.length && <Alert tone="amber">已装配的 {unknown.length} 个问数模型当前未发布或不在你的租户内，冻结前请移除。
      <Button variant="secondary" disabled={disabled} onClick={() => onChange(selected.filter(id => !unknown.includes(id)))}>移除</Button></Alert>}
  </>;
}
