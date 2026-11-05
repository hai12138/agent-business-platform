import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from 'react';
import { accessToken, type PolicyInput, type RolePolicies } from '../data/access';
import { adminAction, adminEffect, adminEnvironment, adminResource, adminScope } from '../data/admin-display';
import { businessPolicyAdditionInput, businessPolicyChoices, businessRolePolicies, BusinessPolicyConflict, type BusinessPolicyReview, type BusinessPolicySubmission } from '../data/business-role-policy';
import { type RecordModel } from '../data/contracts';
import { useAccessGrant } from '../ui/access';
import { Alert, Button, Card, Checkbox, Field, Input, Modal, Select, Skeleton, Table } from '../ui/components';
import { useRuntimeRead } from './RuntimeInteraction';

const resourceLabel = (resource: string) => ({ enterprise_capability: '企业能力', capability_invocation: '能力调用', business_capability: '业务能力', business_resource: '业务实例', human_task: '人工任务', plugin_runtime: '自动化执行', notification_intent: '站内通知' }[resource] ?? adminResource(resource));
const actionLabel = (action: string) => ({ query: '查询', action: '操作', subscribe: '订阅', receive_event: '接收回调', compensate: '补偿', execute: '执行', claim: '认领', submit: '提交', complete: '完成', transfer: '转交', activate: '启用', suspend: '暂停', resume: '恢复', reconcile: '核对执行结果' }[action] ?? adminAction(action));

function PolicyTable({ rules, caption, retained }: { rules: PolicyInput[]; caption: string; retained?: number }) {
  return <Table caption={caption} rows={rules.map((rule, index) => ({ ...rule, index }))} rowKey={row => String(row.index)} columns={[
    { key: 'action', title: '资源 / 动作', render: row => resourceLabel(row.resource_type) + ' / ' + actionLabel(row.action) },
    { key: 'effect', title: '效果', render: row => adminEffect(row.effect) },
    { key: 'scope', title: '环境 / 范围', render: row => adminEnvironment(row.environment) + ' / ' + adminScope(row.scope) },
    { key: 'business', title: '业务 / 版本', render: row => <span style={{ overflowWrap: 'anywhere' }}>{row.business_id} / {row.business_version_id}</span> },
    { key: 'ids', title: '精确资源', render: row => <span style={{ overflowWrap: 'anywhere' }}>{row.resource_ids.join(' · ') || '无附加 ID'}</span> },
    ...(retained === undefined ? [] : [{ key: 'outcome', title: '逐项结果', render: (row: PolicyInput & { index: number }) => row.index < retained ? '已保留' : '已追加' }]),
  ]}/>;
}

/** The complete Business policy set stays readable in the role detail, including readonly roles. */
export function BusinessRolePolicySection({ role }: { role: RecordModel }) {
  const [open, setOpen] = useState(false);
  const read = useCallback(() => businessRolePolicies.load(role), [role]);
  const state = useRuntimeRead(read);
  const allowed = useAccessGrant({ resource_type: 'permission_policy', action: 'update', resource_id: role.id });
  const pending = role.source === 'api' && role.module === 'business-roles' ? businessRolePolicies.operation(role) : undefined;
  return <section className="stack" aria-label="业务权限策略"><h3>业务权限策略</h3>
    {state.loading ? <Skeleton/> : state.error ? <Alert tone="amber">{state.error}</Alert> : state.data ? <>
      <p>策略版本 {state.data.snapshot.policy_version} · {state.data.snapshot.policies.length} 条；明确拒绝优先。</p>
      <PolicyTable caption="当前业务角色策略" rules={state.data.snapshot.policies}/>
      {!allowed && <Alert>当前仅可读取策略；编辑需要此角色的权限策略更新许可。</Alert>}
      {allowed && !pending && <Button variant="secondary" onClick={() => setOpen(true)}>编辑业务权限</Button>}
    </> : null}
    {pending && <Button variant="secondary" onClick={() => setOpen(true)}>查看原保存请求</Button>}
    <Button variant="secondary" disabled={state.loading} onClick={state.reload}>刷新业务权限策略</Button>
    {open && <BusinessRoleCapabilityGrant role={role} onClose={() => setOpen(false)} onSaved={state.reload}/>}
  </section>;
}

/** An explicit addition retains every existing rule and its exact public write fields. */
export function BusinessRoleCapabilityGrant({ role, onClose, onSaved }: { role: RecordModel; onClose: () => void; onSaved?: () => void }) {
  const generation = useSyncExternalStore(accessToken.subscribe, accessToken.sessionSnapshot, accessToken.sessionSnapshot);
  useSyncExternalStore(accessToken.subscribe, accessToken.availabilitySnapshot, accessToken.availabilitySnapshot);
  const identity = useRef({ generation, roleId: role.id });
  const mounted = useRef(true), running = useRef(false), sequence = useRef(0);
  const [review, setReview] = useState<BusinessPolicyReview>();
  const [latest, setLatest] = useState<BusinessPolicyReview | null>();
  const [operation, setOperation] = useState<BusinessPolicySubmission>();
  const [receipt, setReceipt] = useState<RolePolicies>();
  const [resourceType, setResourceType] = useState('');
  const [action, setAction] = useState('');
  const [scope, setScope] = useState('');
  const [businessId, setBusinessId] = useState('');
  const [versionId, setVersionId] = useState('');
  const [resourceId, setResourceId] = useState('');
  const [proposed, setProposed] = useState<PolicyInput[]>();
  const [confirmed, setConfirmed] = useState(false);
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const allowed = useAccessGrant({ resource_type: 'permission_policy', action: 'update', resource_id: role.id });
  const owns = () => mounted.current && identity.current.generation === accessToken.sessionSnapshot() && identity.current.roleId === role.id;
  const available = () => owns() && accessToken.checkAvailability() && !!accessToken.read();
  const paused = generation !== identity.current.generation || role.id !== identity.current.roleId || !accessToken.isAvailable();
  const locked = !!operation || latest !== undefined;
  useEffect(() => {
    mounted.current = true;
    const request = ++sequence.current;
    function restore(value: BusinessPolicySubmission) {
      setOperation(value); setProposed(value.restored ? undefined : value.proposed); setReview(value.restored ? undefined : value.base); setReceipt(value.receipt);
      setNotice(value.phase === 'saved' ? '原保存请求已核实。' : '保存结果待核实；只能读取原请求的结果。');
    }
    const previous = businessRolePolicies.operation(role, identity.current.generation);
    if (previous) restore(previous);
    void businessRolePolicies.load(role, identity.current.generation).then(value => {
      if (!owns() || request !== sequence.current) return;
      const pending = businessRolePolicies.operation(role, identity.current.generation);
      if (pending) restore(pending); else setReview(value);
    }).catch(error => {
      if (!owns() || request !== sequence.current) return;
      const pending = businessRolePolicies.operation(role, identity.current.generation);
      if (pending) restore(pending);
      setNotice(String(error));
    }).finally(() => { if (owns() && request === sequence.current) setLoading(false); });
    return () => { mounted.current = false; sequence.current++; };
  // The parent keys this editor by role and identity. Directory refresh must not replace its base.
  }, [role.id]);
  function edit(change: () => void) {
    if (running.current || locked || !available()) return;
    change(); setProposed(undefined); setConfirmed(false); setNotice('');
  }
  function addition(): PolicyInput {
    return businessPolicyAdditionInput(resourceType, action, scope, businessId, versionId, resourceId, review?.catalog ?? []);
  }
  function preview() {
    if (!review || running.current || locked || !available()) return;
    try { setProposed(businessRolePolicies.propose(review, addition())); setConfirmed(false); setNotice(''); }
    catch (error) { setNotice(String(error)); }
  }
  async function save() {
    if (!review || !proposed || !confirmed || !allowed || locked || running.current || !available()) return;
    running.current = true; setBusy(true); setNotice('');
    try {
      const saved = await businessRolePolicies.save(role, review, addition(), available);
      if (!owns()) return;
      setReceipt(saved); setOperation(businessRolePolicies.operation(role)); setNotice('业务权限已保存 · 策略版本 ' + saved.policy_version + '。'); onSaved?.();
    } catch (error) {
      if (!owns()) return;
      setNotice(String(error)); setConfirmed(false);
      if (error instanceof BusinessPolicyConflict) setLatest(error.latest);
      setOperation(businessRolePolicies.operation(role, identity.current.generation));
    } finally { running.current = false; if (owns()) setBusy(false); }
  }
  async function readLatest() {
    if (running.current || !available()) return;
    running.current = true; setBusy(true);
    try {
      if (operation) {
        const saved = await businessRolePolicies.recover(role, operation);
        if (!owns()) return;
        if (saved) { setReceipt(saved); setNotice('原保存请求已核实 · 策略版本 ' + saved.policy_version); onSaved?.(); }
        else setNotice('保存结果待核实：当前集合未能证明原请求的精确下一版本，仍不能重试写入。');
      } else {
        const value = await businessRolePolicies.load(role, identity.current.generation);
        if (owns()) { if (review) setLatest(value); else setReview(value); setNotice('已读取当前策略，请核对后明确选择基线。'); }
      }
    } catch (error) { if (owns()) setNotice(String(error)); }
    finally { running.current = false; if (owns()) { setBusy(false); setLoading(false); } }
  }
  async function addAnother() {
    if (running.current || !receipt || !available()) return;
    running.current = true; setBusy(true);
    try {
      const value = await businessRolePolicies.load(role, identity.current.generation);
      if (!available()) return;
      businessRolePolicies.acknowledge(role);
      setReview(value); setReceipt(undefined); setOperation(undefined); setProposed(undefined); setConfirmed(false);
      setResourceType(''); setAction(''); setScope(''); setBusinessId(''); setVersionId(''); setResourceId(''); setNotice('');
    } catch (error) { if (owns()) setNotice(String(error)); }
    finally { running.current = false; if (owns()) setBusy(false); }
  }
  const choices = businessPolicyChoices(review?.catalog ?? []);
  const resources = [...new Set(choices.map(choice => choice.resourceType))];
  const actions = choices.filter(choice => choice.resourceType === resourceType);
  const scopes = actions.find(choice => choice.action === action)?.scopes ?? [];
  const exactLabel = resourceType === 'enterprise_capability' ? '企业能力版本资源 ID' : resourceType === 'capability_invocation' ? '能力调用 ID' : resourceType === 'business_capability' ? '业务能力 ID' : resourceType === 'human_task' ? '人工任务 ID' : resourceType === 'plugin_runtime' ? '工作流部署 ID' : resourceType === 'notification_intent' ? '通知 ID' : '业务实例 ID';
  const close = () => { if (!running.current) onClose(); };
  if (generation !== identity.current.generation || role.id !== identity.current.roleId) {
    return <Modal open title="业务权限" onClose={onClose}><Alert>登录身份或角色已改变，原有输入和结果已隔离。请关闭后重新读取。</Alert></Modal>;
  }
  return <Modal open title="业务权限" width={1000} dismissible={!busy} onClose={close} footer={<Button variant="secondary" disabled={busy} onClick={close}>关闭</Button>}>
    <div className="stack">
      <p>{role.name} · {role.id}</p>
      <Alert>追加一条指定业务版本的 测试环境许可，保留已有规则与明确拒绝；不分配成员。</Alert>
      {notice && <Alert tone={receipt ? 'green' : 'amber'}>{notice}</Alert>}
      {paused && <Alert tone="amber">会话暂不可用或身份已改变；保存已停止，普通输入保留在本页。</Alert>}
      {operation?.restored && <Alert>已从本地待核实记录恢复原请求，基线版本 {operation.base.snapshot.policy_version}。未保存原规则正文与普通草稿；只有原精确下一版本和完整规则摘要均匹配，才会确认成功。</Alert>}
      {loading ? <Skeleton/> : review && <>
        <h3>原始策略 · 版本 {review.snapshot.policy_version}</h3>
        <PolicyTable caption="原始业务角色策略" rules={review.snapshot.policies}/>
        <fieldset className="form-layout" disabled={!allowed || busy || paused || locked}>
          <Field label="资源类型" required><Select value={resourceType} onChange={event => edit(() => { setResourceType(event.target.value); setAction(''); setScope(''); setResourceId(''); })}><option value="">请选择资源类型</option>{resources.map(resource => <option key={resource} value={resource}>{resourceLabel(resource)}</option>)}</Select></Field>
          <Field label="动作" required><Select value={action} disabled={!resourceType} onChange={event => edit(() => { setAction(event.target.value); setScope(''); setResourceId(''); })}><option value="">请选择业务动作</option>{actions.map(choice => <option key={choice.action} value={choice.action}>{actionLabel(choice.action)}</option>)}</Select></Field>
          <Field label="数据范围" required><Select value={scope} disabled={!action} onChange={event => edit(() => { setScope(event.target.value); setResourceId(''); })}><option value="">请选择数据范围</option>{scopes.map(value => <option key={value} value={value}>{adminScope(value)}</option>)}</Select></Field>

          <Field label="业务 ID" required><Input value={businessId} onChange={event => edit(() => setBusinessId(event.target.value))}/></Field>
          <Field label="业务版本 ID" required><Input value={versionId} onChange={event => edit(() => setVersionId(event.target.value))}/></Field>
          {scope === 'explicit_resources' && <Field label={exactLabel} required><Input value={resourceId} onChange={event => edit(() => setResourceId(event.target.value))}/></Field>}
          {scope === 'all' && <Alert>仅限所填业务与版本，仍须满足任务办理条件。</Alert>}
          {scope === 'self_owned' && <Alert>仅限当前主体拥有的资源，仍须满足任务办理条件。</Alert>}
          <Button variant="secondary" onClick={preview}>预览权限变更</Button>
        </fieldset>
        {proposed && <Card title="完整保存预览"><PolicyTable caption="待保存业务角色策略" rules={proposed}/><Checkbox label="已核对角色、精确业务版本和完整规则" checked={confirmed} disabled={busy || paused || locked || !allowed} onChange={event => setConfirmed(event.target.checked)}/><Button disabled={!confirmed || locked || paused || !allowed} busy={busy} onClick={() => void save()}>保存业务权限</Button></Card>}
        {latest !== undefined && <Card title="并发冲突 · 最新策略">{latest ? <><p>当前版本 {latest.snapshot.policy_version}；上方原始策略和新增输入保持不变。</p><PolicyTable caption="最新业务角色策略" rules={latest.snapshot.policies}/><Button variant="secondary" disabled={busy || paused} onClick={() => { setReview(latest); setLatest(undefined); setProposed(undefined); setConfirmed(false); setNotice('已采用最新策略作为基线；请重新预览并确认新增草稿。'); }}>采用最新策略并保留新增草稿</Button></> : <Alert tone="amber">当前策略读取未获准或未完成；原始草稿保留，暂不能提交。</Alert>}</Card>}
        {receipt && operation && <Card title={'保存结果 · 策略版本 ' + receipt.policy_version}><PolicyTable caption="业务权限逐项保存结果" rules={operation.proposed} retained={operation.base.snapshot.policies.length}/><Button variant="secondary" disabled={busy || paused || !allowed} onClick={() => void addAnother()}>继续添加业务权限</Button></Card>}
      </>}
      {receipt && operation?.restored && <Card title={'原请求已核实 · 策略版本 ' + receipt.policy_version}><PolicyTable caption="已核实的完整策略" rules={receipt.policies}/><Button variant="secondary" disabled={busy || paused || !allowed} onClick={() => void addAnother()}>继续添加业务权限</Button></Card>}
      {!receipt && <Button variant="secondary" disabled={busy || paused} onClick={() => void readLatest()}>{operation ? '核实保存结果' : '读取最新策略'}</Button>}
    </div>
  </Modal>;
}
