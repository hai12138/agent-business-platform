import { useEffect, useRef, useState, useSyncExternalStore } from 'react';
import { adminAction, adminEffect, adminEnvironment, adminError, adminResource } from '../data/admin-display';
import { accessToken, type DataScope, type PolicyInput, type RolePolicies } from '../data/access';
import type { RecordModel } from '../data/contracts';
import { roleDisplay } from '../data/role-display';
import { rolePolicyEditor, RolePolicyConflict, validateRolePolicyInputs, type RolePolicyReview } from '../data/role-policy-editor';
import { useAccessGrant } from '../ui/access';
import { Alert, Button, Card, Checkbox, Empty, Field, Input, Modal, Select, Skeleton, Table, Textarea } from '../ui/components';

const scopes: { value: DataScope; label: string }[] = [
  { value: 'self_owned', label: '当前主体所有' },
  { value: 'explicit_resources', label: '精确资源 ID' },
  { value: 'organization', label: '有效成员所属组织' },
  { value: 'organization_unit', label: '直接成员部门' },
  { value: 'organization_subtree', label: '成员部门及有效子树' },
  { value: 'all', label: '当前策略边界内全部' },
];
type Draft = PolicyInput & { key: number; resourceText: string };
function draft(rule: PolicyInput, key: number): Draft { return { ...rule, resource_ids: [...rule.resource_ids], key, resourceText: rule.resource_ids.join('\n') }; }
function inputs(rows: Draft[]): PolicyInput[] {
  return rows.map(row => ({ action: row.action, resource_type: row.resource_type, effect: row.effect, scope: row.scope, environment: row.environment,
    resource_ids: row.resourceText.split(/[\s,，]+/).filter(Boolean), business_id: row.business_id, business_version_id: row.business_version_id }));
}
function PolicyTable({ rules, caption }: { rules: PolicyInput[]; caption: string }) {
  return <Table caption={caption} rows={rules.map((rule, index) => ({ ...rule, index }))} rowKey={row => String(row.index)} columns={[
    { key: 'action', title: '资源 / 动作', render: row => adminResource(row.resource_type) + ' / ' + adminAction(row.action) },
    { key: 'effect', title: '效果', render: row => adminEffect(row.effect) },
    { key: 'environment', title: '环境', render: row => adminEnvironment(row.environment) },
    { key: 'scope', title: '数据范围', render: row => scopes.find(scope => scope.value === row.scope)?.label ?? row.scope },
    { key: 'resources', title: '精确资源', render: row => row.resource_ids.join(' · ') || '无附加 ID' },
  ]}/>;
}

/** Complete platform policy sets use the existing atomic, versioned command boundary. */
export function GranularRolePolicyEditor({ role, onClose, onSaved }: { role: RecordModel; onClose: () => void; onSaved: (receipt: RolePolicies) => void }) {
  const generation = useSyncExternalStore(accessToken.subscribe, accessToken.sessionSnapshot, accessToken.sessionSnapshot);
  const initialGeneration = useRef(generation);
  const mounted = useRef(true);
  const saving = useRef(false);
  const sequence = useRef(0);
  const nextKey = useRef(0);
  const errorFocus = useRef<HTMLDivElement>(null);
  const [review, setReview] = useState<RolePolicyReview | null>(null);
  const [rows, setRows] = useState<Draft[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [errorRevision, setErrorRevision] = useState(0);
  const [proposed, setProposed] = useState<PolicyInput[] | null>(null);
  const [confirmed, setConfirmed] = useState(false);
  const [latest, setLatest] = useState<RolePolicyReview | null>(null);
  const [blocked, setBlocked] = useState(false);
  const [discard, setDiscard] = useState(false);
  const allowed = useAccessGrant({ resource_type: 'permission_policy', action: 'update', resource_id: role.id });
  const sessionCurrent = generation === initialGeneration.current;
  const current = () => mounted.current && initialGeneration.current === accessToken.sessionSnapshot();
  function showError(reason: unknown) { setError(String(reason)); setErrorRevision(value => value + 1); }
  useEffect(() => { errorFocus.current?.focus(); errorFocus.current?.scrollIntoView({ block: 'nearest' }); }, [errorRevision]);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);
  useEffect(() => {
    let active = true;
    void rolePolicyEditor.load(role).then(value => {
      if (!active || !current()) return;
      setReview(value); setRows(value.snapshot.policies.map(rule => draft(rule, nextKey.current++))); setLoading(false);
    }).catch(reason => { if (active && current()) { showError(reason); setLoading(false); } });
    return () => { active = false; };
  // A directory refresh may replace the same role object. It must not replace a reviewed
  // base while retaining the user's confirmed proposal; only explicit reload discards a draft.
  }, [role.id]);
  function change(key: number, patch: Partial<Draft>) {
    if (saving.current) return;
    setRows(previous => previous.map(row => row.key === key ? { ...row, ...patch } : row)); setProposed(null); setConfirmed(false);
  }
  async function reload() {
    if (!discard || saving.current) return;
    const request = ++sequence.current; setLoading(true); setError('');
    try {
      const value = await rolePolicyEditor.load(role);
      if (!current() || request !== sequence.current) return;
      setReview(value); setRows(value.snapshot.policies.map(rule => draft(rule, nextKey.current++)));
      setProposed(null); setConfirmed(false); setLatest(null); setBlocked(false); setDiscard(false);
    } catch (reason) { if (current()) showError(reason); }
    finally { if (current()) setLoading(false); }
  }
  async function save() {
    if (!review || !proposed || !confirmed || saving.current || blocked || !current()) return;
    saving.current = true; setBusy(true); setError('');
    try {
      const receipt = await rolePolicyEditor.save(role, review, proposed, initialGeneration.current);
      if (current()) onSaved(receipt);
    } catch (reason) {
      if (!current()) return;
      showError(reason); setConfirmed(false); setBlocked(true);
      if (reason instanceof RolePolicyConflict) setLatest(reason.latest);
      // Failed or malformed write receipts can follow a committed PUT; never offer a blind retry.
    } finally { saving.current = false; if (current()) setBusy(false); }
  }
  return <Modal open title="精细编辑权限策略" width={1000} dismissible={!busy} onClose={onClose}>
    {!sessionCurrent ? <Alert tone="amber">登录身份已改变；原策略草稿已隔离，请关闭后重新读取。</Alert> : <div className="stack">
      <p>{roleDisplay(role).name} · {role.id} · 策略版本 {review?.snapshot.policy_version ?? '待读取'}</p>
      <Alert>逐条配置平台控制面权限。当前主体所有使用服务端所有者事实；组织成员身份不授予动作。允许与明确拒绝均完整保留，匹配的明确拒绝优先。保存不分配角色成员。</Alert>
      {error && <div ref={errorFocus} tabIndex={-1}><Alert tone="red">{adminError(error)}</Alert></div>}
      {loading ? <Skeleton/> : review ? <>
        {!allowed && <Alert tone="amber">当前会话未取得此角色的权限策略更新许可。</Alert>}
        <fieldset disabled={!allowed || busy || blocked} className="form-layout">
          <Checkbox label="模型菜单 · 当前及后续测试环境模型" checked={rows.some(row=>row.resource_type==='menu_models'&&row.action==='access'&&row.effect==='allow'&&row.environment==='TEST'&&row.scope==='all')} onChange={event=>{setRows(previous=>event.target.checked?[...previous,draft({resource_type:'menu_models',action:'access',effect:'allow',scope:'all',environment:'TEST',resource_ids:[],business_id:null,business_version_id:null},nextKey.current++)]:previous.filter(row=>!(row.resource_type==='menu_models'&&row.action==='access'&&row.effect==='allow'&&row.environment==='TEST'&&row.scope==='all')));setProposed(null);setConfirmed(false);}}/>
          <p>菜单授权覆盖模型配置和本人凭据的日常操作。保留其他规则与明确拒绝；不会授予实际调用的费用或外发准入。此角色现有成员都会受影响，请先核对成员并预览完整策略。</p>
          {rows.length === 0 && <Empty title="尚无策略" description="空角色不获得任何默认权限。添加的草稿须逐条预览确认后保存。"/>}
          {rows.map((row, index) => <Card key={row.key} title={'策略 ' + (index + 1)} actions={<Button variant="secondary" aria-label={'移除策略 ' + (index + 1)} onClick={() => { setRows(rows.filter(item => item.key !== row.key)); setProposed(null); setConfirmed(false); }}>移除</Button>}>
            <div className="form-layout">
              <Field label={'资源与动作 ' + (index + 1)} required><Select value={row.resource_type + '/' + row.action} onChange={event => { const [resource_type, action] = event.target.value.split('/'); change(row.key, { resource_type, action }); }}>
                <option value="/">请选择服务端动作目录中的精确操作</option>
                {!review.catalog.some(action => action.resource_type === row.resource_type && action.action === row.action) && row.action && <option value={row.resource_type + '/' + row.action}>{adminResource(row.resource_type)} / {adminAction(row.action)} · 目录中已不可用</option>}
                {review.catalog.map(action => <option key={action.resource_type + '/' + action.action} value={action.resource_type + '/' + action.action}>{adminResource(action.resource_type)} / {adminAction(action.action)}</option>)}
              </Select></Field>
              <div className="grid-2">
                <Field label={'效果 ' + (index + 1)}><Select value={row.effect} onChange={event => change(row.key, { effect: event.target.value as PolicyInput['effect'] })}><option value="allow">允许</option><option value="deny">明确拒绝</option></Select></Field>
                <Field label={'数据范围 ' + (index + 1)}><Select value={row.scope} onChange={event => change(row.key, { scope: event.target.value as DataScope })}>{scopes.map(scope => <option key={scope.value} value={scope.value}>{scope.label}</option>)}</Select></Field>
              </div>
              <Field label={'环境 ' + (index + 1)} required hint="精确匹配，区分大小写；测试环境使用 TEST，生产环境使用 PROD，默认环境使用 default，不自动合并。"><Input value={row.environment} maxLength={64} onChange={event => change(row.key, { environment: event.target.value })}/></Field>
              {(row.scope === 'explicit_resources' || row.resourceText) && <Field label={'精确资源 ID ' + (index + 1)} required={row.scope === 'explicit_resources'} hint="每行一个稳定平台 UUID；也可用逗号分隔。其他范围必须明确清空这些 ID。"><Textarea value={row.resourceText} onChange={event => change(row.key, { resourceText: event.target.value })}/></Field>}
            </div>
          </Card>)}
          <Button variant="secondary" onClick={() => { setRows([...rows, draft({ action: '', resource_type: '', effect: 'allow', scope: 'self_owned', environment: '', resource_ids: [], business_id: null, business_version_id: null }, nextKey.current++)]); setProposed(null); setConfirmed(false); }}>添加策略</Button>
          <Button variant="secondary" onClick={() => { try { setProposed(validateRolePolicyInputs(inputs(rows), review.catalog)); setConfirmed(false); setError(''); } catch (reason) { showError(reason); setProposed(null); setConfirmed(false); } }}>预览精确变更</Button>
        </fieldset>
        {proposed && <Card title="精确变更预览">
          <div className="stack"><h3>保存前 · {review.snapshot.policies.length} 条</h3><PolicyTable caption="保存前策略" rules={review.snapshot.policies}/>
            <h3>保存后 · {proposed.length} 条</h3><PolicyTable caption="保存后策略" rules={proposed}/>
            <Alert tone="amber">保存会原子替换此角色的完整策略集。移除明确拒绝或扩大范围可能增加权限；空列表会移除当前全部策略。历史、审计与最后管理员保护由服务端保留。</Alert>
            <Checkbox label="已逐条确认资源、动作、效果、环境与数据范围" checked={confirmed} disabled={busy || blocked || !allowed} onChange={event => setConfirmed(event.target.checked)}/>
            <Button disabled={!confirmed || !allowed || blocked} busy={busy} onClick={() => void save()}>保存精确策略</Button>
          </div>
        </Card>}
        {latest && <Card title={'服务端当前策略 · 版本 ' + latest.snapshot.policy_version}><PolicyTable caption="服务端当前策略" rules={latest.snapshot.policies}/></Card>}
        {blocked && <Alert tone="amber">草稿仍保留供比较，尚未自动合并或重试。请求失败可能涉及并发修改、最后管理员保护或结果不明；请先重新读取当前事实。</Alert>}
      </> : <Alert tone="amber">策略尚未成功读取，不能提交。</Alert>}
      {!loading && <><Checkbox label="放弃当前草稿并重新读取策略" checked={discard} disabled={busy} onChange={event => setDiscard(event.target.checked)}/><Button variant="secondary" disabled={!discard || busy} onClick={() => void reload()}>重新读取策略</Button></>}
    </div>}
  </Modal>;
}
