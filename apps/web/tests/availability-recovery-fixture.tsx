/** Real availability controls/client with a finite network-free transport. */
import { useState } from 'react';
import { createRoot } from 'react-dom/client';
import { accessToken } from '../src/data/access';
import type { FrozenAgentVersion } from '../src/data/agent-assembly';
import { AgentRuntimeTestClient, type AgentTestConfiguration, type AgentTestReadback } from '../src/data/agent-runtime-test';
import { HttpResponseError } from '../src/data/contracts';
import { AvailabilityPanel } from '../src/features/RealAgentRuntimeTest';
import { Alert, Button, Field, Select } from '../src/ui/components';
import '../src/styles.css';
import '../src/ui/foundation.css';
import '../src/ui/motion.css';
import '../src/ui/workspaces.css';
import '../src/ui/responsive.css';

const id = (n: number) => 'a8f30000-0000-4000-8000-' + String(n).padStart(12, '0');
const labels = { other: '另一测试者的通过结果', missing: '缺证据 409', denied: '启用权限 403', lost: '启用 POST 回执丢失', mismatch: '已知结果 ID 回执不匹配', failed: '本页测试失败' };
type Scenario = keyof typeof labels;
type ReadMode = 'found' | 'empty' | '403' | '404' | 'lost' | 'later';
const scenarios = Object.keys(labels) as Scenario[], hash = 'c'.repeat(64), now = '2026-11-02T00:00:00Z';
function configuration(index: number): AgentTestConfiguration {
  const version: FrozenAgentVersion = { id: id(100 + index), agent_id: id(1), revision: 4 + index, integrity_hash: hash, actor_id: id(50), trace_id: id(9), frozen_at: now,
    capabilities: [{ publication_id: id(10), candidate_id: id(11), digest: hash, business_id: id(12), business_version_id: id(13), business_hash: hash, capability_id: id(14), capability_version: '1' }],
    configuration: { name: '合成设备报修 Agent', description: '同版本跨主体启用与恢复验证', instruction: '', model_policy: { resource_id: id(20), version: '1' }, publication_ids: [id(10)], extra_knowledge: [], channel_intent: ['web'], router: { mode: 'authorized_intent', ambiguous: 'clarify', no_match: 'clarify' } } };
  return { id: id(200 + index), revision: 1, digest: hash, version, channels: ['web'], policy: { access: { kind: 'users', user_ids: [id(51)] }, test_audience_user_ids: [id(51)], channels: ['web'] } };
}
const configurations = scenarios.map((_scenario, index) => configuration(index));
function availability(index: number, actor: number) {
  const config = configurations[index];
  return { configuration_id: config.id, configuration_revision: 1, configuration_digest: hash, agent_id: config.version.agent_id, agent_version_id: config.version.id, agent_hash: hash, environment: 'TEST', capabilities: config.version.capabilities, enabled: true, revision: 1, claim_id: id(300 + index), claim_hash: hash, result_id: id(400 + index), result_hash: hash, model_evidence_hash: hash, integrity_hash: hash, actor_id: id(50 + actor), trace_id: id(9), changed_at: now };
}
interface Sample { posts: number; gets: number; disables: number; row: ReturnType<typeof availability> | null; readMode: ReadMode }
const storageKey = 'abp.fixture.agent-availability.v1';
const saved = sessionStorage.getItem(storageKey), retained = saved ? JSON.parse(saved) as { mode: Scenario; actor: number; samples: Record<Scenario, Sample> } : undefined;
const empty = (mode: Scenario): Sample => ({ posts: 0, gets: 0, disables: 0, row: null, readMode: mode === 'lost' ? 'empty' : 'found' });
const samples: Record<Scenario, Sample> = retained?.samples ?? { other: empty('other'), missing: empty('missing'), denied: empty('denied'), lost: empty('lost'), mismatch: empty('mismatch'), failed: empty('failed') };
let mode: Scenario = retained?.mode ?? 'other', actor = retained?.actor ?? 0, render = () => {};
function notify() { sessionStorage.setItem(storageKey, JSON.stringify({ mode, actor, samples })); render(); }
window.fetch = async () => { throw new Error('Synthetic fixture forbids real network requests'); };
const client = new AgentRuntimeTestClient({ request: async (path, method = 'GET', body) => {
  const index = scenarios.findIndex((_value, index) => path.startsWith('/agent-runtime-configurations/' + configurations[index].id + '/'));
  if (index < 0) throw new Error('Synthetic request outside availability endpoints');
  const scenario = scenarios[index], target = samples[scenario], config = configurations[index];
  if (method === 'GET' && path.endsWith('/availability')) {
    target.gets++; notify();
    if (target.readMode === '403' || target.readMode === '404') throw new HttpResponseError(Number(target.readMode), 'permission', '合成读取被拒绝');
    if (target.readMode === 'lost') throw new TypeError('合成读取响应丢失');
    return target.readMode === 'empty' ? null : target.readMode === 'later' && target.row ? { ...target.row, revision: target.row.revision + 1 } : target.row;
  }
  if (method === 'POST' && path.endsWith('/deploy')) {
    target.posts++; notify();
    if (scenario === 'denied') throw new HttpResponseError(403, 'permission', '合成启用权限拒绝');
    if (scenario === 'missing' || scenario === 'failed' || JSON.stringify(body) !== JSON.stringify({ expected_configuration_revision: config.revision, expected_availability_revision: target.row?.revision ?? 0, result_id: id(400 + index) })) throw new HttpResponseError(409, 'conflict', '合成证据缺失或配置不匹配');
    target.row = { ...availability(index, actor), revision: (target.row?.revision ?? 0) + 1 }; notify();
    if (scenario === 'lost') throw new TypeError('合成 POST 回执丢失');
    if (scenario === 'mismatch') return { ...target.row, actor_id: id(99) };
    return target.row;
  }
  if (method === 'POST' && path.endsWith('/disable') && target.row) {
    target.disables++; target.row = { ...target.row, enabled: false, revision: target.row.revision + 1, actor_id: id(50 + actor) }; notify();
    if (target.readMode === 'lost') throw new TypeError('合成停用回执丢失');
    return target.row;
  }
  throw new Error('Unexpected synthetic availability request');
} });
accessToken.accept('synthetic-agent-availability-only', 3600);
function Fixture() {
  const [, update] = useState(0), [opened, setOpened] = useState(true), [reopen, setReopen] = useState(0);
  render = () => update(value => value + 1);
  const index = scenarios.indexOf(mode), config = configurations[index], target = samples[mode];
  const failed: AgentTestReadback | undefined = mode === 'failed' ? { state: 'failed', matches: true, claim: { id: id(300 + index), hash, configurationId: config.id, configurationRevision: 1, configurationDigest: hash, versionId: config.version.id, actorId: id(50 + actor), traceId: id(9), modelHash: hash, modelEvidence: 'test_adapter', channel: 'web', input: '合成失败测试', key: 'synthetic-failed', capabilities: config.version.capabilities } } : undefined;
  return <main className="stack" style={{ padding: 'clamp(12px,3vw,28px)', maxWidth: 1050, margin: 'auto', overflowWrap: 'anywhere' }}>
    <h1>Agent 跨主体启用与恢复 · 合成验证</h1>
    <Alert tone="amber">真实可用性组件与客户端，全部响应为合成。没有真实网络、模型、部署或权限变更。另一测试者的通过结果由合成服务保留。</Alert>
    <div className="filter-bar">{scenarios.map(value => <Button key={value} variant={value === mode ? 'primary' : 'secondary'} onClick={() => { mode = value; notify(); }}>{labels[value]}</Button>)}</div>
    <p>当前操作者：{actor === 0 ? 'M（合成发布者）' : '另一合成发布者'}；版本：{config.version.id}；配置：{config.id} @ 1。</p>
    <p>可核对的合成结果 ID：<strong>{id(400 + index)}</strong>；测试者为 A（另一主体）。</p>
    <p>启用 POST：<strong>{target.posts}</strong> · 可用性 GET：<strong>{target.gets}</strong> · 停用 POST：<strong>{target.disables}</strong> · 他人测试申请 GET：<strong>0</strong>。</p>
    <Field label="只读回执场景"><Select value={target.readMode} onChange={event => { target.readMode = event.target.value as ReadMode; notify(); }}><option value="found">精确匹配状态</option><option value="empty">空结果</option><option value="403">403 权限撤销</option><option value="404">404 不可读取</option><option value="lost">读取丢失</option><option value="later">另一个较新修订</option></Select></Field>
    <div className="filter-bar"><Button variant="secondary" onClick={() => { setOpened(!opened); setReopen(reopen + 1); }}>关闭 / 重开页面</Button><Button variant="secondary" onClick={() => { actor = 1 - actor; accessToken.accept('synthetic-other-actor', 3600); notify(); }}>切换合成操作者</Button><Button variant="secondary" onClick={() => { accessToken.rotate('synthetic-same-actor-renewed', 3600, accessToken.credentialSnapshot()); notify(); }}>同一操作者续期</Button></div>
    {opened && <AvailabilityPanel key={mode + ':' + actor + ':' + reopen} configuration={config} result={failed} client={client} ownerId={id(50 + actor)} />}
  </main>;
}
createRoot(document.getElementById('root')!).render(<Fixture />);
