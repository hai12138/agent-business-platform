import { useEffect, useMemo, useRef, useState, useSyncExternalStore } from 'react';
import { proposalDefinition, realBlueprint } from '../data/business-api';
import type { BusinessBlueprint } from '../data/business-modeling-contract';
import type { RecordModel } from '../data/contracts';
import { access } from '../data/access';
import { ModelApprovalsClient } from '../data/model-approvals';
import { ModelGovernanceClient } from '../data/model-governance';
import { platform } from '../data/service';
import { adminError } from '../data/admin-display';
import {
  EGRESS_SECTION_ID, applyEgressChoices, egressCandidate, egressReference, fieldLevelLabel, fieldsNeedingEgress,
  preferredEgress, readEgressPolicy, type EgressCandidate,
} from '../data/business-wizard-egress';
import { Alert, Button, Card, Select, Skeleton, Status, Table } from '../ui/components';
import { CapabilityAuthoringController } from './business-capability-authoring-controller';
import type { WizardContext } from './BusinessWizardSteps';

async function destinationNames(): Promise<Map<string, string>> {
  const names = new Map<string, string>();
  try {
    const models = await new ModelGovernanceClient(platform.http).models();
    const approvals = new ModelApprovalsClient(platform.http);
    await Promise.all(models.map(async model => {
      try {
        const approval = await approvals.get(model.id);
        const provider = (model.configuration as { provider?: string }).provider;
        if (approval.destination_id && provider) names.set(approval.destination_id, provider);
      } catch { /* destination names are optional detail */ }
    }));
  } catch { /* destination names are optional detail */ }
  return names;
}

/** 敏感数据外发规则: classified fields without an egress rule, written through a governed proposal. */
export function EgressSection({ ctx }: { ctx: WizardContext }) {
  const { interview, draft, readOnly, refreshReadiness } = ctx;
  const conversation = interview.conversation;
  const controller = useMemo(() => new CapabilityAuthoringController(draft, platform.http.businesses, access, undefined, 'egress'), [draft]);
  useEffect(() => () => controller.dispose(), [controller]);
  useEffect(() => { controller.activate(); void controller.read(); }, [controller]);
  const state = useSyncExternalStore(controller.subscribe, controller.snapshot, controller.snapshot);

  const business = state.business ?? draft;
  const blueprint = useMemo(() => { try { return realBlueprint(business); } catch { return ctx.definition; } }, [business, ctx.definition]);
  const needing = fieldsNeedingEgress(blueprint);

  const [candidates, setCandidates] = useState<EgressCandidate[] | undefined>(undefined);
  const [loadError, setLoadError] = useState('');
  const [choices, setChoices] = useState<Record<string, string>>({});
  const [notice, setNotice] = useState('');
  const mounted = useRef(true);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);

  const load = async () => {
    if (!conversation) return;
    setLoadError('');
    try {
      const resolution = await interview.analyst.resources(conversation, 'data_egress_policy');
      const resources = resolution.candidates.length ? resolution.candidates : resolution.resource ? [resolution.resource] : [];
      const names = await destinationNames();
      const rows = await Promise.all(resources.map(async resource => {
        let policy;
        try { policy = readEgressPolicy(await platform.http.request('/data-egress-policies/' + resource.id)); } catch { policy = undefined; }
        return egressCandidate(resource, policy, draft.id, names);
      }));
      if (mounted.current) setCandidates(rows);
    } catch (reason) {
      if (mounted.current) { setCandidates([]); setLoadError(adminError(reason instanceof Error ? reason.message : String(reason))); }
    }
  };
  const loadKey = conversation?.id + ':' + draft.revision;
  useEffect(() => { void load(); }, [loadKey]);

  useEffect(() => {
    if (!state.conflict) return;
    setNotice('业务已被他人更新，已重新读取最新内容；请核对后再保存。');
    void platform.get('businesses', draft.id).then(fresh => interview.setDraft(fresh)).catch(() => undefined);
  }, [state.conflict]);

  const preferred = candidates ? preferredEgress(candidates) : undefined;
  const choiceOf = (fieldId: string) => choices[fieldId] ?? preferred?.id ?? '';
  const complete = needing.length > 0 && needing.every(field => !!choiceOf(field.id));
  const pendingProposal = state.proposal?.status === 'Needs Confirmation' ? state.proposal : undefined;
  const busy = state.busy;

  const save = () => {
    const selections: Record<string, ReturnType<typeof egressReference>> = {};
    for (const field of needing) {
      const candidate = candidates?.find(item => item.id === choiceOf(field.id));
      if (candidate) selections[field.id] = egressReference(candidate);
    }
    const fields = applyEgressChoices(blueprint.fields, selections);
    const statement = '为 ' + needing.length + ' 个敏感字段指定外发规则：' + needing.map(field => field.name).join('、') + '。';
    setNotice('');
    void controller.proposeFieldEgress(fields, statement);
  };

  if (!needing.length && !pendingProposal) return null;
  if (!candidates && !loadError) return <Card title="敏感数据外发规则"><div id={EGRESS_SECTION_ID}><Skeleton /></div></Card>;

  const nameOfPolicy = (id: string) => candidates?.find(item => item.id === id)?.description ?? id.slice(0, 8);
  return <Card title="敏感数据外发规则" actions={!readOnly && !pendingProposal && <Button variant="secondary" disabled={!preferred || busy || !!state.pending} onClick={() => setChoices(Object.fromEntries(needing.map(field => [field.id, preferred!.id])))}>全部使用本业务规则</Button>}>
    <div id={EGRESS_SECTION_ID}>
      <p className="muted">以下字段包含个人或敏感信息，需要指定适用的外发规则。外发规则决定这些数据能否发送到外部模型或系统；所选规则只允许公开数据外发时，这些字段不会被发送。</p>
      {loadError && <Alert tone="amber">{loadError}</Alert>}
      {notice && <Alert tone="red">{notice}</Alert>}
      {state.message && <Alert tone={state.conflict ? 'red' : 'blue'}>{state.message}</Alert>}
      {candidates && !candidates.length && !loadError && <Alert tone="amber">没有可用的外发规则，请联系管理员在资源中心配置</Alert>}
      {!!needing.length && <Table caption="敏感字段外发规则" rows={needing} rowKey={field => field.id} columns={[
        { key: 'field', title: '字段', render: field => field.name },
        { key: 'level', title: '敏感级别', render: field => fieldLevelLabel(field.classification) },
        { key: 'rule', title: '外发规则', render: field => <Select aria-label={field.name + '外发规则'} value={choiceOf(field.id)} disabled={readOnly || !!pendingProposal || !candidates?.length} onChange={event => setChoices(prev => ({ ...prev, [field.id]: event.target.value }))}>
          <option value="">选择外发规则</option>
          {(candidates ?? []).map(item => <option key={item.id} value={item.id} disabled={!item.usable}>{item.description}</option>)}
        </Select> },
        { key: 'state', title: '状态', render: field => <Status value={choiceOf(field.id) ? '已选择' : '待指定'} /> },
      ]} />}
      {!readOnly && !pendingProposal && !!needing.length && <div className="actions spaced">
        <Button disabled={!complete || !state.rights?.propose || busy || !!state.pending} busy={busy} onClick={save}>保存外发规则</Button>
      </div>}
      {readOnly && <p className="muted">此分析由其他人员创建，仅可查看。</p>}
      {pendingProposal && <div className="stack spaced">
        <h4>待确认的外发规则变更</h4>
        <ul>{pendingFields(pendingProposal, blueprint).map(item => <li key={item.id}>{item.name}：{nameOfPolicy(item.policy)}</li>)}</ul>
        <div className="actions">
          <Button disabled={!state.rights?.confirm || !!state.pending || busy} busy={busy} onClick={() => void controller.finish(true).then(() => { const saved = controller.snapshot().saved; if (saved) interview.setDraft(saved); refreshReadiness(); })}>确认写入</Button>
          <Button variant="secondary" disabled={!!state.pending || busy} onClick={() => void controller.finish(false)}>放弃</Button>
        </div>
      </div>}
    </div>
  </Card>;
}

function pendingFields(proposal: RecordModel, current: BusinessBlueprint): { id: string; name: string; policy: string }[] {
  try {
    const before = new Map(current.fields.map(field => [field.id, field]));
    return proposalDefinition(proposal).proposed.fields
      .filter(field => field.egress_policy && before.get(field.id)?.egress_policy === null)
      .map(field => ({ id: field.id, name: field.name, policy: field.egress_policy!.resource_id }));
  } catch { return []; }
}
