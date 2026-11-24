import { useState } from 'react';
import { forecastText, organizationRemovalError, personDeleteError, type RemovalForecast } from '../data/removal';
import { securityDirectory, type PersonDeleteResult, type RemovalOutcome } from '../data/security-directory';
import { Alert, Button, Checkbox, Modal } from '../ui/components';

/** Logical person deletion: confirms the consequences and shows what was cleaned up. */
export function DeletePersonDialog({ userId, name, placements, onClose, onDeleted }: {
  userId: string; name: string; placements: string[]; onClose: () => void; onDeleted: (result: PersonDeleteResult) => void;
}) {
  const [confirmed, setConfirmed] = useState(false), [busy, setBusy] = useState(false), [error, setError] = useState(''), [result, setResult] = useState<PersonDeleteResult>();
  async function submit() {
    if (busy || !confirmed) return;
    setBusy(true); setError('');
    try { const done = await securityDirectory.deletePerson(userId); setResult(done); onDeleted(done); }
    catch (reason) { setError(personDeleteError(reason)); setConfirmed(false); }
    finally { setBusy(false); }
  }
  return <Modal open title={'删除人员 · ' + name} dismissible={!busy} onClose={onClose}><div className="stack">
    {result ? <Alert tone={result.keycloak_synced ? 'green' : 'amber'}>已删除。结束组织归属 {result.ended_memberships} 个，撤销业务角色 {result.revoked_business_roles} 个、平台角色 {result.revoked_platform_roles} 个。{result.keycloak_synced ? '登录账号已停用。' : '登录服务同步未确认，请确认该账号已停用。'}</Alert> : <>
      <Alert tone="amber">删除后该人员不能登录，全部组织归属将结束，全部业务角色和平台角色将撤销；历史记录保留，且不可恢复。</Alert>
      <p>当前组织归属：{placements.length ? placements.join('、') : '无'}</p>
      <Checkbox label="我已确认删除该人员" checked={confirmed} disabled={busy} onChange={event => setConfirmed(event.target.checked)} />
      {error && <Alert tone="red">{error}</Alert>}</>}
    <footer className="modal-footer"><Button variant="secondary" disabled={busy} onClick={onClose}>{result ? '关闭' : '取消'}</Button>{!result && <Button variant="danger" busy={busy} disabled={!confirmed} onClick={() => void submit()}>确认删除</Button>}</footer>
  </div></Modal>;
}

/** Unit / organization removal: the server decides between deleting and archiving. */
export function RemoveNodeDialog({ kind, name, forecast, run, onClose, onRemoved }: {
  kind: 'organization' | 'unit'; name: string; forecast: RemovalForecast; run: () => Promise<RemovalOutcome>; onClose: () => void; onRemoved: (outcome: RemovalOutcome) => void;
}) {
  const label = kind === 'unit' ? '部门' : '组织';
  const [confirmed, setConfirmed] = useState(false), [busy, setBusy] = useState(false), [error, setError] = useState(''), [outcome, setOutcome] = useState<RemovalOutcome>();
  async function submit() {
    if (busy || !confirmed) return;
    setBusy(true); setError('');
    try { const done = await run(); setOutcome(done); onRemoved(done); }
    catch (reason) { setError(organizationRemovalError(reason)); setConfirmed(false); }
    finally { setBusy(false); }
  }
  const expectation = forecastText(forecast, label);
  return <Modal open title={'删除' + label + ' · ' + name} dismissible={!busy} onClose={onClose}><div className="stack">
    {outcome ? <Alert tone="green">{outcome.outcome === 'deleted' ? '已删除。' : '已归档，可在“显示已归档”中只读查看。'}</Alert> : <>
      <Alert tone={forecast.kind === 'blocked' ? 'red' : 'amber'}>{expectation}</Alert>
      <Checkbox label={'我已确认移除该' + label} checked={confirmed} disabled={busy || forecast.kind === 'blocked'} onChange={event => setConfirmed(event.target.checked)} />
      {error && <Alert tone="red">{error}</Alert>}</>}
    <footer className="modal-footer"><Button variant="secondary" disabled={busy} onClick={onClose}>{outcome ? '关闭' : '取消'}</Button>{!outcome && <Button variant="danger" busy={busy} disabled={!confirmed} onClick={() => void submit()}>确认移除</Button>}</footer>
  </div></Modal>;
}
