/** Real CandidateTest and publication client with a finite, network-free synthetic transport. */
import { useState } from 'react';
import { createRoot } from 'react-dom/client';
import { accessToken } from '../src/data/access';
import type { BusinessVersion } from '../src/data/business-modeling-contract';
import { BusinessTestPublicationClient, type BusinessPublicationItem, type BusinessTestCandidate, type BusinessTestPublication } from '../src/data/business-test-publication';
import { HttpResponseError } from '../src/data/contracts';
import { CandidateTest } from '../src/features/RealBusinessPublication';
import { Alert, Button, Field, Select } from '../src/ui/components';
import '../src/styles.css';
import '../src/ui/foundation.css';
import '../src/ui/motion.css';
import '../src/ui/workspaces.css';
import '../src/ui/responsive.css';

const id = (n: number) => 'a6d20000-0000-4000-8000-' + String(n).padStart(12, '0');
const labels = { other: '他人证据发布', missing: '缺证据 409', lost: '发布 POST 回执丢失', known: '已知发布 ID 的 GET 丢失', failed: '本页测试失败' };
type Case = keyof typeof labels;
type ReadMode = 'found' | 'empty' | '404' | '403' | 'lost';
interface Sample { candidate: BusinessTestCandidate; version: BusinessVersion; publication: BusinessTestPublication | null; posts: number; lists: number; gets: number; queries: number; disables: number; readMode: ReadMode }
const cases = Object.keys(labels) as Case[], now = '2026-11-02T00:00:00Z', storageKey = 'abp.fixture.publication-recovery.v1';
const saved = sessionStorage.getItem(storageKey), retained = saved ? JSON.parse(saved) as { samples: Record<Case, Sample>; mode: Case; actor: number } : undefined;
function sample(mode: Case, index: number): Sample {
  const declaration = { id: id(100 + index), version: '1', name: '合成报修查询 · ' + labels[mode], kind: 'Query' as const, input_fields: [], output_fields: [], semantics: '仅用于合成发布恢复检查', side_effects: '', intent: 'sync' as const, capability_requirement_ids: [], authorization_requirement: { resource_type: 'business_capability' as const, action: 'query' as const, any_of_roles: [{ resource_id: id(8), version: '1' }], scope: 'all' as const, resource_ids: [] } };
  const candidate: BusinessTestCandidate = { id: id(200 + index), mapping: { business_id: id(1), business_version_id: id(2), capability_id: declaration.id, operation: 'instances', node_id: null, task_action: null }, declaration, business_hash: 'a'.repeat(64), digest: String(index + 1).repeat(64), created_by: id(50), created_at: now };
  const version: BusinessVersion = { id: id(2), business_id: id(1), revision: 26, status: 'Frozen', integrity_hash: candidate.business_hash, actor_id: id(50), trace_id: id(6), frozen_at: now, dependencies: [], readiness: { facts: [], design_ready: true, test_ready: true, production_ready: false, evidence_origin: 'authoritative' }, blueprint: { schema_version: '4', metadata: { name: '合成设备报修', purpose: '仅合成验证' }, requirements: [], bindings: [], fields: [], ui_fields: [], rules: [], statuses: [], transitions: [], workflow: null, permission_policies: [], capabilities: [declaration], runtime_definition: { human_tasks: [], status_mappings: [] }, configuration: { plugins: [], triggers: [], sla: [], notifications: [], metrics: [], views: [] } } };
  return { candidate, version, publication: null, posts: 0, lists: 0, gets: 0, queries: 0, disables: 0, readMode: mode === 'lost' ? 'empty' : mode === 'known' ? 'lost' : 'found' };
}
const samples: Record<Case, Sample> = retained?.samples ?? { other: sample('other', 0), missing: sample('missing', 1), lost: sample('lost', 2), known: sample('known', 3), failed: sample('failed', 4) };
let mode: Case = retained?.mode ?? 'other', actor = retained?.actor ?? 0, render = () => {};
function notify() { sessionStorage.setItem(storageKey, JSON.stringify({ samples, mode, actor })); render(); }
window.fetch = async () => { throw new Error('Synthetic fixture forbids all real network requests'); };
const client = new BusinessTestPublicationClient({ request: async (path, method = 'GET', body) => {
  const target = samples[mode], candidate = target.candidate, prefix = '/business-capability-publications';
  if (method === 'POST' && path === prefix + '/candidates/' + candidate.id + '/tests') {
    target.queries++; notify();
    return { id: id(401 + cases.indexOf(mode)), candidate_id: candidate.id, digest: candidate.digest, state: mode === 'failed' ? 'failed' : 'passed', execution_ref: id(410), actor_id: id(50 + actor), trace_id: id(6), created_at: now };
  }
  if (method === 'POST' && path === prefix + '/candidates/' + candidate.id + '/publish') {
    target.posts++; notify();
    if (JSON.stringify(body) !== JSON.stringify({ confirmed: true })) throw new HttpResponseError(422, 'validation', 'Synthetic invalid confirmation');
    if (mode === 'missing' || mode === 'failed') throw new HttpResponseError(409, 'conflict', 'Synthetic no matching evidence');
    target.publication ??= { id: id(300 + cases.indexOf(mode)), candidate_id: candidate.id, test_id: id(400 + cases.indexOf(mode)), enabled: true, revision: 1, published_by: id(50 + actor), published_at: now };
    notify();
    if (mode === 'lost') throw new TypeError('Synthetic lost POST response');
    return target.publication;
  }
  if (method === 'GET' && path === prefix + '?business_id=' + id(1) + '&business_version_id=' + id(2) + '&limit=100&offset=0') {
    target.lists++; notify();
    if (target.readMode === '403' || target.readMode === '404') throw new HttpResponseError(Number(target.readMode), 'permission', 'Synthetic unavailable read');
    if (target.readMode === 'lost') throw new TypeError('Synthetic lost GET response');
    return target.readMode === 'empty' || !target.publication ? [] : [{ publication: target.publication, candidate, business_revision: 26, selectable: target.publication.enabled }];
  }
  if (method === 'GET' && path === prefix + '/' + target.publication?.id) {
    target.gets++; notify();
    if (target.readMode === '403' || target.readMode === '404') throw new HttpResponseError(Number(target.readMode), 'permission', 'Synthetic unavailable read');
    if (target.readMode === 'lost') throw new TypeError('Synthetic lost GET response');
    return target.publication;
  }
  if (method === 'POST' && path === prefix + '/' + target.publication?.id + '/disable' && target.publication) {
    target.disables++; target.publication = { ...target.publication, enabled: false, revision: target.publication.revision + 1 }; notify();
    if (target.readMode === 'lost') throw new TypeError('Synthetic lost disable response');
    return target.publication;
  }
  throw new Error('Unexpected synthetic publication request');
} });
accessToken.accept('synthetic-publication-recovery-only', 3600);
function Fixture() {
  const [, update] = useState(0), [opened, setOpened] = useState(true), [reopen, setReopen] = useState(0), [existing, setExisting] = useState<BusinessPublicationItem>(), [readError, setReadError] = useState('');
  render = () => update(value => value + 1);
  const target = samples[mode];
  function select(next: Case) { mode = next; setExisting(undefined); setReadError(''); notify(); }
  return <main className="stack" style={{ padding: 'clamp(12px,3vw,28px)', maxWidth: 1100, margin: 'auto', overflowWrap: 'anywhere' }}>
    <h1>候选发布与回执恢复 · 合成验证</h1>
    <Alert tone="amber">使用真实候选测试组件和客户端，所有调用均为有限合成响应。没有真实网络、业务发布或权限变更。其他测试者的通过证据仅存在于合成服务，本页没有执行该测试。</Alert>
    <div className="filter-bar">{cases.map(value => <Button key={value} variant={mode === value ? 'primary' : 'secondary'} onClick={() => select(value)}>{labels[value]}</Button>)}</div>
    <p>发布 POST：<strong>{target.posts}</strong> · 发布列表 GET：<strong>{target.lists}</strong> · 精确回执 GET：<strong>{target.gets}</strong> · 本页测试 POST：<strong>{target.queries}</strong> · 停用 POST：<strong>{target.disables}</strong>。</p>
    <p>当前操作者：{actor === 0 ? 'M（合成发布者）' : '另一合成操作者'}；持久证据来自另一测试者。本页不显示请求正文或认证数据。</p>
    <Field label="只读回执场景"><Select value={target.readMode} onChange={event => { target.readMode = event.target.value as ReadMode; notify(); }}><option value="found">找到精确原发布</option><option value="empty">空列表</option><option value="404">404 不可读取</option><option value="403">403 权限撤销</option><option value="lost">读取响应丢失</option></Select></Field>
    <div className="filter-bar">
      <Button variant="secondary" onClick={() => { setOpened(!opened); setReopen(reopen + 1); }}>关闭 / 重开候选</Button>
      <Button variant="secondary" onClick={() => { accessToken.rotate('synthetic-same-human-renewed', 3600, accessToken.credentialSnapshot()); notify(); }}>同一操作者续期</Button>
      <Button variant="secondary" onClick={() => { actor = 1 - actor; accessToken.accept('synthetic-other-human', 3600); setExisting(undefined); notify(); }}>切换合成操作者</Button>
      <Button variant="secondary" onClick={() => { const selected = mode, human = actor; void client.list(target.version).then(rows => { if (selected === mode && human === actor) { setExisting(rows.find(row => row.candidate.id === target.candidate.id)); setReadError(''); } }).catch(() => setReadError('合成列表未取得可信回执，不能解释为空集合。')); }}>重新读取发布</Button>
    </div>
    {readError && <Alert tone="amber">{readError}</Alert>}
    {opened && <CandidateTest key={mode + ':' + actor + ':' + reopen} candidate={target.candidate} version={target.version} ownerId={id(50 + actor)} client={client} existing={existing} onChanged={notify} />}
  </main>;
}
createRoot(document.getElementById('root')!).render(<Fixture />);
