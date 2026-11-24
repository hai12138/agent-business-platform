import { useState } from 'react';
import { platform } from '../data/service';
import { assignableUnits, assignableUsers, membershipBody, membershipError, primaryAllowed, userPlacements, type DirectoryData } from '../data/organization-tree';
import { Alert, Button, Checkbox, Empty, Field, Modal, Select } from '../ui/components';

const NOT_SUPPORTED = '提示：暂不支持移除或变更已有的组织归属，请谨慎添加。';
type Outcome = { ok: boolean; message: string };
async function addMembership(userId: string, unitId: string, primary: boolean): Promise<Outcome> {
  try { await platform.http.request('/organization-memberships', 'POST', membershipBody(userId, unitId, primary)); return { ok: true, message: '已添加' }; }
  catch (reason) { return { ok: false, message: membershipError(reason) }; }
}

/** Pick people for one unit; primary can only be set for people who have none. */
export function AssignUsersDialog({ data, unit, onClose, onDone }: { data: DirectoryData; unit: { id: string; path: string }; onClose: () => void; onDone: () => void }) {
  const candidates = assignableUsers(data, unit.id);
  const [picked, setPicked] = useState<Record<string, boolean>>({}), [primary, setPrimary] = useState<Record<string, boolean>>({});
  const [busy, setBusy] = useState(false), [results, setResults] = useState<Record<string, Outcome>>({});
  const chosen = candidates.filter(row => picked[row.userId]);
  const isPrimary = (row: (typeof candidates)[number]) => !row.hasPrimary && (primary[row.userId] ?? row.defaultPrimary);
  async function submit() {
    if (busy || !chosen.length) return;
    setBusy(true);
    const next: Record<string, Outcome> = {};
    for (const row of chosen) next[row.userId] = await addMembership(row.userId, unit.id, isPrimary(row));
    setResults(next); setBusy(false);
    if (Object.values(next).some(item => item.ok)) onDone();
  }
  const finished = Object.keys(results).length > 0;
  return <Modal open title={'添加成员 · ' + unit.path} dismissible={!busy} onClose={onClose}><div className="stack">
    <Alert>{NOT_SUPPORTED}</Alert>
    {candidates.length === 0 ? <Empty title="没有可添加的人员" description="所有启用人员都已在该部门，或该部门未启用。" /> : <ul className="membership-pick-list" aria-label="可添加的人员">{candidates.map(row => <li key={row.userId}>
      <Checkbox label={row.name + (row.account ? '（' + row.account + '）' : '')} checked={!!picked[row.userId]} disabled={busy || finished} onChange={event => setPicked({ ...picked, [row.userId]: event.target.checked })} />
      <Checkbox label="设为主归属" checked={isPrimary(row)} disabled={busy || finished || row.hasPrimary || !picked[row.userId]} onChange={event => setPrimary({ ...primary, [row.userId]: event.target.checked })} />
      {row.hasPrimary && <small className="muted">已有主归属</small>}
      {results[row.userId] && <small className={results[row.userId].ok ? 'membership-ok' : 'membership-fail'}>{results[row.userId].message}</small>}
    </li>)}</ul>}
    <footer className="modal-footer"><Button variant="secondary" disabled={busy} onClick={onClose}>{finished ? '关闭' : '取消'}</Button><Button busy={busy} disabled={!chosen.length || finished} onClick={() => void submit()}>确认添加（{chosen.length}）</Button></footer>
  </div></Modal>;
}

/** Pick a unit for one person from the full-path list of enabled units. */
export function AssignUnitDialog({ data, person, onClose, onDone }: { data: DirectoryData; person: { id: string; name: string }; onClose: () => void; onDone: () => void }) {
  const units = assignableUnits(data, person.id), canPrimary = primaryAllowed(data, person.id);
  const [unitId, setUnitId] = useState(''), [primary, setPrimary] = useState(canPrimary && userPlacements(data, person.id).length === 0);
  const [busy, setBusy] = useState(false), [result, setResult] = useState<Outcome>();
  async function submit() {
    if (busy || !unitId) return;
    setBusy(true);
    const outcome = await addMembership(person.id, unitId, canPrimary && primary);
    setResult(outcome); setBusy(false);
    if (outcome.ok) onDone();
  }
  return <Modal open title={'分配组织 · ' + person.name} dismissible={!busy} onClose={onClose}><div className="stack">
    <Alert>{NOT_SUPPORTED}</Alert>
    {userPlacements(data, person.id).length > 0 && <p>当前归属：{userPlacements(data, person.id).map(row => row.path + (row.primary ? '（主）' : '')).join('、')}</p>}
    {units.length === 0 ? <Empty title="没有可分配的部门" description="所有启用的部门都已加入，或尚无启用的部门。" /> : <>
      <Field label="组织单元"><Select aria-label="组织单元" value={unitId} disabled={busy || result?.ok} onChange={event => setUnitId(event.target.value)}><option value="">选择部门</option>{units.map(row => <option key={row.unitId} value={row.unitId}>{row.path}</option>)}</Select></Field>
      <Checkbox label="设为主归属" checked={canPrimary && primary} disabled={busy || result?.ok || !canPrimary} onChange={event => setPrimary(event.target.checked)} />
      {!canPrimary && <small className="muted">该人员已有主归属，不能再设置。</small>}</>}
    {result && <Alert tone={result.ok ? 'green' : 'red'}>{result.message}</Alert>}
    <footer className="modal-footer"><Button variant="secondary" disabled={busy} onClick={onClose}>{result?.ok ? '关闭' : '取消'}</Button><Button busy={busy} disabled={!unitId || result?.ok} onClick={() => void submit()}>确认分配</Button></footer>
  </div></Modal>;
}
