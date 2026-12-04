import { useEffect, useState } from 'react';
import { liveNote, liveStructureStatus } from '../data/dataset-live';
import { loadLatestJob, type DatasetJob, type DatasetRecord } from '../data/datasets';
import { formatDateTime } from '../ui/datetime';
import { Badge, Card } from '../ui/components';

/** 取数方式 实时: the live status of a dataset (there is no sync section and no storage consent). */
export function DatasetLive({ dataset }: { dataset: DatasetRecord }) {
  const [job, setJob] = useState<DatasetJob | undefined>();
  const [loaded, setLoaded] = useState(false);
  useEffect(() => {
    let live = true;
    void loadLatestJob(dataset.id, 'read_structure').then(found => { if (live) { setJob(found); setLoaded(true); } }).catch(() => { if (live) setLoaded(true); });
    return () => { live = false; };
  }, [dataset.id]);
  const status = liveStructureStatus(job);
  return <Card title="取数方式：实时">
    <p><Badge tone="blue">实时</Badge> {loaded ? status.label : '读取中…'}{loaded && status.at ? ' · 最近一次结构读取 ' + formatDateTime(status.at) : ''}</p>
    <p className="muted">{liveNote}</p>
  </Card>;
}
