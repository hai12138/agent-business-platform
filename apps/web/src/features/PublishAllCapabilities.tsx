import { useEffect, useMemo, useRef, useState } from 'react';
import { access } from '../data/access';
import type { BusinessVersion } from '../data/business-modeling-contract';
import {
  BusinessTestPublicationClient, businessPublicationError, publicationMapping, type BusinessTestCandidate,
} from '../data/business-test-publication';
import { AttachmentClient } from '../data/attachments';
import { accessToken } from '../data/access';
import { ContentClient } from '../data/content';
import { DataError, HttpResponseError } from '../data/contracts';
import {
  ROW_STATUS_TEXT, TEST_FILE_CONTENT, dataRecord, testFileName, testFilePurpose, interventionReason, generateTestData, markPublished, planCapabilities, rowNeedsChoice, rowRunnable, runPublishAll, summarizePlan,
  type CapabilityPlanRow, type PublishAllDeps, type RowState, type TaskView, type TestDatum,
} from '../data/publish-all';
import { platform } from '../data/service';
import { runtimeClient } from '../data/runtime-client';
import type { RuntimeActionName, RuntimeValue } from '../data/workflow-runtime-contract';
import { Alert, Button, Checkbox, Card, Input, Select, Skeleton, Table } from '../ui/components';
import { Link } from '../ui/router';
import { actionLabels } from './RuntimeInteraction';

const sleep = (ms: number) => new Promise<void>(resolve => setTimeout(resolve, ms));
const OPEN = new Set(['unclaimed', 'assigned', 'in_progress']);

export function publishError(reason: unknown): string {
  if (reason instanceof HttpResponseError || reason instanceof DataError) return businessPublicationError(reason);
  return reason instanceof Error && reason.message ? reason.message : businessPublicationError(reason);
}

async function pollCommand<T extends { state: string; error_code?: string | null }>(read: () => Promise<T>, tries = 60, wait = 1000): Promise<T> {
  for (let i = 0; i < tries; i++) {
    const receipt = await read();
    if (receipt.state === 'succeeded') return receipt;
    if (receipt.state === 'failed') throw new Error('测试命令执行失败' + (receipt.error_code ? '（' + receipt.error_code + '）' : '') + '。');
    if (receipt.state === 'outcome_unknown') throw new Error('测试命令结果未知，请先到运行时核对，不要重复执行。');
    await sleep(wait);
  }
  throw new Error('等待测试命令完成超时，请稍后重试。');
}

export interface PublishAllContext {
  version: BusinessVersion; ownerId: string; client: BusinessTestPublicationClient; data: TestDatum[]; wait?: number;
}

/** Real clients behind the pure orchestrator. Every write is one explicit step of the confirmed plan. */
export function buildPublishAllDeps(context: PublishAllContext, onRow: (id: string, state: RowState) => void): PublishAllDeps {
  const { version, ownerId, client } = context, wait = context.wait ?? 1000;
  const candidates = new Map<string, BusinessTestCandidate>();
  const stepName = (nodeId: string) => version.blueprint.workflow?.nodes.find(node => node.id === nodeId)?.name ?? nodeId;
  const repository = runtimeClient.repository;
  const values = dataRecord(context.data);
  const pick = (ids: readonly string[]) => Object.fromEntries(ids.filter(id => id in values).map(id => [id, values[id]])) as Record<string, RuntimeValue>;
  const candidateOf = (id: string) => { const value = candidates.get(id); if (!value) throw new Error('候选已失效，请重试。'); return value; };
  const view = async (taskId: string, revisionHint?: number): Promise<TaskView> => {
    const interaction = await runtimeClient.interaction(taskId);
    return {
      task: { id: interaction.task.id, nodeId: interaction.task.node_id, state: interaction.task.state as 'unclaimed', revision: revisionHint ?? interaction.task.revision },
      actions: interaction.actions.map(item => ({ action: item.action, enabled: item.enabled })),
      editableFieldIds: interaction.fields.filter(field => !field.readonly).map(field => field.id),
      instanceId: interaction.task.instance_id,
    };
  };
  const memory = new Map<string, string>();
  const storage = { getItem: (key: string) => memory.get(key) ?? null, setItem: (key: string, value: string) => { memory.set(key, value); } };
  const uploaded = new Map<string, string>();
  const FILE_ACTIONS = new Set<RuntimeActionName>(['submit', 'approve', 'complete']);
  /** Test files live only in memory-backed recovery storage; nothing is left in localStorage. */
  const testFiles = async (current: TaskView, action: RuntimeActionName, ids: readonly string[]) => {
    const out: Record<string, RuntimeValue> = {};
    const fields = version.blueprint.fields.filter(field => field.field_type === 'file' && ids.includes(field.id));
    if (!fields.length || !FILE_ACTIONS.has(action)) return out;
    if (!current.instanceId) throw new Error('无法确定流程实例，不能上传测试附件。');
    const caps = await new ContentClient(platform.http).capabilities();
    for (const field of fields) {
      const cacheKey = current.instanceId + ':' + field.id;
      if (!uploaded.has(cacheKey)) {
        if (!caps.media_types.includes('text/plain')) throw new Error('当前环境不允许上传纯文本测试文件，无法自动填写附件字段「' + field.name + '」。');
        const attachments = new AttachmentClient(platform.http, current.instanceId, ownerId, storage, accessToken, 'instance');
        const revision = await attachments.currentRevision();
        if (revision === null) throw new Error('流程状态已变化，无法上传测试附件。');
        await attachments.upload(new File([TEST_FILE_CONTENT], testFileName(field.name), { type: 'text/plain' }), caps, revision);
        await attachments.attach(testFilePurpose(field.name));
        const row = (await attachments.page()).find(item => item.purpose === testFilePurpose(field.name) && item.state === 'attached');
        if (!row) throw new Error('测试附件未能关联到流程。');
        uploaded.set(cacheKey, row.id);
      }
      out[field.id] = uploaded.get(cacheKey)!;
    }
    return out;
  };
  const startFields = async (deploymentId: string) => {
    const start = await runtimeClient.startInteraction(deploymentId);
    return pick(start.fields.filter(field => !field.readonly).map(field => field.id));
  };
  const taskBody = (current: TaskView, action: RuntimeActionName, key: string, fields: Record<string, RuntimeValue>) => ({
    action, expected_revision: current.task.revision, idempotency_key: key, confirmed: true as const, comment: '一键发布测试', target_user_id: null, fields,
  });
  return {
    newKey: () => 'publish-all-' + crypto.randomUUID(),
    onRow,
    format: publishError,
    async ensureDeployment() {
      const find = async () => (await runtimeClient.deployments(version.business_id)).find(item => item.version_id === version.id);
      const existing = await find();
      if (existing?.ready) return existing.id;
      if (!existing) {
        const command = await repository.deploy(version.business_id, version.id, 'publish-all-deploy-' + crypto.randomUUID());
        await pollCommand(() => repository.receipt(command.id), 90, wait);
      }
      for (let i = 0; i < 60; i++) {
        const current = await find();
        if (current?.ready) return current.id;
        await sleep(wait);
      }
      throw new Error('测试部署尚未就绪，请稍后重试。');
    },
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
    async startTest(candidate, deploymentId, key) {
      const item = candidateOf(candidate.id);
      const intent = await client.action(item, ownerId, { kind: 'start', deployment_id: deploymentId, idempotency_key: key, confirmed: true, fields: pick(item.declaration.input_fields) }).submit();
      const receipt = await pollCommand(() => client.receipt(intent, item), 90, wait);
      const evidence = await client.evidence(intent, item);
      if (evidence.state !== 'passed') throw new Error('操作测试未通过。');
      return { instanceId: receipt.target_id };
    },
    async taskTest(candidate, current, action, key) {
      const item = candidateOf(candidate.id);
      const ids = item.declaration.input_fields.filter(id => current.editableFieldIds.includes(id));
      const intent = await client.action(item, ownerId, { kind: 'task_action', task_id: current.task.id, ...taskBody(current, action, key, { ...pick(ids), ...(await testFiles(current, action, ids)) }) }).submit();
      await pollCommand(() => client.receipt(intent, item), 90, wait);
      const evidence = await client.evidence(intent, item);
      if (evidence.state !== 'passed') throw new Error('操作测试未通过。');
    },
    async plainStart(deploymentId, key) {
      const command = await repository.start(deploymentId, await startFields(deploymentId), key);
      await pollCommand(() => repository.receipt(command.id), 90, wait);
      return { instanceId: command.target_id };
    },
    async plainTask(current, action, key) {
      const command = await repository.action(current.task.id, taskBody(current, action, key, { ...pick(current.editableFieldIds), ...(await testFiles(current, action, current.editableFieldIds)) }));
      await pollCommand(() => repository.receipt(command.id), 90, wait);
    },
    async openTask(instanceId) {
      for (let i = 0; i < 30; i++) {
        const detail = await runtimeClient.detail(instanceId);
        const open = detail.tasks.find(task => OPEN.has(task.state) && !task.pending_command_id);
        if (open) return view(open.id, open.revision);
        const stuck = detail.tasks.find(task => task.state === 'intervention_required');
        if (stuck) throw new Error(interventionReason(stuck.error_code, stepName(stuck.node_id)));
        if (detail.summary.workflow_state === 'completed' || detail.summary.workflow_state === 'cancelled') return undefined;
        await sleep(wait);
      }
      throw new Error('测试流程在等待时间内没有产生下一个待办，请到运行时核对。');
    },
  };
}

interface RoleState { id: string; name: string; held: boolean; result?: string }

export function PublishAllCapabilities({ businessId, versionId }: { businessId: string; versionId: string }) {
  const [version, setVersion] = useState<BusinessVersion>();
  const [ownerId, setOwnerId] = useState('');
  const [rows, setRows] = useState<CapabilityPlanRow[]>([]);
  const [deployed, setDeployed] = useState<boolean>();
  const [roles, setRoles] = useState<RoleState[]>([]);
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
        const [items, deployments, roleRows] = await Promise.all([
          client.list(found), runtimeClient.deployments(businessId), platform.http.businesses.resources(businessId, 'business_role').catch(() => []),
        ]);
        const plan = markPublished(planCapabilities(found), items.map(item => ({ capabilityId: item.candidate.mapping.capability_id, mapping: item.candidate.mapping })));
        const summary = summarizePlan(found, plan);
        const held = await Promise.all(summary.roles.map(async id => {
          const assignments = await platform.http.roleAssignments('business-roles', id).catch(() => []);
          return { id, name: roleRows.find(row => row.id === id)?.name ?? id.slice(0, 8), held: assignments.some(row => row.status === 'active' && row.platform_user_id === session.subject_id) };
        }));
        const ids = plan.filter(rowRunnable).flatMap(row => found.blueprint.capabilities.find(item => item.id === row.capabilityId)?.input_fields ?? []);
        if (!live || !mounted.current) return;
        setVersion(found); setOwnerId(session.subject_id); setRows(plan); setRoles(held);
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
  const missingRoles = roles.filter(role => !role.held);
  const publishedCount = rows.filter(row => states[row.capabilityId]?.status === 'published' || row.published).length;
  const failedIds = rows.filter(row => ['failed', 'dependent'].includes(states[row.capabilityId]?.status ?? '')).map(row => row.capabilityId);
  const nodeName = (id: string | null) => version.blueprint.workflow?.nodes.find(node => node.id === id)?.name ?? '';
  const canRun = !running && confirmed && !needsChoice && !missingRoles.length && summary.runnable > 0;

  const mappingText = (row: CapabilityPlanRow) => {
    if (row.blocked) return '—';
    if (row.operation === 'start') return '发起业务';
    if (row.operation === 'instance') return '查询主测试实例';
    if (row.operation === 'task_action') return row.nodeId ? '「' + nodeName(row.nodeId) + '」' + actionLabels[row.taskAction!] + (row.decidedBy ? '（' + row.decidedBy + '）' : '') : '请选择步骤';
    return '—';
  };
  const choose = (row: CapabilityPlanRow, nodeId: string) => setRows(current => current.map(item => item.capabilityId === row.capabilityId ? { ...item, nodeId: nodeId || null, decidedBy: null } : item));
  const assign = async () => {
    for (const role of missingRoles) {
      try {
        await platform.http.assignRole('business-roles', role.id, ownerId);
        setRoles(current => current.map(item => item.id === role.id ? { ...item, held: true, result: '已分配' } : item));
      } catch (reason) {
        setRoles(current => current.map(item => item.id === role.id ? { ...item, result: publishError(reason) } : item));
      }
    }
    setReload(value => value + 1);
  };
  const run = async (only?: ReadonlySet<string>) => {
    if (running) return;
    setRunning(true); setNotice('');
    const effective = rows.map(row => ({ ...row, published: row.published || states[row.capabilityId]?.status === 'published' }));
    try {
      const deps = buildPublishAllDeps({ version, ownerId, client: new BusinessTestPublicationClient(platform.http), data }, (id, state) => { if (mounted.current) setStates(current => ({ ...current, [id]: state })); });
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
        if (state) return <span>{ROW_STATUS_TEXT[state.status]}{state.reason ? '：' + state.reason : ''}</span>;
        if (row.published) return <span>已发布</span>;
        return row.blocked ? <span className="business-wizard-error">无法自动发布：{row.blocked}</span> : <span className="muted">待执行</span>;
      } },
    ]} />
    {needsChoice && <Alert tone="amber">部分操作无法唯一确定对应的人工步骤，请先在上表选择。</Alert>}

    <h4>部署与角色</h4>
    <p>{deployed ? '已有此版本的测试部署。' : '将自动创建此版本的测试部署。'}</p>
    {roles.length > 0 && <ul>{roles.map(role => <li key={role.id}>{role.name}：{role.held ? '你已持有' : '你尚未持有'}{role.result ? ' · ' + role.result : ''}</li>)}</ul>}
    {missingRoles.length > 0 && <><Alert tone="amber">缺少 {missingRoles.length} 个所需业务角色，测试流程需要由你本人办理各步骤。</Alert><Button variant="secondary" disabled={running} onClick={() => void assign()}>为我分配所需业务角色</Button></>}

    {data.length > 0 && <><h4>测试数据</h4><p className="muted">以下均为测试数据，将写入测试环境；可修改。</p>
      <Table caption="测试数据" rows={data} rowKey={item => item.fieldId} columns={[
        { key: 'label', title: '字段', render: item => item.label },
        { key: 'value', title: '测试数据', render: item => item.skipped ? <span className="muted">{item.skipped}</span> : <Input aria-label={item.label + '测试数据'} value={String(item.value ?? '')} disabled={running} onChange={event => setValue(item, event.target.value)} /> },
      ]} /></>}

    <h4>执行计划</h4>
    <p>主流程 {summary.main} 条（通过路径）+ 驳回流程 {summary.rejectInstances} 条（每个驳回能力一条），共 {summary.runnable} 项能力待发布{summary.skipped ? '，另有 ' + summary.skipped + ' 项已发布或无法自动发布' : ''}。</p>
    <Alert tone="amber">测试流程、待办和填写的数据会保留在测试环境，目前无法删除。</Alert>
    <Checkbox label="我确认按以上计划在测试环境执行测试并发布这些能力" checked={confirmed} disabled={running} onChange={event => setConfirmed(event.target.checked)} />
    <div className="actions spaced">
      <Button busy={running} disabled={!canRun} onClick={() => void run()}>开始一键发布</Button>
      {failedIds.length > 0 && <Button variant="secondary" disabled={running || !confirmed} onClick={() => void run(new Set(failedIds))}>重试失败项</Button>}
      {publishedCount > 0 && <Link href="/agents">前往装配智能体</Link>}
    </div>
  </Card>;
}
