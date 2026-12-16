import { useEffect, useMemo, useRef, useState } from 'react';
import { access } from '../data/access';
import type { BusinessVersion } from '../data/business-modeling-contract';
import {
  BusinessTestPublicationClient, businessPublicationError, publicationMapping, type BusinessTestCandidate,
} from '../data/business-test-publication';
import { DataError, HttpResponseError } from '../data/contracts';
import {
  ROW_STATUS_TEXT, recoveryHint, dataRecord, generateTestData, markPublished, planCapabilities, policyReferencesOf, rowNeedsChoice, runPublishAll, summarizePlan, testFieldIds,
  type CapabilityPlanRow, type PublishAllDeps, type RowState, type TestDatum,
} from '../data/publish-all';
import { BusinessPolicyRepository } from '../data/business-policy-api';
import { platform } from '../data/service';
import { runtimeClient } from '../data/runtime-client';
import type { RuntimeValue } from '../data/workflow-runtime-contract';
import { Alert, Button, Checkbox, Card, Input, Select, Skeleton, Table } from '../ui/components';
import { Link } from '../ui/router';
import { actionLabels } from './RuntimeInteraction';
import { buildTestRuntimeDriver, pollCommand } from '../data/test-runtime-driver';
import { buildCoverage } from '../data/publish-coverage';
import { randomId } from '../data/webcrypto';

export function publishError(reason: unknown): string {
  if (reason instanceof HttpResponseError || reason instanceof DataError) return businessPublicationError(reason);
  return reason instanceof Error && reason.message ? reason.message : businessPublicationError(reason);
}

export interface PublishAllContext {
  version: BusinessVersion; ownerId: string; client: BusinessTestPublicationClient; data: TestDatum[]; wait?: number;
}

/** Real clients behind the pure orchestrator. Every write is one explicit step of the confirmed plan. */
export function buildPublishAllDeps(context: PublishAllContext, onRow: (id: string, state: RowState) => void): PublishAllDeps {
  const { version, ownerId, client } = context, wait = context.wait ?? 1000;
  const candidates = new Map<string, BusinessTestCandidate>();
  const values = dataRecord(context.data);
  const driver = buildTestRuntimeDriver({ version, ownerId, values, wait });
  const coverage = buildCoverage(version.blueprint);
  const { pick, testFiles, taskBody } = driver;
  const candidateOf = (id: string) => { const value = candidates.get(id); if (!value) throw new Error('候选已失效，请重试。'); return value; };
  return {
    newKey: () => 'publish-all-' + randomId(),
    onRow,
    format: publishError,
    ensureDeployment: () => driver.ensureDeployment(),
    async prepare(row) {
      const mapping = publicationMapping(version, row.capabilityId, row.operation!, row.nodeId ?? '', row.taskAction ?? '');
      const candidate = await client.prepare(version, mapping);
      candidates.set(candidate.id, candidate);
      return { id: candidate.id };
    },
    async publish(candidate) { await client.publish(candidateOf(candidate.id), true); },
    async queryTest(candidate, instanceId) {
      const evidence = await client.query(candidateOf(candidate.id), ownerId, instanceId);
      if (evidence.state !== 'passed') throw new Error('查询测试未通过。');
    },
    async enterpriseTest(candidate, row) {
      const declaration = version.blueprint.capabilities.find(item => item.id === row.capabilityId);
      const write = row.operation === 'enterprise_action', values = pick(declaration?.input_fields ?? []);
      const evidence = write ? await client.enterpriseAction(candidateOf(candidate.id), ownerId, values) : await client.enterpriseQuery(candidateOf(candidate.id), ownerId, values);
      if (evidence.state !== 'passed') throw new Error(write ? '外部写入测试未通过。' : '外部查询测试未通过。');
    },
    async startTest(candidate, deploymentId, key) {
      const item = candidateOf(candidate.id);
      const intent = await client.action(item, ownerId, { kind: 'start', deployment_id: deploymentId, idempotency_key: key, confirmed: true, fields: pick(item.declaration.input_fields) }).submit();
      const receipt = await pollCommand(() => client.receipt(intent, item), 90, wait);
      const evidence = await client.evidence(intent, item);
      if (evidence.state !== 'passed') throw new Error('操作测试未通过。');
      return { instanceId: receipt.target_id };
    },
    async taskTest(candidate, current, action, key, targetUserId) {
      const item = candidateOf(candidate.id);
      const ids = item.declaration.input_fields.filter(id => current.editableFieldIds.includes(id));
      const intent = await client.action(item, ownerId, { kind: 'task_action', task_id: current.task.id, ...taskBody(current, action, key, { ...pick(ids), ...(await testFiles(current, action, ids)) }, targetUserId ?? null) }).submit();
      await pollCommand(() => client.receipt(intent, item), 90, wait);
      const evidence = await client.evidence(intent, item);
      if (evidence.state !== 'passed') throw new Error('操作测试未通过。');
    },
    plainStart: (deploymentId, key) => driver.plainStart(deploymentId, key),
    plainTask: (current, action, key) => driver.plainTask(current, action, key),
    openTask: instanceId => driver.openTask(instanceId),
    explainStuck: current => driver.explainStuck(current),
    pathTo: nodeId => coverage.pathTo(nodeId),
  };
}

export function PublishAllCapabilities({ businessId, versionId }: { businessId: string; versionId: string }) {
  const [version, setVersion] = useState<BusinessVersion>();
  const [ownerId, setOwnerId] = useState('');
  const [rows, setRows] = useState<CapabilityPlanRow[]>([]);
  const [deployed, setDeployed] = useState<boolean>();
  const [data, setData] = useState<TestDatum[]>([]);
  const [states, setStates] = useState<Record<string, RowState>>({});
  const [confirmed, setConfirmed] = useState(false);
  const [running, setRunning] = useState(false);
  const [loadError, setLoadError] = useState('');
  const [notice, setNotice] = useState('');
  const [reload, setReload] = useState(0);
  const mounted = useRef(true);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);

  useEffect(() => {
    let live = true;
    (async () => {
      try {
        const [versions, session] = await Promise.all([platform.http.businesses.versions(businessId), access.session()]);
        const found = versions.find(item => item.id === versionId);
        if (!found) throw new Error('没有找到这个已冻结版本。');
        const client = new BusinessTestPublicationClient(platform.http);
        const policies = new BusinessPolicyRepository(platform.http, businessId);
        const [items, deployments, requirements] = await Promise.all([client.list(found), runtimeClient.deployments(businessId), Promise.all(policyReferencesOf(found).map(ref =>
          policies.detail(ref.policyId, ref.version).then(detail => [ref.capabilityId, detail.selected.definition] as const, () => undefined)))]);
        const resolved = new Map(requirements.filter(item => item !== undefined));
        const plan = markPublished(planCapabilities(found, resolved), items.map(item => ({ capabilityId: item.candidate.mapping.capability_id, mapping: item.candidate.mapping })));
        const ids = testFieldIds(found, plan);
        if (!live || !mounted.current) return;
        setVersion(found); setOwnerId(session.subject_id); setRows(plan);
        setDeployed(deployments.some(item => item.version_id === found.id && item.ready));
        setData(generateTestData(found, ids)); setLoadError('');
        setStates(Object.fromEntries(plan.filter(row => row.published).map(row => [row.capabilityId, { status: 'published' as const }])));
      } catch (reason) { if (live && mounted.current) setLoadError(publishError(reason)); }
    })();
    return () => { live = false; };
  }, [businessId, versionId, reload]);

  const summary = useMemo(() => version ? summarizePlan(version, rows) : undefined, [version, rows]);
  if (loadError) return <Card title="一键发布全部能力"><Alert tone="red">{loadError}</Alert><Button variant="secondary" onClick={() => setReload(value => value + 1)}>重新读取</Button></Card>;
  if (!version || !summary) return <Card title="一键发布全部能力"><Skeleton /></Card>;

  const needsChoice = rows.some(rowNeedsChoice);
  const publishedCount = rows.filter(row => states[row.capabilityId]?.status === 'published' || row.published).length;
  const failedIds = rows.filter(row => ['failed', 'dependent'].includes(states[row.capabilityId]?.status ?? '')).map(row => row.capabilityId);
  const nodeName = (id: string | null) => version.blueprint.workflow?.nodes.find(node => node.id === id)?.name ?? '';
  const canRun = !running && confirmed && !needsChoice && summary.runnable > 0;

  const mappingText = (row: CapabilityPlanRow) => {
    if (row.blocked) return '—';
    if (row.operation === 'start') return '发起业务';
    if (row.operation === 'instance') return '查询主测试实例';
    if (row.operation === 'task_action') return row.nodeId ? '「' + nodeName(row.nodeId) + '」' + actionLabels[row.taskAction!] + (row.decidedBy ? '（' + row.decidedBy + '）' : '') : '请选择步骤';
    return '—';
  };
  const choose = (row: CapabilityPlanRow, nodeId: string) => setRows(current => current.map(item => item.capabilityId === row.capabilityId ? { ...item, nodeId: nodeId || null, decidedBy: null } : item));
  const run = async (only?: ReadonlySet<string>) => {
    if (running) return;
    setRunning(true); setNotice('');
    const effective = rows.map(row => ({ ...row, published: row.published || states[row.capabilityId]?.status === 'published' }));
    try {
      const deps = buildPublishAllDeps({ version, ownerId, client: new BusinessTestPublicationClient(platform.http), data }, (id, state) => { if (mounted.current && (!only || only.has(id))) setStates(current => ({ ...current, [id]: state })); });
      await runPublishAll(deps, effective, only);
    } catch (reason) { if (mounted.current) setNotice(publishError(reason)); }
    finally { if (mounted.current) setRunning(false); }
  };
  const setValue = (datum: TestDatum, raw: string) => setData(current => current.map(item => {
    if (item.fieldId !== datum.fieldId) return item;
    const field = version.blueprint.fields.find(entry => entry.id === item.fieldId);
    const value: RuntimeValue = field && (field.field_type === 'integer' || field.field_type === 'decimal') ? (raw === '' ? null : Number(raw)) : field?.field_type === 'boolean' ? raw === 'true' : raw;
    return { ...item, value };
  }));

  return <Card title="一键发布全部能力">
    <p className="muted">按已冻结版本逐项准备、真实测试并发布能力；沿用既有发布规则，不跳过任何测试。</p>
    {notice && <Alert tone="red">{notice}</Alert>}

    <h4>能力与执行映射</h4>
    <Table caption="能力与执行映射" rows={rows} rowKey={row => row.capabilityId} columns={[
      { key: 'name', title: '能力', render: row => row.name },
      { key: 'kind', title: '类型', render: row => row.kind === 'Query' ? '查询' : '操作' },
      { key: 'mapping', title: '执行映射', render: row => rowNeedsChoice(row) && !running
        ? <Select aria-label={row.name + '对应步骤'} value={row.nodeId ?? ''} onChange={event => choose(row, event.target.value)}><option value="">请选择人工步骤</option>{row.candidates.map(item => <option key={item.nodeId} value={item.nodeId}>{item.name}</option>)}</Select>
        : mappingText(row) },
      { key: 'state', title: '状态', render: row => {
        const state = states[row.capabilityId];
        if (state) { const hint = ['failed', 'dependent'].includes(state.status) ? recoveryHint(state.reason) : ''; return <span>{ROW_STATUS_TEXT[state.status]}{state.reason ? '：' + state.reason : ''}{hint && <span className="muted"> {hint}</span>}</span>; }
        if (row.published) return <span>已发布</span>;
        return row.blocked ? <span className="business-wizard-error">无法自动发布：{row.blocked}</span> : <span className="muted">待执行</span>;
      } },
      { key: 'retest', title: '操作', render: row => failedIds.includes(row.capabilityId) ? <Button variant="secondary" disabled={running || !confirmed} onClick={() => void run(new Set([row.capabilityId]))}>重新测试</Button> : null },
    ]} />
    {needsChoice && <Alert tone="amber">部分操作无法唯一确定对应的人工步骤，请先在上表选择。</Alert>}

    <h4>部署与角色</h4>
    <p>{deployed ? '已有此版本的测试部署。' : '将自动创建此版本的测试部署。'}</p>
    <p className="muted">测试流程由你（管理员或业务所有者）直接办理各步骤，无需分配业务角色；每次办理都会记入审计。</p>

    {data.length > 0 && <><h4>测试数据</h4><p className="muted">以下均为测试数据，将写入平台；可修改。</p>
      <Table caption="测试数据" rows={data} rowKey={item => item.fieldId} columns={[
        { key: 'label', title: '字段', render: item => item.label },
        { key: 'value', title: '测试数据', render: item => item.skipped ? <span className="muted">{item.skipped}</span> : <Input aria-label={item.label + '测试数据'} value={String(item.value ?? '')} disabled={running} onChange={event => setValue(item, event.target.value)} /> },
      ]} /></>}

    <h4>执行计划</h4>
    <p>主流程 {summary.main} 条（通过路径）+ 独立实例 {summary.rejectInstances} 条（驳回、退回、撤回、取消、转交、委派、加签各用一条测试实例），共 {summary.runnable} 项能力待发布；主流程没有走到的步骤动作，会各自再创建一条沿路径走到该步骤的测试实例，实例数不超过这些能力的数量{summary.skipped ? '，另有 ' + summary.skipped + ' 项已发布或无法自动发布' : ''}。</p>
    <Alert tone="amber">测试流程、待办和填写的数据会保留在平台中，目前无法删除。</Alert>
    <Checkbox label="我确认按以上计划执行测试并发布这些能力" checked={confirmed} disabled={running} onChange={event => setConfirmed(event.target.checked)} />
    <div className="actions spaced">
      <Button busy={running} disabled={!canRun} onClick={() => void run()}>开始一键发布</Button>
      {failedIds.length > 0 && <Button variant="secondary" disabled={running || !confirmed} onClick={() => void run(new Set(failedIds))}>重新测试未通过的能力</Button>}
      {publishedCount > 0 && <Link href="/agents">前往装配智能体</Link>}
    </div>
  </Card>;
}
