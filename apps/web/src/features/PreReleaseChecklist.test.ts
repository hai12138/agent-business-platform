import { describe, expect, it } from 'vitest';
import type { FrozenAgentVersion } from '../data/agent-assembly';
import type { CapabilityResultRow } from '../data/business-testing';
import checklistSource from './PreReleaseChecklist.tsx?raw';
import { firstQueryName, settlePendingBeforeEvidence } from './PreReleaseChecklist';
import { AgentTestPendingStore } from '../data/agent-test-pending';
import type { AgentTestConfiguration } from '../data/agent-runtime-test';
import detailSource from './BusinessTestingDetail.tsx?raw';
import releaseSource from './RealReleaseCenter.tsx?raw';
import runtimeSource from './RealAgentRuntimeTest.tsx?raw';
import routingSource from './RoutingEvaluationPanel.tsx?raw';
import dataQaSource from './AgentDataQaTest.tsx?raw';

const source = (name: string) => ({ './PreReleaseChecklist.tsx': checklistSource, './BusinessTestingDetail.tsx': detailSource, './RealReleaseCenter.tsx': releaseSource, './RealAgentRuntimeTest.tsx': runtimeSource })[name] as string;
const version = { capabilities: [{ capability_id: 'c-action' }, { capability_id: 'c-q1' }, { capability_id: 'c-q2' }] } as unknown as FrozenAgentVersion;
const row = (capabilityId: string, name: string, kind: 'Query' | 'Action') => ({ capabilityId, name, kind }) as unknown as CapabilityResultRow;

describe('pre-release checklist wiring', () => {
  it('uses the first Query capability of the version in capability order', () => {
    expect(firstQueryName(version, [row('c-q2', '后查', 'Query'), row('c-action', '发起', 'Action'), row('c-q1', '进度', 'Query')])).toBe('进度');
  });
  it('has no query capability when the version only has actions', () => {
    expect(firstQueryName(version, [row('c-action', '发起', 'Action')])).toBeUndefined();
  });
  it('navigates to the release center with the configuration preselected and only when allowed', () => {
    const code = source('./PreReleaseChecklist.tsx');
    expect(code).toContain("'/agents/' + configuration.version.agent_id + '/releases'");
    expect(code).toContain("'?configuration=' + configuration.id");
    expect(code).toContain("view.canRelease ? <Button onClick={() => navigate((configuration.version.agent_id");
    expect(source('./RealReleaseCenter.tsx')).toContain("get('configuration')");
  });
  it('uses the standard Badge tones: green done, amber pending, blue running, red failed', () => {
    const code = source('./PreReleaseChecklist.tsx');
    for (const pair of ["ok: { text: '已完成', tone: 'green' }", "bad: { text: '未通过', tone: 'red' }", "none: { text: '待完成', tone: 'amber' }", "running: { text: '进行中', tone: 'blue' }"]) expect(code).toContain(pair);
  });
  it('reuses the existing request store, claim client and availability journal', () => {
    const code = source('./PreReleaseChecklist.tsx');
    for (const name of ['AgentTestPendingStore', 'AgentAvailabilityJournal', 'agentWriteUncertain', 'agentDeploymentReference', '.request(configuration, ownerId', '.deploy(configuration, action.previous, test)']) expect(code).toContain(name);
  });
  it('shows the checklist above the chat and collapses the manual tools by default', () => {
    const detail = source('./BusinessTestingDetail.tsx');
    expect(detail.indexOf('<PreReleaseChecklist')).toBeGreaterThan(-1);
    expect(detail.indexOf('<PreReleaseChecklist')).toBeLessThan(detail.indexOf('<RealAgentRuntimeTest'));
    const runtime = source('./RealAgentRuntimeTest.tsx');
    expect(runtime).toContain('<details className="advanced-section"><summary>手动调试与高级操作</summary>');
    expect(runtime).not.toContain('<details className="advanced-section" open');
    expect(runtime).toContain('<Card title="测试证据详情">');
    expect(runtime).not.toContain('<Card title="执行链路">');
  });
});

describe('test page explanations', () => {
  it('warns about assembled knowledge only when it is unusable, and keeps the checklist rendering if the lookup fails', () => {
    expect(runtimeSource).not.toContain('补充知识版本失效或无权访问时，无法继续测试或启用。');
    expect(runtimeSource).toContain("knowledge.state === 'ready' && knowledge.unusable.length > 0 && <Alert tone=\"amber\">装配的知识库已停止发布或你无权访问");
    expect(runtimeSource).toContain('<p className="muted">已装配知识库；知识库停止发布或你失去访问权限时，测试和启用会被拒绝。</p>');
    expect(checklistSource).toContain('explainNotCarried(version)');
    expect(checklistSource).toContain('catch { /* The checklist renders without the explanation. */ }');
    expect(checklistSource).toContain('.slice(0, 10)');
    expect(checklistSource).toContain('notCarried: facts.notCarried');
  });
});

describe('settling an earlier evidence request before a new one', () => {
  const id = 'a2300000-0000-4000-8000-000000000001', claim = 'a2300000-0000-4000-8000-000000000002', digestOld = 'ab'.repeat(32), digestNew = 'cd'.repeat(32);
  const config = (revision: number, digest: string) => ({ id, revision, digest, channels: ['web'], version: { id } }) as unknown as AgentTestConfiguration;
  const fixture = () => {
    const rows = new Map<string, string>();
    const storage = { getItem: (key: string) => rows.get(key) ?? null, setItem: (key: string, value: string) => { rows.set(key, value); }, removeItem: (key: string) => { rows.delete(key); } };
    return { rows, store: new AgentTestPendingStore(storage) };
  };
  it('clears an envelope the server acknowledged, so a request for the new revision gets a new key', async () => {
    const { store } = fixture();
    const old = await store.prepare(config(1, digestOld), id, 'web', '请查询');
    store.accepted(old, claim);
    await expect(store.prepare(config(2, digestNew), id, 'web', '请查询')).rejects.toThrow();
    expect(settlePendingBeforeEvidence(store, config(2, digestNew), id)).toBe('cleared');
    const fresh = await store.prepare(config(2, digestNew), id, 'web', '请查询');
    expect(fresh.key).not.toBe(old.key);
    expect(fresh.revision).toBe(2);
  });
  it('keeps an in-doubt envelope of an older revision aside and lets a new request proceed', async () => {
    const { rows, store } = fixture();
    const old = await store.prepare(config(1, digestOld), id, 'web', '请查询');
    expect(settlePendingBeforeEvidence(store, config(2, digestNew), id)).toBe('retained');
    expect([...rows.keys()].some(key => key.includes(':retained:1:' + digestOld))).toBe(true);
    expect((await store.prepare(config(2, digestNew), id, 'web', '请查询')).key).not.toBe(old.key);
  });
  it('keeps an in-doubt envelope of this configuration so the same key is retried', async () => {
    const { store } = fixture();
    const first = await store.prepare(config(2, digestNew), id, 'web', '请查询');
    expect(settlePendingBeforeEvidence(store, config(2, digestNew), id)).toBe('kept');
    expect(await store.prepare(config(2, digestNew), id, 'web', '请查询')).toEqual(first);
    await expect(store.prepare(config(2, digestNew), id, 'web', '另一个输入')).rejects.toThrow();
  });
  it('does nothing when nothing is stored', () => {
    expect(settlePendingBeforeEvidence(fixture().store, config(1, digestOld), id)).toBe('none');
  });
  it('appends the retained-key hint only when an in-doubt envelope is kept', () => {
    expect(checklistSource).toContain("agentWriteUncertain(reason) && inDoubt ? '；请求标识已保留，再次点击会使用同一标识核对。'");
    expect(checklistSource).toContain("settlePendingBeforeEvidence(store, configuration, ownerId) === 'kept'");
  });
  it('subscribes to changes of its version and announces its own successful writes', () => {
    expect(checklistSource).toContain('agentTestSignal.subscribe(version.id, refresh)');
    expect(checklistSource).toContain('agentTestSignal.notify(version.id)');
  });
});

describe('every writer on the test page tells the checklist', () => {
  it('notifies after a saved entry, an accepted test, a terminal transition, and availability changes', () => {
    expect(runtimeSource).toContain('setEditing(false); agentTestSignal.notify(version.id);');
    expect(runtimeSource).toContain("lastState.current = 'requested'; agentTestSignal.notify(configuration.version.id);");
    expect(runtimeSource).toContain("['requested', 'accepted', 'routing'].includes(before) && !['requested', 'accepted', 'routing'].includes(state)");
    expect(runtimeSource.match(/announce\(\);/g)?.length).toBe(2);
    expect(runtimeSource).toContain('if (ownChange.current) return; setSaved(undefined); reloadRead();');
  });
  it('notifies from the routing run (accepted, completed, override) and the 问数 test, and re-reads never notify', () => {
    expect(routingSource).toContain('agentTestSignal.notify(target.version.id);');
    expect(routingSource).toContain("setBusy(false); agentTestSignal.notify(value.version.id);");
    expect(routingSource).toContain('agentTestSignal.notify(version.id); void open(active.run.id);');
    expect(dataQaSource).toContain('agentTestSignal.notify(configuration.version.id)');
    expect(dataQaSource).toContain('agentTestSignal.subscribe(configuration.version.id, refresh)');
  });
});

describe('entry copy after the released-access rule', () => {
  it('says the test audience only limits pre-release testing', () => {
    expect(runtimeSource).toContain('发布前，只有同时在访问对象和测试人员里的人可以测试；发布后，访问对象里的人都可以使用（发布渠道另设了人员范围时以渠道为准）。保存后仍需启用。');
    expect(runtimeSource).toContain('发布前可以进入对话测试的人员，必须同时满足上面的访问条件。发布后不再按这里限制，访问对象里的人都可以使用。');
    expect(runtimeSource).not.toContain('测试人员须同时满足访问选择器、受众和渠道条件');
  });
});
