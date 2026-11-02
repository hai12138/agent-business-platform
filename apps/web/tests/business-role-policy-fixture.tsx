/** Real editor, service and Access client; finite synthetic transport, no real requests. */
import { useState } from 'react';
import { createRoot } from 'react-dom/client';
import { accessToken, type AccessAction, type AccessPolicy, type PolicyInput } from '../src/data/access';
import type { RecordModel } from '../src/data/contracts';
import { BusinessRolePolicySection } from '../src/features/BusinessRoleCapabilityGrant';
import { Alert, Button, Field, Select } from '../src/ui/components';
import '../src/styles.css';
import '../src/ui/foundation.css';
import '../src/ui/motion.css';
import '../src/ui/workspaces.css';
import '../src/ui/responsive.css';

const id = (n: number) => 'a8b20000-0000-4000-8000-' + String(n).padStart(12, '0');
const labels = { success: '成功回执', lost: '写入后丢失回执', conflict: '并发 409', denied: '写入返回 403' };
type Case = keyof typeof labels;
type ReadMode = 'current' | '403' | '404' | 'later';
interface Sample { role: RecordModel; version: number; rules: AccessPolicy[]; puts: number; gets: number; decisions: number; readMode: ReadMode; claimAvailable: boolean }
const catalog: AccessAction[] = [
  ...['query', 'action'].map(action => ({ domain: 'business' as const, resource_type: 'business_capability', action })),
  ...['read', 'execute'].map(action => ({ domain: 'business' as const, resource_type: 'business_resource', action })),
  ...['read', 'claim', 'submit', 'complete', 'approve', 'transfer', 'cancel'].map(action => ({ domain: 'business' as const, resource_type: 'human_task', action })),
];
const cases = Object.keys(labels) as Case[];
const storageKey = 'abp.fixture.business-policy.v1';
const previous = sessionStorage.getItem(storageKey);
const retained = previous ? JSON.parse(previous) as { samples: Record<Case, Sample>; mode: Case; actor: number } : undefined;
function makeSample(mode: Case, index: number): Sample {
  const role: RecordModel = { id: id(100 + index), name: '合成业务角色 · ' + labels[mode], description: '', module: 'business-roles', source: 'api', status: 'enabled', revision: 1, updatedAt: '', fields: {}, links: [] };
  return { role, version: 7, rules: [{ id: id(200 + index), role_id: role.id, domain: 'business', resource_type: 'human_task', action: 'approve', effect: 'deny', scope: 'organization_subtree', resource_ids: [], environment: 'PROD', business_id: id(8), business_version_id: id(9) }], puts: 0, gets: 0, decisions: 0, readMode: 'current', claimAvailable: true };
}
const samples: Record<Case, Sample> = retained?.samples ?? {
  success: makeSample('success', 0), lost: makeSample('lost', 1),
  conflict: makeSample('conflict', 2), denied: makeSample('denied', 3),
};
let mode: Case = retained?.mode ?? 'success', actor = retained?.actor ?? 0, render = () => {};
function notify() { sessionStorage.setItem(storageKey, JSON.stringify({ samples, mode, actor })); render(); }
const json = (body: unknown, status = 200) => Response.json(body, { status });
window.fetch = async (input, init) => {
  const url = new URL(typeof input === 'string' ? input : input instanceof URL ? input.href : input.url, location.origin);
  const path = url.pathname, method = init?.method ?? 'GET';
  if (url.origin !== location.origin || !path.startsWith('/api/v1/access/')) throw new Error('Synthetic fixture forbids real network requests');
  const sample = samples[mode];
  if (path === '/api/v1/access/session' && method === 'GET') return json({ subject_id: id(50 + actor), subject_type: 'human', policy_version: sample.version });
  if (path === '/api/v1/access/decisions' && method === 'POST') {
    sample.decisions++; notify();
    return json({ ...JSON.parse(String(init?.body)), subject_id: id(50 + actor), subject_type: 'human', policy_version: sample.version,
      decision: 'allow', decision_code: 'synthetic', reason: 'Synthetic authority only', trace_id: 'synthetic', timestamp: '2026-11-02T00:00:00Z' });
  }
  if (path === '/api/v1/access/catalog' && method === 'GET') return json({ actions: catalog.filter(row => sample.claimAvailable || row.action !== 'claim') });
  const selected = cases.find(key => path === '/api/v1/access/role-policies/business/' + samples[key].role.id);
  if (!selected) throw new Error('Unexpected synthetic route');
  const target = samples[selected];
  if (method === 'GET') {
    target.gets++; notify();
    if (target.readMode === '403' || target.readMode === '404') return json({ code: 'synthetic_read_denied' }, Number(target.readMode));
    return json({ policy_version: target.version + (target.readMode === 'later' ? 1 : 0), policies: target.rules });
  }
  if (method !== 'PUT') throw new Error('Unexpected synthetic method');
  target.puts++; notify();
  const body = JSON.parse(String(init?.body)) as { expected_version: number; policies: PolicyInput[] };
  if (Object.keys(body).sort().join(',') !== 'expected_version,policies' || !Array.isArray(body.policies)) return json({ code: 'invalid' }, 422);
  if (selected === 'denied') return json({ code: 'access_denied' }, 403);
  if (selected === 'conflict' && target.puts === 1) { target.version++; return json({ code: 'policy_conflict' }, 409); }
  if (body.expected_version !== target.version) return json({ code: 'policy_conflict' }, 409);
  target.version++; target.rules = body.policies.map((rule, index) => ({ ...structuredClone(rule), id: id(500 + cases.indexOf(selected) * 100 + index), role_id: target.role.id, domain: 'business' }));
  if (selected === 'lost') throw new TypeError('Synthetic response lost after commit');
  return json({ policy_version: target.version, policies: target.rules });
};
accessToken.accept('synthetic-business-policy-only', 3600);
function FixtureApp() {
  const [, update] = useState(0); render = () => update(value => value + 1);
  const sample = samples[mode];
  return <main style={{ padding: 'clamp(12px,3vw,28px)', maxWidth: 1100, margin: 'auto' }}>
    <h1>业务角色权限 · 合成验证</h1>
    <Alert tone="amber">此页面使用真实编辑器与权限客户端，所有请求由有限合成响应接管。真实 API、授权和外部网络调用均为 0；不证明真实授权通过。</Alert>
    <div className="stack">
      <div className="filter-bar">{cases.map(value => <Button key={value} variant={mode === value ? 'primary' : 'secondary'} onClick={() => { mode = value; notify(); }}>{labels[value]}</Button>)}</div>
      <p>策略 PUT：<strong data-testid="policy-put-count">{sample.puts}</strong> · 策略 GET：<strong data-testid="policy-get-count">{sample.gets}</strong> · 权限判定 POST：<strong>{sample.decisions}</strong>。各样本计数保留，关闭重开或刷新整页使用同一原请求与最小摘要锁。</p>
      <p>可填写业务 <code>{id(2)}</code> · 版本 <code>{id(3)}</code> · 明确能力/任务/实例 <code>{id(4)}</code>。旧拒绝规则必须保留。</p>
      <Field label="策略 GET 情景"><Select value={sample.readMode} onChange={event => { sample.readMode = event.target.value as ReadMode; notify(); }}><option value="current">精确当前版本</option><option value="later">较新版本但相同集合</option><option value="403">读取 403</option><option value="404">读取 404</option></Select></Field>
      <div className="filter-bar">
        <Button variant="secondary" onClick={() => { sample.claimAvailable = false; notify(); }}>从当前目录撤去认领</Button>
        <Button variant="secondary" onClick={() => { accessToken.rotate('synthetic-same-human-renewed', 3600, accessToken.credentialSnapshot()); notify(); }}>同一操作者续期</Button>
        <Button variant="secondary" onClick={() => { actor = 1 - actor; accessToken.accept('synthetic-different-human', 3600); notify(); }}>切换合成操作者</Button>
      </div>
      <p>当前合成操作者：{actor === 0 ? 'A' : 'B'} · 认领目录：{sample.claimAvailable ? '可见' : '已撤去'}。新增角色与其他主体操作均未模拟授权。</p>
    </div>
    <BusinessRolePolicySection key={mode} role={sample.role}/>
  </main>;
}
createRoot(document.getElementById('root')!).render(<FixtureApp/>);
