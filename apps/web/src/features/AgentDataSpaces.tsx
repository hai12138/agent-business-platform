import { useEffect, useState } from 'react';
import { DataSpaceClient, accessLabels, type DataAccess, type DataSpace } from '../data/data-spaces';
import { Alert, Button, Checkbox, Empty, Select, Skeleton } from '../ui/components';

type Grant = { space_id: string; access: DataAccess };
const client = new DataSpaceClient();

/** 装配 → 资料库: which data spaces the agent uses and what it may do in each. Tables and records
 *  added later are available at once (like a knowledge base); no new agent version is needed. */
export function AgentDataSpaces({ selected, disabled, onChange }: { selected: readonly Grant[]; disabled?: boolean; onChange: (next: Grant[]) => void }) {
  const [spaces, setSpaces] = useState<DataSpace[]>();
  const [error, setError] = useState('');
  useEffect(() => {
    let live = true;
    client.spaces().then(rows => { if (live) setSpaces(rows); }, reason => { if (live) setError(reason instanceof Error ? reason.message : '读取资料库失败'); });
    return () => { live = false; };
  }, []);
  const grant = (id: string) => selected.find(item => item.space_id === id);
  const unknown = selected.filter(item => spaces && !spaces.some(space => space.id === item.space_id));
  return <>
    <p className="muted">选择资料库与权限：只读（查询）、可增改记录、可建表。对话中的修改都要用户本人确认后才保存；资料库里新建的表和数据立即可用，无需重新发布。</p>
    {error && <Alert tone="red">{error}</Alert>}
    {!spaces && !error ? <Skeleton rows={2} /> : !spaces?.length ? <Empty title="还没有资料库" description="在 资源中心 → 资料库 中新建后再来装配。" /> :
      spaces.map(space => {
        const current = grant(space.id);
        return <div key={space.id} className="actions">
          <Checkbox label={space.name + ' · ' + space.tableCount + ' 张数据表'} checked={!!current} disabled={disabled}
            onChange={event => onChange(event.target.checked ? [...selected, { space_id: space.id, access: 'read' }] : selected.filter(item => item.space_id !== space.id))} />
          {current && <Select aria-label={'权限 ' + space.name} value={current.access} disabled={disabled}
            onChange={event => onChange(selected.map(item => (item.space_id === space.id ? { ...item, access: event.target.value as DataAccess } : item)))}>
            {(Object.keys(accessLabels) as DataAccess[]).map(access => <option key={access} value={access}>{accessLabels[access]}</option>)}
          </Select>}
        </div>;
      })}
    {!!unknown.length && <Alert tone="amber">已装配的 {unknown.length} 个资料库已归档或不在你的租户内，冻结前请移除。
      <Button variant="secondary" disabled={disabled} onClick={() => onChange(selected.filter(item => !unknown.includes(item)))}>移除</Button></Alert>}
  </>;
}
