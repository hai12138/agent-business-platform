import { useEffect, useRef, useState } from 'react';
import { AgentAssemblyClient, type AgentBusinessGroup } from '../data/agent-assembly';
import { DataError } from '../data/contracts';
import {
  GENERATE_STEPS, GENERATE_STEP_LABELS, checkAgentModel, existingAgentsWithBusiness, platformParentPolicies, preflightBlockers,
  runGenerateAgent, selectBusinessPublications, type BusinessPublicationSelection, type ExistingAgent, type GenerateDeps, type GenerateProgress,
  type GenerateStep, type ModelCheck, type ParentCheck, type StepState,
} from '../data/generate-agent';
import { ModelApprovalsClient } from '../data/model-approvals';
import { ModelDefaultsClient } from '../data/model-defaults';
import { ModelGovernanceClient } from '../data/model-governance';
import { platform } from '../data/service';
import { Alert, Button, Card, Checkbox, Field, Input, Select, Skeleton, Textarea } from '../ui/components';
import { Link } from '../ui/router';

export function generateError(reason: unknown): string {
  if (reason instanceof DataError) return reason.message;
  return reason instanceof Error && reason.message ? reason.message : '操作未完成，请稍后重试。';
}

export function buildGenerateDeps(onStep: GenerateDeps['onStep']): GenerateDeps {
  const agents = new AgentAssemblyClient(platform.http), governance = new ModelGovernanceClient(platform.http);
  return {
    onStep, format: generateError,
    createAgent: configuration => agents.create(configuration),
    getAgent: id => agents.get(id),
    saveAgent: (id, expected, configuration) => agents.save(id, expected, configuration),
    listAgentPolicies: async agentId => (await governance.policies()).filter(row => row.configuration.scope === 'agent' && row.configuration.agent_id === agentId),
    savePolicy: (configuration, reason) => governance.save('model-policies', configuration, reason),
    freeze: (id, expected) => agents.freeze(id, expected),
  };
}

async function readGroups(client: AgentAssemblyClient, businessId: string): Promise<AgentBusinessGroup[]> {
  const groups: AgentBusinessGroup[] = [];
  for (let page = 0; page < 5; page++) {
    const rows = await client.businesses(100, page * 100);
    groups.push(...rows);
    if (rows.length < 100) break;
  }
  return groups.filter(group => group.businessId === businessId);
}

interface Facts {
  selection?: BusinessPublicationSelection; businessName: string; purpose: string; model: ModelCheck; parent: ParentCheck; existing: ExistingAgent[];
  modelRegistry?: { id: string; revision: number };
}

export function GenerateAgentFromBusiness({ businessId }: { businessId: string }) {
  const [facts, setFacts] = useState<Facts>();
  const [error, setError] = useState('');
  const [reload, setReload] = useState(0);
  const [name, setName] = useState(''), [purpose, setPurpose] = useState('');
  const [parentChoice, setParentChoice] = useState(''), [confirmDuplicate, setConfirmDuplicate] = useState(false);
  const [steps, setSteps] = useState<Partial<Record<GenerateStep, StepState>>>({});
  const [progress, setProgress] = useState<GenerateProgress>({}), [failed, setFailed] = useState<GenerateStep>();
  const [running, setRunning] = useState(false);
  const mounted = useRef(true);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);

  useEffect(() => {
    let live = true;
    (async () => {
      try {
        const client = new AgentAssemblyClient(platform.http), governance = new ModelGovernanceClient(platform.http);
        const groups = await readGroups(client, businessId);
        const selection = selectBusinessPublications(groups, businessId);
        const [defaults, models, policies, agents] = await Promise.all([
          new ModelDefaultsClient(platform.http).defaults().catch(() => undefined), governance.models().catch(() => []), governance.policies().catch(() => []), client.list().catch(() => []),
        ]);
        const item = defaults?.items.find(row => row.purpose === 'agent_default');
        const record = item?.registry_id ? models.find(row => row.id === item.registry_id) : undefined;
        const approval = item?.registry_id ? await new ModelApprovalsClient(platform.http).get(item.registry_id).catch(() => undefined) : undefined;
        const ids = new Set(selection?.group.capabilities.map(cap => cap.publicationId) ?? []);
        const versions = Object.fromEntries(await Promise.all(agents.map(async agent => [agent.id, await client.versions(agent.id).catch(() => [])] as const)));
        if (!live || !mounted.current) return;
        const model = checkAgentModel(item, record?.revision, approval);
        setFacts({
          selection, businessName: selection?.group.name ?? '', purpose: selection?.group.purpose ?? '', model, parent: platformParentPolicies(policies),
          existing: existingAgentsWithBusiness(agents, versions, ids), modelRegistry: record && item?.registry_id ? { id: item.registry_id, revision: record.revision } : undefined,
        });
        setName(current => current || selection?.group.name || ''); setPurpose(current => current || selection?.group.purpose || '');
        setError('');
      } catch (reason) { if (live && mounted.current) setError(generateError(reason)); }
    })();
    return () => { live = false; };
  }, [businessId, reload]);

  if (error) return <Card title="生成智能体"><Alert tone="red">{error}</Alert><Button variant="secondary" onClick={() => setReload(value => value + 1)}>重新读取</Button></Card>;
  if (!facts) return <Card title="生成智能体"><Skeleton /></Card>;
  if (!facts.selection) return <Card title="生成智能体"><p className="muted">发布业务能力后，可在这里一键生成智能体。</p><Button variant="secondary" onClick={() => setReload(value => value + 1)}>重新读取</Button></Card>;

  const { selection, parent, model, existing } = facts;
  const parentPick = parent.auto ? parent.candidates[0] : parent.candidates.find(item => item.id + '@' + item.revision === parentChoice);
  const blockers = preflightBlockers({ name, model, parent, parentChoice, selection, existing, confirmDuplicate });
  const started = Object.keys(steps).length > 0;
  const finished = steps.freeze?.status === 'done';

  const run = async (from: GenerateStep, previous: GenerateProgress) => {
    if (running || !parentPick || !facts.modelRegistry) return;
    setRunning(true); setFailed(undefined);
    try {
      const result = await runGenerateAgent(buildGenerateDeps((step, state) => { if (mounted.current) setSteps(current => ({ ...current, [step]: state })); }), {
        businessName: facts.businessName, name, purpose, publicationIds: selection.group.capabilities.map(cap => cap.publicationId),
        parent: { id: parentPick.id, revision: parentPick.revision }, model: facts.modelRegistry,
      }, previous, from);
      if (mounted.current) { setProgress(result.progress); setFailed(result.failed); }
    } finally { if (mounted.current) setRunning(false); }
  };

  return <Card title="生成智能体">
    <p className="muted">用这个业务已发布的能力生成一个可测试的智能体：创建 → 加入能力 → 建立并绑定模型策略 → 生成测试版本。</p>
    <Field label="智能体名称" required><Input value={name} disabled={started} onChange={event => setName(event.target.value)} /></Field>
    <Field label="用途"><Textarea value={purpose} disabled={started} onChange={event => setPurpose(event.target.value)} /></Field>

    <h4>将加入的能力</h4>
    <ul>{selection.group.capabilities.map(cap => <li key={cap.publicationId}>{cap.name}</li>)}</ul>
    {selection.otherVersions > 0 && <p className="muted">此业务有多个版本的发布，仅使用最新版本（修订 {selection.group.revision}）的能力。</p>}

    <h4>模型与策略</h4>
    <p>模型：{model.name ?? '未设置'}{model.ok ? '（已批准智能体用途）' : ''}</p>
    {!model.ok && <Alert tone="amber">{model.reason}{model.linkToModel && <> <Link href="/settings/models">前往模型配置</Link></>}</Alert>}
    {parent.auto && <p>上级平台策略：{parent.candidates[0].name} · 修订 {parent.candidates[0].revision}</p>}
    {parent.candidates.length > 1 && <Field label="上级平台策略" required><Select value={parentChoice} disabled={started} onChange={event => setParentChoice(event.target.value)}><option value="">请选择上级平台策略</option>{parent.candidates.map(item => <option key={item.id} value={item.id + '@' + item.revision}>{item.name} · 修订 {item.revision}</option>)}</Select></Field>}
    {!parent.candidates.length && <Alert tone="amber">{parent.reason}</Alert>}
    <p>渠道：网页、移动网页</p>

    {existing.length > 0 && !started && <><Alert tone="amber">{existing.map(item => <span key={item.id}>已有智能体「{item.name}」包含该业务 <Link href={'/agents/' + item.id}>查看</Link></span>)}</Alert>
      <Checkbox label="仍要另建一个" checked={confirmDuplicate} onChange={event => setConfirmDuplicate(event.target.checked)} /></>}

    {!started && blockers.length > 0 && <ul>{blockers.map(item => <li key={item} className="muted">{item}</li>)}</ul>}
    {!started && <div className="actions spaced"><Button busy={running} disabled={running || blockers.length > 0} onClick={() => void run('create', {})}>生成智能体</Button></div>}

    {started && <ul className="business-wizard-steps-list">{GENERATE_STEPS.map(step => {
      const state = steps[step];
      const text = !state || state.status === 'pending' ? '等待' : state.status === 'running' ? '进行中' : state.status === 'done' ? '完成' : '失败' + (state.reason ? '：' + state.reason : '');
      return <li key={step}>{GENERATE_STEP_LABELS[step]}：{text}</li>;
    })}</ul>}
    {failed && <div className="actions spaced">
      <Button busy={running} disabled={running} onClick={() => void run(failed, progress)}>继续</Button>
      {progress.agentId && <Link href={'/agents/' + progress.agentId + '/builder'}>前往智能体装配</Link>}
    </div>}
    {finished && progress.agentId && <div className="actions spaced">
      <Link href={'/testing?agent=' + progress.agentId + '&revision=' + progress.revision}>前往测试智能体</Link>
      <Link href={'/agents/' + progress.agentId}>查看智能体</Link>
    </div>}
  </Card>;
}
