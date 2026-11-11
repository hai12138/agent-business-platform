import { useCallback, useEffect, useRef, useState } from 'react';
import { access } from '../data/access';
import { readLeftovers, removeLeftovers } from '../data/prep-leftovers';
import { runtimeClient } from '../data/runtime-client';
import { isOpenInstance, terminateAll } from '../data/runtime-terminate';
import { Alert, Button } from '../ui/components';
import { ProgressBlock } from '../ui/Progress';

/** Test flows an earlier automatic test created but could not clean up (closed tab, crash, outage). */
export function PreparationLeftovers({ businessId, disabled = false, onCleaned }: { businessId: string; disabled?: boolean; onCleaned?: () => void }) {
  const [userId, setUserId] = useState('');
  const [open, setOpen] = useState<{ id: string; revision: number; workflow_state: string }[]>([]);
  const [progress, setProgress] = useState<{ done: number; total: number }>();
  const [failed, setFailed] = useState(0);
  const mounted = useRef(true);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);
  const load = useCallback(async () => {
    const session = await access.session();
    const ids = readLeftovers(session.subject_id, businessId);
    const found = await Promise.all(ids.map(id => runtimeClient.detail(id).then(detail => detail.summary).catch(() => undefined)));
    const live = found.filter((item): item is NonNullable<typeof item> => !!item && isOpenInstance(item));
    removeLeftovers(session.subject_id, businessId, ids.filter(id => !live.some(item => item.id === id)));
    if (mounted.current) { setUserId(session.subject_id); setOpen(live); }
  }, [businessId]);
  useEffect(() => { void load().catch(() => undefined); }, [load]);
  const clean = async () => {
    const targets = open;
    setFailed(0); setProgress({ done: 0, total: targets.length });
    let done = 0, bad = 0;
    const results = await terminateAll(targets as never, '自动测试遗留流程清理', result => { done += 1; if (!result.ok) bad += 1; if (mounted.current) setProgress({ done, total: targets.length }); });
    removeLeftovers(userId, businessId, results.filter(item => item.ok).map(item => item.id));
    if (!mounted.current) return;
    setProgress(undefined); setFailed(bad);
    await load().catch(() => undefined);
    onCleaned?.();
  };
  if (!open.length && !progress && !failed) return null;
  return <div className="stack">
    {open.length > 0 && <Alert tone="amber" title="上次自动测试遗留的测试流程未清理">上次自动测试遗留 {open.length} 个测试流程未清理。
      <div className="actions"><Button variant="secondary" disabled={disabled || !!progress} onClick={() => void clean()}>立即清理</Button></div></Alert>}
    {progress && <ProgressBlock stage="清理遗留的测试流程" done={progress.done} total={progress.total} />}
    {failed > 0 && <Alert tone="red">有 {failed} 个流程未能终止，可稍后重试，或到“未结束的测试流程”卡片处理。</Alert>}
  </div>;
}
