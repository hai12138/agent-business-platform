import { useCallback, useEffect, useRef } from 'react';
import { accessToken } from '../data/access';
import { readRoleReferences } from '../data/role-references';
import { platform } from '../data/service';
import { Alert, Empty, ErrorState, Skeleton, Table } from '../ui/components';
import { Link } from '../ui/router';
import { useRuntimeRead } from './RuntimeInteraction';
import './role-members.css';

export function RoleReferences({ roleId }: { roleId: string }) {
  const pending = useRef<AbortController | null>(null);
  const read = useCallback(() => {
    pending.current?.abort();
    const controller = new AbortController();pending.current = controller;
    return readRoleReferences(roleId, platform.http.businesses, accessToken, controller.signal);
  }, [roleId]);
  useEffect(() => () => { pending.current?.abort(); }, [read]);
  const state = useRuntimeRead(read);
  return <section className="stack role-references" aria-label="业务角色引用"><h3>引用此角色的业务</h3>
    {state.loading ? <Skeleton /> : state.error ? <ErrorState message={state.error} onRetry={state.reload} /> : state.data && <>
      {state.data.unreadable > 0 && <Alert tone="amber">{state.data.unreadable} 项业务的冻结版本未能读取，请刷新核实。</Alert>}
      {state.data.rows.length ? <Table rows={state.data.rows} rowKey={row => row.businessId + ':' + (row.versionId ?? 'draft')} columns={[
        { key: 'business', title: '业务', render: row => <Link href={'/businesses/' + row.businessId + '/designer'}>{row.name}</Link> },
        { key: 'version', title: '版本', render: row => (row.versionId ? '冻结' : '草稿') + ' r' + row.revision },
        { key: 'uses', title: '用途', render: row => row.uses.join('；') },
      ]} /> : <Empty title="可见业务中暂无引用" />}
      <small className="muted">已读取 {state.data.businesses} 项可见业务的草稿与冻结版本。停用会影响角色校验，历史记录保留。</small>
    </>}
  </section>;
}
