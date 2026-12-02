import { useEffect, useMemo, useRef, useState, useSyncExternalStore } from 'react';
import { access, accessToken } from '../data/access';
import { realBlueprint } from '../data/business-api';
import type { RecordModel } from '../data/contracts';
import { NotificationAuthoring } from '../data/notification-authoring';
import { currentTimeLimit, timeLimitInterview, timeLimitProposal, type TimeLimitTarget } from '../data/time-limit-authoring';
import { timeLimitText, timeLimitUnitLabels, timeLimitUnits, type TimeLimit, type TimeLimitUnit } from '../data/time-limit';
import { platform } from '../data/service';
import { Alert, Button, Field, Input, Modal, Radio, Select } from '../ui/components';
import { RuntimeRoleProposalReview } from './RuntimeRoleEditor';
import { resourceError } from './resource-display';

const snapshot = () => accessToken.snapshot() + ':' + accessToken.availabilitySnapshot();

/** Handling time limit of one human node or of the whole process; saved as a new draft revision like the completion notification. */
export function TimeLimitEditor({ business, target, onClose, onSaved }: { business: RecordModel; target: TimeLimitTarget; onClose: () => void; onSaved: () => void }) {
  const session = useSyncExternalStore(accessToken.subscribe, snapshot, snapshot);
  return <Editor key={business.id + ':' + (target.kind === 'node' ? target.nodeId : 'process') + ':' + session} business={business} target={target} onClose={onClose} onSaved={onSaved} />;
}

export function limitOf(enabled: boolean, amount: string, unit: TimeLimitUnit): TimeLimit | null {
  return enabled ? { amount: Number(amount), unit } : null;
}

function Editor({ business, target, onClose, onSaved }: { business: RecordModel; target: TimeLimitTarget; onClose: () => void; onSaved: () => void }) {
  const [base, setBase] = useState(business), [proposal, setProposal] = useState<RecordModel>(), [busy, setBusy] = useState(false), [error, setError] = useState('');
  const [history, setHistory] = useState<RecordModel[]>([]);
  const initial = currentTimeLimit(realBlueprint(business), target);
  const [enabled, setEnabled] = useState(!!initial), [amount, setAmount] = useState(String(initial?.amount ?? 1)), [unit, setUnit] = useState<TimeLimitUnit>(initial?.unit ?? 'day');
  const mounted = useRef(true), flight = useRef(false);
  const controller = useMemo(() => { try { return new NotificationAuthoring(platform.http.businesses, () => access.session(), window.sessionStorage, accessToken, { key: 'time-limit', validate: timeLimitProposal }); } catch { return null; } }, [business.id]);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);
  const run = async (job: () => Promise<void>) => {
    if (flight.current) return;
    flight.current = true; setBusy(true); setError('');
    try { await job(); } catch (reason) { if (mounted.current) setError(resourceError(reason instanceof Error ? reason.message : '办理时限配置失败')); }
    finally { flight.current = false; if (mounted.current) setBusy(false); }
  };
  useEffect(() => { void run(async () => { const [current, revisions] = await Promise.all([platform.http.businesses.get(business.id), platform.http.businesses.history(business.id)]); if (mounted.current) { setBase(current); setHistory(revisions); } }); }, []);
  const blueprint = realBlueprint(base);
  const nodeName = target.kind === 'node' ? blueprint.workflow?.nodes.find(node => node.id === target.nodeId)?.name ?? target.nodeId : '';
  const next = limitOf(enabled, amount, unit);
  const propose = () => run(async () => { const interview = timeLimitInterview(base, target, next, history); const saved = await controller!.propose(base, interview); if (mounted.current) setProposal(saved); });
  const blocked = busy || !controller;
  const title = target.kind === 'process' ? '流程整体时限' : '办理时限';
  return <Modal open title={title} scrollBody width={560} dismissible={!busy} onClose={onClose} footer={<><Button variant="secondary" disabled={busy} onClick={onClose}>关闭</Button>
    {proposal ? <Button disabled={blocked || proposal.status !== 'Needs Confirmation'} onClick={() => void run(async () => { await controller!.confirm(base, proposal); setProposal(undefined); onSaved(); onClose(); })}>确认办理时限</Button>
      : <Button disabled={blocked} onClick={() => void propose()}>生成时限提案</Button>}</>}>
    <div className="stack"><p>{base.name} · {target.kind === 'process' ? '从发起到完成' : '节点 ' + nodeName} · 草稿修订 {base.revision} · 当前：{timeLimitText(initial)}</p>
      <Alert>{target.kind === 'process' ? '流程整体时限从发起时起算。' : '节点时限从待办生成起算，转交与委托不重新计时；退回后新待办重新计时。'}按自然时间计算；运行时只显示时限与“已超时”，不提醒、不催办、不自动处理。</Alert>
      {error && <Alert tone="red">{error}</Alert>}
      {proposal ? <RuntimeRoleProposalReview proposal={proposal} /> : <fieldset className="form-layout" disabled={busy}>
        <Radio name="time-limit-mode" label="无时限" checked={!enabled} onChange={() => setEnabled(false)} />
        <Radio name="time-limit-mode" label="设置时限" checked={enabled} onChange={() => setEnabled(true)} />
        {enabled && <div className="actions"><Field label="时限数值（1–9999 的整数）"><Input aria-label="时限数值" inputMode="numeric" value={amount} maxLength={4} onChange={event => setAmount(event.target.value)} /></Field>
          <Field label="单位"><Select aria-label="时限单位" value={unit} onChange={event => setUnit(event.target.value as TimeLimitUnit)}>{timeLimitUnits.map(item => <option key={item} value={item}>{timeLimitUnitLabels[item]}</option>)}</Select></Field></div>}
      </fieldset>}
    </div></Modal>;
}
