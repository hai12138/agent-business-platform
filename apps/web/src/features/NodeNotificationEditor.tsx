import { useEffect, useMemo, useRef, useState, useSyncExternalStore } from 'react';
import { access, accessToken } from '../data/access';
import { realBlueprint } from '../data/business-api';
import type { RecordModel } from '../data/contracts';
import { NotificationAuthoring } from '../data/notification-authoring';
import { currentNodeNotification, humanNodeIds, nodeNotificationInterview, nodeNotificationProposal, type NodeCompletionNotification, type NotificationRecipient } from '../data/node-notification-authoring';
import { loadDirectoryData } from '../data/organization-directory';
import { organizationTreeRows, withoutArchived, type DirectoryData } from '../data/organization-tree';
import { pickerRows, toggleSelection } from '../data/org-picker';
import { platform } from '../data/service';
import { Alert, Button, Checkbox, Modal } from '../ui/components';
import { OrgTree, type OrgTreeRowView } from './OrgTree';
import { RuntimeRoleProposalReview } from './RuntimeRoleEditor';
import { resourceError } from './resource-display';

const snapshot = () => accessToken.snapshot() + ':' + accessToken.availabilitySnapshot();
const toggle = (list: string[], id: string, on: boolean) => on ? [...list, id] : list.filter(item => item !== id);

export function NodeNotificationEditor({ business, nodeId, onClose, onSaved }: { business: RecordModel; nodeId: string; onClose: () => void; onSaved: () => void }) {
  const session = useSyncExternalStore(accessToken.subscribe, snapshot, snapshot);
  return <Editor key={business.id + ':' + nodeId + ':' + session} business={business} nodeId={nodeId} onClose={onClose} onSaved={onSaved} />;
}

export function recipientsOf(form: { applicant: boolean; leader?: boolean; participants: boolean; nodes: string[]; persons: string[]; units: string[]; descendants: boolean }): NotificationRecipient[] {
  return [
    ...(form.applicant ? [{ kind: 'applicant' as const }] : []),
    ...(form.leader ? [{ kind: 'applicant_unit_leader' as const }] : []),
    ...(form.participants ? [{ kind: 'participants' as const }] : []),
    ...(form.nodes.length ? [{ kind: 'node_handlers' as const, node_ids: form.nodes }] : []),
    ...(form.persons.length ? [{ kind: 'person' as const, user_ids: form.persons }] : []),
    ...(form.units.length ? [{ kind: 'org_unit' as const, unit_ids: form.units, include_descendants: form.descendants }] : []),
  ];
}

export function formOf(config: NodeCompletionNotification | null) {
  const list = config?.recipients ?? [];
  const find = <K extends NotificationRecipient['kind']>(kind: K) => list.find(item => item.kind === kind) as Extract<NotificationRecipient, { kind: K }> | undefined;
  return { enabled: config?.enabled ?? true, applicant: !!find('applicant'), leader: !!find('applicant_unit_leader'), participants: !!find('participants'), nodes: [...(find('node_handlers')?.node_ids ?? [])],
    persons: [...(find('person')?.user_ids ?? [])], units: [...(find('org_unit')?.unit_ids ?? [])], descendants: find('org_unit')?.include_descendants ?? true };
}

function Editor({ business, nodeId, onClose, onSaved }: { business: RecordModel; nodeId: string; onClose: () => void; onSaved: () => void }) {
  const [base, setBase] = useState(business), [proposal, setProposal] = useState<RecordModel>(), [busy, setBusy] = useState(false), [error, setError] = useState('');
  const [directory, setDirectory] = useState<DirectoryData>(), [history, setHistory] = useState<RecordModel[]>([]);
  const [form, setForm] = useState(() => formOf(currentNodeNotification(realBlueprint(business), nodeId)));
  const mounted = useRef(true), flight = useRef(false);
  const controller = useMemo(() => { try { return new NotificationAuthoring(platform.http.businesses, () => access.session(), window.sessionStorage, accessToken, { key: 'node-notification', validate: nodeNotificationProposal }); } catch { return null; } }, [business.id]);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);
  const run = async (job: () => Promise<void>) => {
    if (flight.current) return;
    flight.current = true; setBusy(true); setError('');
    try { await job(); } catch (reason) { if (mounted.current) setError(resourceError(reason instanceof Error ? reason.message : '节点通知配置失败')); }
    finally { flight.current = false; if (mounted.current) setBusy(false); }
  };
  useEffect(() => { void run(async () => { const [current, loaded, revisions] = await Promise.all([platform.http.businesses.get(business.id), loadDirectoryData(), platform.http.businesses.history(business.id)]); if (mounted.current) { setBase(current); setHistory(revisions); setDirectory(withoutArchived(loaded)); } }); }, []);
  const blueprint = realBlueprint(base), nodes = humanNodeIds(blueprint);
  const nodeName = (id: string) => blueprint.workflow?.nodes.find(node => node.id === id)?.name ?? id;
  const config: NodeCompletionNotification = { enabled: form.enabled, recipients: recipientsOf(form) };
  const propose = (next: NodeCompletionNotification | null) => run(async () => { const interview = nodeNotificationInterview(base, nodeId, next, history); const saved = await controller!.propose(base, interview); if (mounted.current) setProposal(saved); });
  const [collapsedPeople, setCollapsedPeople] = useState<ReadonlySet<string>>(new Set()), [collapsedUnits, setCollapsedUnits] = useState<ReadonlySet<string>>(new Set());
  const flip = (set: ReadonlySet<string>, key: string) => { const next = new Set(set); if (next.has(key)) next.delete(key); else next.add(key); return next; };
  const selectedPeople = new Set(form.persons);
  const personRows: OrgTreeRowView[] = (directory ? pickerRows(directory, '', collapsedPeople, selectedPeople) : []).map(row => ({
    key: row.key, kind: row.kind, label: row.label, code: row.kind === 'person' ? undefined : row.code, subtitle: row.kind === 'person' ? row.subtitle : undefined, depth: row.depth,
    hasChildren: row.hasChildren, expanded: row.expanded, muted: row.disabledPerson || (row.kind !== 'person' && row.status !== 'enabled'), tag: row.disabledPerson ? '已停用' : undefined,
    count: row.kind === 'person' ? undefined : row.count,
    check: { state: row.check, disabled: busy || !row.selectable, label: row.label, onChange: next => setForm({ ...form, persons: [...toggleSelection(selectedPeople, row.personIds, next)] }) },
  }));
  const unitRows: OrgTreeRowView[] = (directory ? organizationTreeRows(directory, '', collapsedUnits) : []).map(node => ({
    key: node.key, kind: node.kind, label: node.name, code: node.code, depth: node.depth, hasChildren: node.hasChildren, expanded: node.expanded, count: node.memberCount,
    check: node.kind === 'unit' ? { state: form.units.includes(node.id) ? 'checked' as const : 'unchecked' as const, disabled: busy, label: node.name, onChange: next => setForm({ ...form, units: toggle(form.units, node.id, next) }) } : undefined,
  }));
  const blocked = busy || !controller;
  return <Modal open title="完成后通知" scrollBody width={850} dismissible={!busy} onClose={onClose} footer={<><Button variant="secondary" disabled={busy} onClick={onClose}>关闭</Button>
    {proposal ? <Button disabled={blocked || proposal.status !== 'Needs Confirmation'} onClick={() => void run(async () => { await controller!.confirm(base, proposal); setProposal(undefined); onSaved(); onClose(); })}>确认通知配置</Button>
      : <><Button variant="secondary" disabled={blocked || !currentNodeNotification(blueprint, nodeId)} onClick={() => void propose(null)}>移除通知配置</Button><Button disabled={blocked || !config.recipients.length} onClick={() => void propose(config)}>生成通知提案</Button></>}</>}>
    <div className="stack"><p>{base.name} · 节点 {nodeName(nodeId)} · 草稿修订 {base.revision}</p>
      <Alert>节点办理完成后向所选人员发送站内通知；内容为固定模板，不含业务字段值；办理人本人不会收到。</Alert>
      {error && <Alert tone="red">{error}</Alert>}
      {proposal ? <RuntimeRoleProposalReview proposal={proposal} /> : <fieldset className="form-layout" disabled={busy}>
        <Checkbox label="启用完成后通知" checked={form.enabled} onChange={event => setForm({ ...form, enabled: event.target.checked })} />
        <Checkbox label="发起人" checked={form.applicant} onChange={event => setForm({ ...form, applicant: event.target.checked })} />
        <Checkbox label="发起人所在部门负责人" checked={!!form.leader} onChange={event => setForm({ ...form, leader: event.target.checked })} />
        <Checkbox label="本流程全部经手人" checked={form.participants} onChange={event => setForm({ ...form, participants: event.target.checked })} />
        <section><h3>指定节点处理人</h3>{nodes.map(id => <Checkbox key={id} label={nodeName(id)} checked={form.nodes.includes(id)} onChange={event => setForm({ ...form, nodes: toggle(form.nodes, id, event.target.checked) })} />)}</section>
        <section><h3>指定人员（可按部门整体勾选，按当前成员展开）</h3><div className="agent-bounded-list"><OrgTree label="指定人员" rows={personRows} onToggle={key => setCollapsedPeople(flip(collapsedPeople, key))} /></div></section>
        <section><h3>指定部门</h3><div className="agent-bounded-list"><OrgTree label="指定部门" rows={unitRows} onToggle={key => setCollapsedUnits(flip(collapsedUnits, key))} /></div>
          <Checkbox label="含下级部门" checked={form.descendants} onChange={event => setForm({ ...form, descendants: event.target.checked })} /></section>
      </fieldset>}
    </div></Modal>;
}
