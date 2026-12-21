import { describe, expect, it } from 'vitest';
import type { FrozenAgentVersion } from '../data/agent-assembly';
import type { CapabilityResultRow } from '../data/business-testing';
import checklistSource from './PreReleaseChecklist.tsx?raw';
import { firstQueryName } from './PreReleaseChecklist';
import detailSource from './BusinessTestingDetail.tsx?raw';
import releaseSource from './RealReleaseCenter.tsx?raw';
import runtimeSource from './RealAgentRuntimeTest.tsx?raw';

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
