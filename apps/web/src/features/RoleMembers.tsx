import { formatDateTime } from '../ui/datetime';
import { useState, useSyncExternalStore } from 'react';
import { accountName } from '../data/account-labels';
import { adminError } from '../data/admin-display';
import type { RecordModel } from '../data/contracts';
import type { RoleAssignmentDto, RoleModule } from '../data/http';
import { resource, roleAdministration } from '../data/role-administration';
import { RoleMemberRevocation } from '../data/role-member-revocation';
import { roleDisplay } from '../data/role-display';
import { useAccessGrant } from '../ui/access';
import { Alert, Button, Checkbox, Empty, Modal, Skeleton, Table } from '../ui/components';
import { useAccountLabels } from '../ui/use-account-labels';
import './role-members.css';

export function RoleMembers({ role, rows, onChanged }: { role: RecordModel; rows?: RoleAssignmentDto[]; onChanged: () => void }) {
  const [controller] = useState(() => new RoleMemberRevocation(role, roleAdministration, typeof window === 'undefined' ? undefined : window.sessionStorage));
  const state = useSyncExternalStore(controller.subscribe, controller.snapshot, controller.snapshot);
  const [history, setHistory] = useState(false), [reading, setReading] = useState(false);
  const canRevoke = useAccessGrant({ resource_type: resource(role.module as RoleModule) + '_assignment', action: 'revoke', resource_id: role.id });
  const visible = rows?.filter(row => history || row.status === 'active') ?? [];
  const labels = useAccountLabels(visible.map(row => row.platform_user_id));
  const selected = rows?.find(row => row.id === state.assignmentId);
  const locked = state.phase === 'pending' || state.phase === 'unknown';
  return <section className="stack role-members" aria-label="角色成员">
    <h3>角色成员</h3>
    <Checkbox label="显示已撤销成员" checked={history} onChange={event => setHistory(event.target.checked)} />
    {!rows ? <Skeleton /> : !visible.length ? <Empty title="暂无成员" /> : <Table rows={visible} rowKey={row => row.id} columns={[
      { key: 'name', title: '账号', render: row => <><strong>{accountName(row.platform_user_id, labels)}</strong><small className="muted"> · {row.platform_user_id}</small></> },
      { key: 'status', title: '状态', render: row => row.status === 'active' ? '有效' : '已撤销' },
      { key: 'action', title: '操作', render: row => row.status === 'active' ? <Button variant="secondary" disabled={!canRevoke || locked} onClick={() => controller.select(row)}>撤销成员</Button> : <time>{row.revoked_at ? formatDateTime(row.revoked_at) : '—'}</time> },
    ]} />}
    {state.phase === 'done' && <Alert>{state.message}</Alert>}
    {state.phase === 'unknown' && <Alert tone="amber" title="撤销结果待核实"><p>{adminError(state.message)}</p><Button variant="secondary" busy={reading} onClick={async () => { setReading(true); try { await controller.recover(); onChanged(); } finally { setReading(false); } }}>读取原成员关系</Button></Alert>}
    <Modal open={state.phase === 'confirm' || state.phase === 'pending'} title="撤销角色成员" onClose={() => controller.cancel()}>
      <div className="stack"><p>将撤销 {selected ? accountName(selected.platform_user_id, labels) : '该成员'} 的「{roleDisplay(role).name}」角色关系，保留历史记录。</p>
        <Button disabled={!canRevoke} busy={state.phase === 'pending'} onClick={async () => { await controller.submit(); onChanged(); }}>确认撤销成员</Button>
      </div>
    </Modal>
  </section>;
}
