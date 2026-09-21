import { useCallback, useEffect, useState } from 'react';
import type { Module, RecordModel } from './contracts';
import { platform } from './service';
export function useRecords(module: Module) {
  const [rows, setRows] = useState<RecordModel[]>([]); const [error, setError] = useState(''); const [loading, setLoading] = useState(true); const [revision, setRevision] = useState(0);
  const reload = useCallback(() => setRevision(value => value + 1), []);
  useEffect(() => { let active = true; setLoading(true); setError(''); platform.list(module).then(result => { if (active) setRows(result); }).catch((reason: unknown) => { if (active) setError(reason instanceof Error ? reason.message : '加载失败'); }).finally(() => { if (active) setLoading(false); }); return () => { active = false; }; }, [module, revision]);
  return { rows, error, loading, reload };
}
