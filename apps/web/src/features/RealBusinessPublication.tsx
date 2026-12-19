import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from 'react';
import { access, accessToken } from '../data/access';
import { accountName } from '../data/account-labels';
import type { BusinessVersion } from '../data/business-modeling-contract';
import { BusinessActionRecoveryStore, BusinessTestPublicationClient, businessActionRecoveryFields, businessPublicationError, matchingCandidatePublication, publicationDeclaration, publicationMapping, type BusinessActionHandle, type BusinessActionInput, type BusinessActionRecovery, type BusinessActionReceipt, type BusinessActionSubmission, type BusinessPublicationItem, type BusinessTestCandidate, type BusinessTestEvidence, type BusinessTestPublication, type PublicationOperation } from '../data/business-test-publication';
import { DataError, HttpResponseError } from '../data/contracts';
import { PublicationPendingJournal, type PublicationPending } from '../data/business-publication-pending';
import { platform } from '../data/service';
import { runtimeClient } from '../data/runtime-client';
import type { RuntimeActionName, RuntimeStart, RuntimeValue, TaskInteraction } from '../data/workflow-runtime-contract';
import { Alert, Button, Card, Checkbox, Empty, Field, Input, Select, Skeleton, Table, Textarea } from '../ui/components';
import { Link, navigate, useLocation } from '../ui/router';
import { useAccountLabels } from '../ui/use-account-labels';
import { PublishAllCapabilities } from './PublishAllCapabilities';
import { GenerateAgentFromBusiness } from './GenerateAgentFromBusiness';
import { actionLabels, RuntimeFields, useRuntimeRead } from './RuntimeInteraction';
import { displayBusinessCapabilityKind, displayBusinessCommandState, displayBusinessState, displayBusinessTestState } from './business-display';
import { randomId } from '../data/webcrypto';

const operationLabels: Record<PublicationOperation, string> = { instances: '查询本版本实例集合', instance: '查询一个业务实例', task: '查询一个人员任务', start: '发起业务实例', task_action: '执行声明的任务动作', enterprise_query: '读取外部数据来源（查询）', enterprise_action: '写入外部系统（外部写入）' };
/** Business-owned TEST lifecycle within the existing capability/version context. */
export function RealBusinessPublication({ businessId }: { businessId: string }) {
  const generation = useSyncExternalStore(accessToken.subscribe, accessToken.snapshot, accessToken.snapshot);
  return <PublicationSession key={businessId + ':' + generation} businessId={businessId} />;
}
function PublicationSession({ businessId }: { businessId: string }) {
  const [client] = useState(() => new BusinessTestPublicationClient(platform.http));
  const params = new URLSearchParams(useLocation().split('?')[1]), requestedVersion = params.get('version'), retainedCandidate = params.get('candidate');
  const read = useCallback(async () => {
    const [versions, session] = await Promise.all([platform.http.businesses.versions(businessId), access.session()]);
    if (session.subject_type !== 'human') throw new Error('业务测试需要当前已验证人员。');
    return { versions, ownerId: session.subject_id };
  }, [businessId]);
  const state = useRuntimeRead(read), versions = state.data?.versions ?? [];
  const version = versions.find(item => item.id === requestedVersion) ?? (!requestedVersion ? versions.at(-1) : undefined);
  return <div className="stack"><Alert title="业务能力 · 测试生命周期">选择版本与能力，测试通过后发布。</Alert><p><Link href={'/testing/businesses/' + businessId + (version ? '?version=' + version.id : '')}>查看此业务的测试结果</Link></p>
    {state.loading ? <Skeleton /> : state.error ? <><Alert tone="red">{state.error}</Alert><Button variant="secondary" onClick={state.reload}>重新读取业务版本</Button></> : <>
      <Card title="不可变业务版本"><Field label="业务版本"><Select value={version?.id ?? ''} onChange={event => navigate('/businesses/' + businessId + '/capabilities?version=' + event.target.value)}><option value="">请选择已冻结版本</option>{versions.map(item => <option key={item.id} value={item.id}>修订 {item.revision} · {item.id}</option>)}</Select></Field>
        {!version ? <Empty title="尚无可用的已冻结业务版本" description="请先在设计器声明能力并冻结版本。" action={<Link href={'/businesses/' + businessId + '/designer'}>返回业务设计器</Link>} /> : <><p>修订 {version.revision} · {displayBusinessState(version.status)}</p><p className="muted">哈希 {version.integrity_hash}</p></>}
      </Card>
      {version && state.data && version.status === 'Frozen' && <PublishAllCapabilities key={'all:' + version.id} businessId={businessId} versionId={version.id} />}
      {version && state.data && version.status === 'Frozen' && <GenerateAgentFromBusiness key={'agent:' + version.id} businessId={businessId} />}
      {version && state.data && <VersionPublication key={version.id} version={version} ownerId={state.data.ownerId} client={client} retainedCandidate={retainedCandidate} />}
    </>}
  </div>;
}
function useOperation() {
  const [busy, setBusy] = useState(false), [error, setError] = useState('');
  const active = useRef(true), inFlight = useRef(false), session = useRef(accessToken.snapshot());
  useEffect(() => { active.current = true; return () => { active.current = false; }; }, []);
  async function run<T>(operation: () => Promise<T>, apply: (value: T) => void, reject?: (reason: unknown) => void) {
    if (inFlight.current || !active.current || session.current !== accessToken.snapshot()) return;
    inFlight.current = true; setBusy(true); setError('');
    try { const value = await operation(); if (active.current && session.current === accessToken.snapshot()) apply(value); }
    catch (reason) { if (active.current && session.current === accessToken.snapshot()) { setError(businessPublicationError(reason)); reject?.(reason); } }
    finally { inFlight.current = false; if (active.current && session.current === accessToken.snapshot()) setBusy(false); }
  }
  return { busy, error, run, current: () => active.current && session.current === accessToken.snapshot() };
}
export function VersionPublication({ version, ownerId, client, retainedCandidate }: { version: BusinessVersion; ownerId: string; client: BusinessTestPublicationClient; retainedCandidate: string | null }) {
  const [capabilityId, setCapabilityId] = useState(''), [operation, setOperation] = useState<PublicationOperation | ''>('instances'), [nodeId, setNodeId] = useState(''), [taskAction, setTaskAction] = useState<RuntimeActionName | ''>('');
  const [prepared, setPrepared] = useState<BusinessTestCandidate>(), [offset, setOffset] = useState(0);
  const command = useOperation();
  const read = useCallback(() => client.list(version, offset), [client, version, offset]), publications = useRuntimeRead(read);
  const readCandidate = useCallback(() => retainedCandidate ? client.candidate(retainedCandidate, version) : Promise.resolve(null), [client, version, retainedCandidate]), recovered = useRuntimeRead(readCandidate);
  const candidate = retainedCandidate ? recovered.data ?? undefined : prepared;
  const declaration = version.blueprint.capabilities.find(item => item.id === capabilityId), requirement = declaration?.authorization_requirement;
  let available = false;
  try { available = !!publicationDeclaration(version, capabilityId); } catch { /* Keep unsupported declarations closed. */ }
  const nodes = version.blueprint.runtime_definition?.human_tasks.filter(node => operation !== 'task_action' || !requirement || node.actions.some(item => item.action === requirement.workflow_operation)) ?? [];
  const actions = nodes.find(node => node.node_id === nodeId)?.actions ?? [];
  const needsNode = operation === 'task' || operation === 'task_action';
  const runtimeDefinition = version.blueprint.runtime_definition;
  const external: PublicationOperation[] = declaration && runtimeDefinition?.capability_queries?.some(item => item.declaration_id === declaration.id) ? ['enterprise_query'] : declaration && runtimeDefinition?.capability_actions?.some(item => item.declaration_id === declaration.id) ? ['enterprise_action'] : [];
  const options: PublicationOperation[] = external.length ? external : declaration?.kind === 'Query' ? ['instances', 'instance', 'task'] : !requirement ? ['start', 'task_action'] : requirement.workflow_operation === 'start' ? ['start'] : ['task_action'];
  const currentPublication = publications.data?.find(item => item.candidate.id === candidate?.id);
  function choose(id: string) {
    const item = version.blueprint.capabilities.find(entry => entry.id === id);
    setCapabilityId(id); setNodeId(''); setTaskAction(''); setOperation(!item?.authorization_requirement ? '' : item?.kind === 'Query' ? 'instances' : item?.authorization_requirement?.workflow_operation === 'start' ? 'start' : 'task_action');
  }
  return <><Card title="准备测试候选">
    {candidate ? <><p>{candidate.declaration.name} · {displayBusinessCapabilityKind(candidate.declaration.kind)} · {candidate.declaration.version}</p><p>候选 {candidate.id}</p><p>{operationLabels[candidate.mapping.operation]}{candidate.mapping.node_id && ' · ' + candidate.mapping.node_id}{candidate.mapping.task_action && ' · ' + actionLabels[candidate.mapping.task_action]}</p><p className="muted">摘要 {candidate.digest}</p><Button variant="secondary" onClick={() => { setPrepared(undefined); navigate('/businesses/' + version.business_id + '/capabilities?version=' + version.id); }}>选择其他能力</Button></> : <>
      {retainedCandidate && (recovered.loading ? <Skeleton /> : recovered.error ? <Alert tone="red">{recovered.error}</Alert> : null)}
      <Field label="冻结的业务能力"><Select value={capabilityId} disabled={command.busy || !!retainedCandidate} onChange={event => choose(event.target.value)}><option value="">请选择单项查询 / 操作</option>{version.blueprint.capabilities.map(item => <option key={item.id} value={item.id}>{item.name} · {displayBusinessCapabilityKind(item.kind)} · {item.version}</option>)}</Select></Field>
      {declaration && <><p>{declaration.semantics}</p><Field label="执行映射"><Select value={operation} disabled={command.busy} onChange={event => { setOperation(event.target.value as PublicationOperation); setNodeId(''); setTaskAction(''); }}><option value="">请选择精确操作</option>{options.map(item => <option key={item} value={item}>{operationLabels[item]}</option>)}</Select></Field>
        {needsNode && <Field label="已声明的人员任务节点"><Select value={nodeId} disabled={command.busy} onChange={event => { setNodeId(event.target.value); setTaskAction(''); }}><option value="">请选择精确节点</option>{nodes.map(item => <option key={item.node_id} value={item.node_id}>{version.blueprint.workflow?.nodes.find(node => node.id === item.node_id)?.name ?? item.node_id}</option>)}</Select></Field>}
        {available && !requirement && operation === 'task_action' && <Field label="已声明的任务动作"><Select value={taskAction} disabled={command.busy || !nodeId} onChange={event => setTaskAction(event.target.value as RuntimeActionName)}><option value="">请选择精确动作</option>{actions.map(item => <option key={item.action} value={item.action}>{actionLabels[item.action]}</option>)}</Select></Field>}
        {!available && <Alert tone="amber">此声明只有旧授权引用，不能自动推断可执行权限。请在业务修订中确认明确授权要求。</Alert>}
        {!!declaration.output_fields.length && declaration.kind === 'Action' && <Alert tone="amber">输出字段与操作映射不兼容，请修改业务契约。</Alert>}
      </>}
      {!version.blueprint.capabilities.length && <Empty title="冻结版本尚未声明业务能力" description="请在业务建模中声明查询或操作，再冻结新版本。" />}
      <Button busy={command.busy} disabled={!available || !operation || needsNode && !nodeId || !requirement && operation === 'task_action' && !taskAction || !!retainedCandidate} onClick={() => void command.run(() => client.prepare(version, publicationMapping(version, capabilityId, operation as PublicationOperation, nodeId, taskAction)), value => { setPrepared(value); navigate('/businesses/' + version.business_id + '/capabilities?version=' + version.id + '&candidate=' + value.id); })}>准备测试候选</Button>
    </>}{command.error && <Alert tone="red">{command.error}</Alert>}
  </Card>
    {candidate && <CandidateTest key={ownerId + ':' + candidate.id} version={version} candidate={candidate} ownerId={ownerId} client={client} existing={currentPublication} onChanged={publications.reload} />}
    <Card title="此版本的发布" actions={<Button variant="secondary" onClick={publications.reload}>重新读取发布</Button>}>
      {publications.loading ? <Skeleton /> : publications.error ? <Alert tone="red">{publications.error}</Alert> : <><Table rows={publications.data ?? []} rowKey={item => item.publication.id} columns={[{ key: 'name', title: '能力', render: item => item.candidate.declaration.name }, { key: 'state', title: '当前状态', render: item => !item.publication.enabled ? '已停用' : item.selectable ? '已发布 · 可供装配' : '已发布 · 当前依赖不可用' }, { key: 'id', title: '发布 ID / 修订', render: item => item.publication.id + ' / ' + item.publication.revision }, { key: 'action', title: '操作', render: item => <Button variant="secondary" onClick={() => navigate('/businesses/' + version.business_id + '/capabilities?version=' + version.id + '&candidate=' + item.candidate.id)}>查看发布与证据</Button> }]} />
        <p className="muted">仅显示有权读取的记录。停用后保留历史，重复发布不会重新启用。</p>
        <div className="actions"><Button variant="secondary" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - 100))}>上一页</Button><Button variant="secondary" onClick={() => setOffset(offset + 100)}>下一页</Button></div></>}
    </Card></>;
}
export function CandidateTest({ candidate, ownerId, client, existing, onChanged, version }: { version?: BusinessVersion; candidate: BusinessTestCandidate; ownerId: string; client: BusinessTestPublicationClient; existing?: BusinessPublicationItem; onChanged: () => void }) {
  const [evidence, setEvidence] = useState<BusinessTestEvidence>(), [publication, setPublication] = useState<BusinessTestPublication>(), [targetId, setTargetId] = useState('');
  const [queryUnknown, setQueryUnknown] = useState(false), [confirmed, setConfirmed] = useState(false), [disableConfirmed, setDisableConfirmed] = useState(false);
  const command = useOperation(), query = candidate.declaration.kind === 'Query';
  const [values, setValues] = useState<Record<string, string>>({});
  const enterprise = candidate.mapping.operation === 'enterprise_query' || candidate.mapping.operation === 'enterprise_action';
  const inputs = version ? candidate.declaration.input_fields.map(id => version.blueprint.fields.find(field => field.id === id)).filter(field => !!field) : [];
  const enterpriseBlocked = enterprise && (candidate.declaration.input_fields.length > 0 && !version || inputs.some(field => field.required && !(values[field.id] ?? '').trim()));
  const enterpriseValues = () => Object.fromEntries(inputs.filter(field => (values[field.id] ?? '') !== '').map(field => [field.id, field.field_type === 'integer' || field.field_type === 'decimal' ? Number(values[field.id]) : field.field_type === 'boolean' ? values[field.id] === 'true' : values[field.id]]));
  const enterpriseFields = enterprise && inputs.length > 0 && <>{inputs.map(field => <Field key={field.id} label={field.name + (field.required ? '（必填）' : '')}><Input aria-label={field.name + '测试输入'} value={values[field.id] ?? ''} disabled={command.busy} onChange={event => setValues({ ...values, [field.id]: event.target.value })} /></Field>)}</>;
  const [journal] = useState(() => new PublicationPendingJournal());
  const [initial] = useState<{ pending?: PublicationPending; error?: string }>(() => {
    try { return { pending: journal.read(ownerId, candidate) }; } catch (error) { return { error: businessPublicationError(error) }; }
  });
  const [pending, setPending] = useState(initial.pending), [recoveryError, setRecoveryError] = useState(initial.error);
  const [unverifiedPublication, setUnverifiedPublication] = useState(!!initial.pending);
  const scope = ownerId + ':' + candidate.id + ':' + candidate.digest, originalScope = useRef(scope), liveScope = useRef(scope);
  liveScope.current = scope;
  const active = () => command.current() && liveScope.current === scope && originalScope.current === scope;
  let listed: BusinessTestPublication | undefined, associationError: string | undefined;
  try { if (existing) listed = matchingCandidatePublication(existing, candidate); } catch (error) { associationError = businessPublicationError(error); }
  const current = publication ?? listed, unresolved = !!pending || unverifiedPublication || !!recoveryError || !!associationError;
  function retain(record: PublicationPending) { if (active()) { setPending(record); setUnverifiedPublication(true); } }
  function settle(record?: PublicationPending) {
    if (record) journal.clear(record, candidate);
    if (active()) { setPending(undefined); setUnverifiedPublication(false); setRecoveryError(undefined); }
  }
  async function mutate(operation: 'publish' | 'disable') {
    if (!active() || pending || recoveryError || associationError || operation === 'publish' && (!confirmed || current || evidence?.state === 'failed')
      || operation === 'disable' && (!disableConfirmed || !current?.enabled || unresolved)) return undefined;
    let record: PublicationPending;
    try { record = journal.begin(ownerId, candidate, operation, operation === 'disable' ? current : undefined); }
    catch (error) { if (active()) setRecoveryError(businessPublicationError(error)); throw error; }
    retain(record);
    let result: BusinessTestPublication;
    try { result = operation === 'publish' ? await client.publish(candidate, true) : await client.disable(current!, candidate, true); }
    catch (error) {
      // Only this first POST's definitive rejection can release its own marker. GET errors never do.
      if (error instanceof HttpResponseError && [400, 401, 403, 404, 409, 422].includes(error.status)) {
        settle(record); if (active()) { setConfirmed(false); setDisableConfirmed(false); }
      }
      throw error;
    }
    record = journal.accepted(record, candidate, result); retain(record);
    // Persist the returned identity even after navigation, but never read under a replacement session.
    if (!active()) return undefined;
    const verified = await client.read(record.publication!, candidate);
    if (!active()) return undefined;
    settle(record); return verified;
  }
  async function recover() {
    if (!active() || associationError) return undefined;
    let record = journal.read(ownerId, candidate);
    if (record) retain(record);
    let handle = record?.publication ?? current;
    if (!handle && record && version) {
      const rows = await client.list(version);
      if (!active()) return undefined;
      const row = rows.find(item => item.candidate.id === candidate.id);
      if (row) handle = matchingCandidatePublication(row, candidate);
    }
    if (!handle) throw new DataError('conflict', '尚未找到原候选的发布记录。请继续读取及翻页核实，勿重复提交。');
    if (record && !record.publication) {
      record = journal.accepted(record, candidate, handle as BusinessTestPublication); retain(record);
    }
    if (active()) setUnverifiedPublication(true);
    const verified = await client.read(handle, candidate);
    if (!active()) return undefined;
    if (record?.operation === 'disable' && verified.enabled) throw new DataError('conflict', '原停用请求尚未证实完成；当前读取仍为启用。保留原请求，禁止重复停用。');
    settle(record); return verified;
  }
  function showVerified(value: BusinessTestPublication | undefined) {
    if (!value || !active()) return;
    setPublication(value); setConfirmed(false); setDisableConfirmed(false); onChanged();
  }
  if (originalScope.current !== scope) return <Alert tone="amber">操作者或候选已变化，请重新打开当前候选；原会话的发布状态不会显示。</Alert>;
  return <><Card title={query ? '执行查询测试' : '执行操作测试'}>

    {query ? <>
      {candidate.mapping.operation !== 'instances' && candidate.mapping.operation !== 'enterprise_query' && <Field label={candidate.mapping.operation === 'task' ? '平台任务 ID' : '平台实例 ID'}><Input value={targetId} disabled={command.busy || queryUnknown} onChange={event => setTargetId(event.target.value)} /></Field>}
      {candidate.mapping.operation === 'enterprise_query' && enterpriseFields}
      <Button busy={command.busy} disabled={queryUnknown || candidate.mapping.operation !== 'instances' && candidate.mapping.operation !== 'enterprise_query' && !targetId.trim() || candidate.mapping.operation === 'enterprise_query' && enterpriseBlocked} onClick={() => { setEvidence(undefined); void command.run(() => candidate.mapping.operation === 'enterprise_query' ? client.enterpriseQuery(candidate, ownerId, enterpriseValues()).then(result => ({ id: result.test_id, execution_ref: result.test_id, state: 'passed' }) as never) : client.query(candidate, ownerId, targetId.trim()), setEvidence, reason => { if (!(reason instanceof HttpResponseError) || ![400, 401, 403, 404, 409, 422].includes(reason.status)) setQueryUnknown(true); }); }}>执行查询测试</Button>
      {candidate.mapping.operation === 'enterprise_query' && <p className="muted">外部查询测试会排队，由后台执行并自动轮询结果；声明了输入字段时请填写上方测试输入（也可使用一键发布测试自动生成）。</p>}
      {queryUnknown && <Alert tone="amber">测试结果待核实，暂不支持读取证据或自动重跑。可请求发布，由系统核验已有测试结果。</Alert>}
    </> : candidate.mapping.operation === 'enterprise_action' ? <>
      {enterpriseFields}
      <Button busy={command.busy} disabled={queryUnknown || enterpriseBlocked} onClick={() => { setEvidence(undefined); void command.run(() => client.enterpriseAction(candidate, ownerId, enterpriseValues()).then(result => ({ id: result.test_id, execution_ref: result.test_id, state: 'passed' }) as never), setEvidence, reason => { if (!(reason instanceof HttpResponseError) || ![400, 401, 403, 404, 409, 422].includes(reason.status)) setQueryUnknown(true); }); }}>执行外部写入测试</Button>
      <p className="muted">测试会向外部测试系统写入一次；测试会排队，由后台执行并自动轮询结果。声明了输入字段时请填写上方测试输入（也可使用一键发布测试自动生成）。</p>
      {queryUnknown && <Alert tone="amber">测试结果待核实：外部写入可能已经发生，请先在外部测试系统核实，不要重复测试。</Alert>}
    </> : <BusinessActionTest version={version} candidate={candidate} ownerId={ownerId} client={client} onEvidence={setEvidence} />}
    {evidence && <Alert tone={evidence.state === 'passed' ? 'green' : 'red'} title={evidence.state === 'passed' ? '匹配执行证据已记录' : '测试未通过'}>测试 {evidence.id} · 执行记录 {evidence.execution_ref} · {displayBusinessTestState(evidence.state)}。</Alert>}
    {command.error && <Alert tone="red">{command.error}</Alert>}
  </Card><Card title="明确发布">
    <p>冻结版本 {candidate.mapping.business_version_id}；能力 {candidate.declaration.name}；当前候选 {candidate.id}。</p>
    {current && !unresolved ? <Alert tone={current.enabled ? 'green' : 'amber'} title={current.enabled ? '发布已读取确认' : '发布已停用'}>发布记录 {current.id} · 修订 {current.revision} · 测试 {current.test_id}。{!current.enabled && '重复发布不会重新启用。'}</Alert> : <Alert tone="amber">{unresolved ? '原发布或停用请求尚未核实。请保留恢复记录，刷新或重开不会解锁；只能读取原记录，不能重新提交。' : '可使用其他测试者已保存的匹配结果；发布前会核验结果、权限与依赖。'}</Alert>}
    {(recoveryError || associationError) && <Alert tone="red">{recoveryError || associationError}</Alert>}
    {!current && !pending && <><Checkbox label="已核对候选与测试结果，确认发布" checked={confirmed} disabled={command.busy || !!recoveryError || !!associationError} onChange={event => setConfirmed(event.target.checked)} /><Button busy={command.busy} disabled={!confirmed || evidence?.state === 'failed' || !!recoveryError || !!associationError} onClick={() => void command.run(() => mutate('publish'), showVerified)}>确认发布</Button></>}
    {pending && <><p className="muted">待核实候选 {candidate.id}{pending.publication && ' · 原发布 ' + pending.publication.id}。仅保存请求标识与回执关联，不保存业务输入。</p><Button variant="secondary" busy={command.busy} onClick={() => void command.run(recover, showVerified)}>核实原发布记录</Button></>}
    {current && <><Button variant="secondary" busy={command.busy} onClick={() => void command.run(recover, showVerified)}>读取发布状态</Button>
      {current.enabled && <><Checkbox label="确认停用此发布，保留历史事实" checked={disableConfirmed} disabled={command.busy || unresolved || !!recoveryError} onChange={event => setDisableConfirmed(event.target.checked)} /><Button variant="danger" busy={command.busy} disabled={!disableConfirmed || unresolved || !!recoveryError || !!associationError} onClick={() => void command.run(() => mutate('disable'), showVerified)}>停用测试入口发布</Button></>}
      {current.enabled && !unresolved && !associationError && <Link href="/agents">前往智能体装配</Link>}
    </>}
  </Card></>;
}

export function BusinessActionTest({ candidate, ownerId, client, onEvidence, version }: { version?: BusinessVersion; candidate: BusinessTestCandidate; ownerId: string; client: BusinessTestPublicationClient; onEvidence: (evidence: BusinessTestEvidence) => void }) {
  const [view, setView] = useState<RuntimeStart | TaskInteraction>();
  const [values, setValues] = useState<Record<string, RuntimeValue>>({}), [comment, setComment] = useState(''), [targetUser, setTargetUser] = useState(''), [confirmed, setConfirmed] = useState(false);
  const [recoveryStore] = useState(() => { try { return typeof window === 'undefined' ? undefined : new BusinessActionRecoveryStore(window.sessionStorage); } catch { return undefined; } });
  const [initialRecovery] = useState<{value?: BusinessActionRecovery; error?: string}>(() => { try { return recoveryStore ? { value: recoveryStore.read(candidate.id, ownerId) } : { error: '浏览器无法保存操作恢复标识，当前不允许发起写入。' }; } catch { return { error: '无法读取操作恢复记录；请先核对服务端命令，禁止重新发起。' }; } });
  const [recovery, setRecovery] = useState(initialRecovery.value);
  const [targetId, setTargetId] = useState(() => { const request = initialRecovery.value?.request; return request?.kind === 'start' ? request.deployment_id : request?.task_id ?? ''; });
  const uncertain = useRef(!!initialRecovery.value);
  const [intent, setIntent] = useState<BusinessActionHandle | undefined>(initialRecovery.value?.intent), [receipt, setReceipt] = useState<BusinessActionReceipt>(), [rejected, setRejected] = useState(false), [recoveryError, setRecoveryError] = useState(''), [targetError, setTargetError] = useState('');
  const submission = useRef<BusinessActionSubmission | undefined>(undefined), command = useOperation(), start = candidate.mapping.operation === 'start';
  const readDeployments = useCallback(() => start ? runtimeClient.deployments(candidate.mapping.business_id).then(rows => rows.filter(row => row.version_id === candidate.mapping.business_version_id)) : Promise.resolve([]), [start, candidate]), deployments = useRuntimeRead(readDeployments);
  const task = view && 'task' in view ? view : undefined, action = task?.actions.find(item => item.action === candidate.mapping.task_action);
  const targetIds = !recovery ? action?.eligible_target_ids ?? [] : [];
  const labels = useAccountLabels(targetIds, targetIds.length > 0);
  const allowed = view && ('deployment' in view ? view.deployment.ready && view.sources.includes('admin_test') : !!action?.enabled && !view.task.pending_command_id);
  const recoveryForm = (() => {
    if (!recovery || intent) return undefined;
    if (!version) return { error: '尚未取得当前有权读取的精确已冻结版本字段定义，不能恢复操作。' };
    try { return { fields: businessActionRecoveryFields(version, candidate) }; }
    catch { return { error: '已冻结版本、候选来源或字段定义不匹配，不能恢复操作；请重新读取有权访问的精确版本。' }; }
  })();
  const restoring = !!recovery && !intent, recoveryReady = !!recoveryForm?.fields;
  const fields = restoring ? recoveryForm?.fields ?? [] : view?.fields.filter(field => candidate.declaration.input_fields.includes(field.id)) ?? [];
  const locked = !!submission.current || command.busy;
  const missing = restoring ? !recoveryReady : candidate.declaration.input_fields.some(id => !fields.some(field => field.id === id));
  const formReady = restoring ? recoveryReady : !!view;
  async function loadTarget() {
    await command.run(async () => {
      const value = start ? await runtimeClient.startInteraction(targetId) : await runtimeClient.interaction(targetId);
      const source = 'deployment' in value ? value.deployment : value.summary;
      if (source.business_id !== candidate.mapping.business_id || source.version_id !== candidate.mapping.business_version_id || 'task' in value && value.task.node_id !== candidate.mapping.node_id) throw new DataError('conflict', '目标业务、冻结版本或任务节点不匹配。');
      return value;
    }, value => { setView(value); if (!submission.current) setConfirmed(false); setRejected(false); setTargetError(''); }, reason => { setTargetError(businessPublicationError(reason)); });
  }
  async function submit() {
    if (!formReady || !confirmed || !allowed && !restoring || missing || rejected || initialRecovery.error) return;
    await command.run(async () => {
      if (!submission.current) {
        const key = recovery?.key ?? 'business-action-' + randomId();
        if (!recovery && task && action?.requires_reason && !comment.trim()) throw new DataError('validation', '请填写当前动作要求的处理原因。');
        const input: BusinessActionInput = recovery ? { ...recovery.request, fields: values, ...(recovery.request.kind === 'task_action' ? { comment } : {}) } as BusinessActionInput : start ? { kind: 'start', deployment_id: targetId, idempotency_key: key, confirmed: true, fields: values } : { kind: 'task_action', task_id: targetId, action: candidate.mapping.task_action!, expected_revision: task!.task.revision, idempotency_key: key, confirmed: true, fields: values, comment, target_user_id: targetUser || null };
        if (!recoveryStore) throw new DataError('conflict', '无法保存操作恢复标识；请求未发出。');
        const retained = await recoveryStore.retain(candidate.id, ownerId, input);
        if (!command.current()) throw new DataError('permission', '会话或页面已变化；未发送操作请求。');
        setRecovery(retained);
        submission.current = client.action(candidate, ownerId, input);
      }
      if (!command.current()) throw new DataError('permission', '会话或页面已变化；未发送操作请求。');
      const result = await submission.current.submit();
      if (!command.current()) return result;
      if (recoveryStore) setRecovery(recoveryStore.accepted(candidate.id, ownerId, result));
      return result;
    }, value => { setIntent(value); setRejected(false); }, reason => {
      // A definitive admission rejection permits rereading/reconfirming; an uncertain write retains its exact key/input.
      if (reason instanceof HttpResponseError && [400, 401, 403, 404, 409, 422].includes(reason.status)) {
        if (!uncertain.current) {
          try {
            const retained = recoveryStore?.read(candidate.id, ownerId);
            if (retained) recoveryStore?.rejectUnsent(candidate.id, ownerId, retained.key);
            submission.current = undefined; setRecovery(undefined); setConfirmed(false);
          } catch {
            uncertain.current = true;
            setRecoveryError('无法核对或清除操作恢复记录；原输入与请求标识继续保留，请先核对恢复记录，不能创建新动作。');
          }
        }
        setRejected(true);
      } else if (submission.current) uncertain.current = true;
    });
  }
  async function recheckOriginal() {
    await command.run(async () => {
      const retained = recoveryStore?.read(candidate.id, ownerId);
      if (!recovery || !retained || retained.key !== recovery.key || retained.fingerprint !== recovery.fingerprint || JSON.stringify(retained.request) !== JSON.stringify(recovery.request) || retained.intent) throw new DataError('conflict', '原操作恢复标识无法核对；仍保留原输入，不发送新动作。');
    }, () => { setRejected(false); setRecoveryError(''); });
  }
  return <div className="stack">
    {initialRecovery.error && <Alert tone="red">{initialRecovery.error}</Alert>}
    {recoveryError && <Alert tone="red">{recoveryError}</Alert>}
    {targetError && <Alert tone="red" title="当前目标读取未通过">{targetError}</Alert>}
    {recoveryForm?.error && <Alert tone="amber">{recoveryForm.error}</Alert>}
    {recoveryReady && <Alert title="恢复原操作请求">请填写原请求中修改过的字段。任务读取失败不代表原操作失败。</Alert>}
    {recovery && !intent && <Alert tone="amber">存在待核实的操作请求 {recovery.key}。请重新填写原目标、字段和处理意见；仅允许使用相同输入及请求标识恢复，不创建新动作。</Alert>}
    <Field label={start ? '同版本工作流部署' : '平台人员任务 ID'}>{start ? <Select value={targetId} disabled={locked || !!intent || !!initialRecovery.error || !!recovery} onChange={event => { setTargetId(event.target.value); setView(undefined); }}><option value="">请选择精确部署</option>{deployments.data?.map(item => <option key={item.id} value={item.id}>{item.business_name} · {item.id} · {item.ready ? '就绪' : '未就绪'}</option>)}</Select> : <Input value={targetId} disabled={locked || !!intent || !!initialRecovery.error || !!recovery} onChange={event => { setTargetId(event.target.value); setView(undefined); }} />}</Field>
    {deployments.error && <Alert tone="red">{deployments.error}</Alert>}
    {start && !deployments.loading && !deployments.error && !deployments.data?.length && <Alert tone="amber">暂无可读的测试部署，请先完成部署与执行授权。</Alert>}
    <Button variant="secondary" busy={command.busy} disabled={!targetId || !!submission.current || !!intent || !!initialRecovery.error} onClick={() => void loadTarget()}>读取目标与前置条件</Button>
    {formReady && <><p>{task ? '任务修订 ' + task.task.revision + (recovery?.request.kind === 'task_action' ? ' · 原请求修订 ' + recovery.request.expected_revision : '') : recovery?.request.kind === 'task_action' ? '原任务修订 ' + recovery.request.expected_revision + ' · 原动作 ' + actionLabels[recovery.request.action] : '部署目标 ' + targetId}；固定版本 {candidate.mapping.business_version_id}</p><RuntimeFields fields={fields} values={values} disabled={locked} onChange={(id, value) => setValues({ ...values, [id]: value })} />
      {(!allowed && !recovery || missing) && <Alert tone="amber">操作或字段不可用，请核对目标状态、映射与权限。</Alert>}
      {recovery?.request.kind === 'task_action' && recovery.request.target_user_id && <p>原请求处理人 {recovery.request.target_user_id}</p>}
      {(task || recovery?.request.kind === 'task_action') && <><Field label={action?.requires_reason ? '处理原因' : '处理意见'}><Textarea maxLength={500} value={comment} disabled={locked} onChange={event => setComment(event.target.value)} /></Field>{!!action?.eligible_target_ids.length && !recovery && <Field label="当前允许的处理人"><Select value={targetUser} disabled={locked} onChange={event => setTargetUser(event.target.value)}><option value="">请选择处理人</option>{action.eligible_target_ids.map(id => <option key={id} value={id}>{accountName(id, labels)} · {id}</option>)}</Select></Field>}</>}
      <Checkbox label="我确认执行此操作，可能产生隔离的测试业务事实" checked={confirmed} disabled={locked} onChange={event => setConfirmed(event.target.checked)} />
      {!intent && <Button busy={command.busy} disabled={!confirmed || !allowed && !restoring || missing || rejected || !!initialRecovery.error} onClick={() => void submit()}>{submission.current || recovery ? '使用同一请求标识恢复操作' : '确认提交操作测试'}</Button>}
      {rejected && <Alert tone="amber">当前授权、修订或前置条件拒绝了请求。输入已保留；首次明确拒绝可重读目标并重新确认。曾有未知响应的请求继续保留原标识和原修订。</Alert>}
      {rejected && <Button variant="secondary" busy={command.busy} onClick={() => void loadTarget()}>重新核对当前目标</Button>}
      {rejected && recovery && <Button variant="secondary" busy={command.busy} onClick={() => void recheckOriginal()}>重新核对原请求标识</Button>}
    </>}
    {intent && <><p>操作意图 {intent.id} · 请求标识 {intent.input.idempotency_key}</p><p>操作已受理，仍需记录测试结果。</p><Button variant="secondary" busy={command.busy} onClick={() => { setReceipt(undefined); void command.run(() => client.receipt(intent, candidate), setReceipt); }}>读取操作命令回执</Button></>}
    {receipt && <Alert tone={receipt.state === 'succeeded' ? 'green' : receipt.state === 'failed' ? 'red' : 'amber'} title={'命令状态：' + displayBusinessCommandState(receipt.state)}>命令 {receipt.id} · 修订 {receipt.revision} · 目标 {receipt.target_id}{receipt.error_code && ' · 命令执行异常（错误码：' + receipt.error_code + '）'}{receipt.state === 'outcome_unknown' && '。外部结果未知；必须先通过运行时核对，不可重新执行。'}</Alert>}
    {intent && receipt?.state === 'succeeded' && <Button busy={command.busy} onClick={() => void command.run(() => client.evidence(intent, candidate), onEvidence)}>记录匹配操作测试证据</Button>}
    {command.error && <Alert tone="red">{command.error}</Alert>}
    {!!submission.current && !intent && !rejected && !command.busy && <Alert tone="amber">响应丢失时，请保留页面并恢复原请求，避免重复操作。</Alert>}
  </div>;
}
