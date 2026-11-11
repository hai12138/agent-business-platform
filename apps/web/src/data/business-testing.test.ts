import { describe, expect, it, vi } from 'vitest';
import type { AgentDraft, FrozenAgentVersion } from './agent-assembly';
import type { BusinessVersion } from './business-modeling-contract';
import type { BusinessPublicationItem } from './business-test-publication';
import {
  businessTestStatus, capabilityResults, loadBusinessTestingRow, matchesBusinessQuery, summarizeAgentTest, type BusinessTestingDeps,
} from './business-testing';

const u = (n: number) => 'a9400000-0000-4000-8000-' + String(n).padStart(12, '0');
const version = (revision: number, ids: string[]): BusinessVersion => ({ id: u(50 + revision), business_id: u(1), revision, status: 'Frozen', frozen_at: '2026-11-11T08:00:00Z', blueprint: { capabilities: ids.map((id, i) => ({ id, name: '能力' + i, kind: i === 0 ? 'Action' : 'Query' })) } }) as unknown as BusinessVersion;
const item = (capabilityId: string, publicationId: string, enabled = true): BusinessPublicationItem => ({ candidate: { mapping: { capability_id: capabilityId, operation: 'start' } }, publication: { id: publicationId, test_id: u(900), enabled, published_at: '2026-11-11T09:00:00Z' }, selectable: enabled }) as unknown as BusinessPublicationItem;
const agentVersion = (agent: string, revision: number, publications: string[]): FrozenAgentVersion => ({ id: u(600 + revision), agent_id: agent, revision, configuration: { publication_ids: publications }, capabilities: [] }) as unknown as FrozenAgentVersion;
const agent = (id: string, publications: string[]): AgentDraft => ({ id, revision: 2, configuration: { name: '智能体' + id.slice(-2), publication_ids: publications } }) as unknown as AgentDraft;

describe('status chip rules', () => {
  it('derives unpublished, partial, published and agent tested', () => {
    expect(businessTestStatus({ total: 3, published: 0, agentTested: true })).toBe('unpublished');
    expect(businessTestStatus({ total: 0, published: 0, agentTested: false })).toBe('unpublished');
    expect(businessTestStatus({ total: 3, published: 2, agentTested: true })).toBe('partial');
    expect(businessTestStatus({ total: 3, published: 3, agentTested: false })).toBe('published');
    expect(businessTestStatus({ total: 3, published: 3, agentTested: true })).toBe('agent_tested');
  });
  it('searches by name or id', () => {
    expect(matchesBusinessQuery({ name: '招聘业务', id: u(1) }, '招聘')).toBe(true);
    expect(matchesBusinessQuery({ name: '招聘业务', id: u(1) }, '采购')).toBe(false);
    expect(matchesBusinessQuery({ name: '招聘业务', id: u(1) }, ' ')).toBe(true);
  });
});

describe('capability results', () => {
  it('marks published and unpublished capabilities of the version', () => {
    const rows = capabilityResults(version(3, [u(10), u(11)]), [item(u(10), u(20)), item(u(12), u(21))]);
    expect(rows.map(row => [row.name, row.published, row.enabled])).toEqual([['能力0', true, true], ['能力1', false, false]]);
    expect(rows[0]).toMatchObject({ testId: u(900), operation: 'start' });
  });
});

describe('agent test summary', () => {
  const v = agentVersion(u(30), 2, [u(20)]);
  it('reports not configured, not passed, passed and changed', async () => {
    const config = { id: 'c' };
    const client = { configuration: vi.fn(), availability: vi.fn() };
    client.configuration.mockResolvedValueOnce(null);
    expect((await summarizeAgentTest(agent(u(30), []), [v], client as never)).state).toBe('not_configured');
    client.configuration.mockResolvedValue(config); client.availability.mockResolvedValueOnce(null);
    expect((await summarizeAgentTest(agent(u(30), []), [v], client as never)).state).toBe('not_passed');
    client.availability.mockResolvedValueOnce({ enabled: true, matches: true });
    expect(await summarizeAgentTest(agent(u(30), []), [v], client as never)).toMatchObject({ state: 'passed', availabilityEnabled: true, configured: true });
    client.availability.mockResolvedValueOnce({ enabled: false, matches: false });
    expect((await summarizeAgentTest(agent(u(30), []), [v], client as never)).state).toBe('changed');
    expect((await summarizeAgentTest(agent(u(30), []), [], client as never)).state).toBe('not_configured');
  });
});

describe('overview row aggregation', () => {
  const deps = (over: Partial<BusinessTestingDeps> = {}): BusinessTestingDeps => ({
    versions: async () => [version(2, [u(10), u(11)]), version(3, [u(10), u(11)])],
    publications: { list: async () => [item(u(10), u(20)), item(u(11), u(21))] },
    agents: [agent(u(30), [u(20)]), agent(u(31), [])], agentVersions: { [u(30)]: [agentVersion(u(30), 1, [u(20)])], [u(31)]: [] },
    agentTests: { [u(30)]: { agentId: u(30), name: 'x', configured: true, availabilityEnabled: true, state: 'passed' } },
    ...over,
  });
  it('uses the newest version, counts publications and detects the related agent', async () => {
    const row = await loadBusinessTestingRow({ id: u(1), name: '招聘' }, deps());
    expect(row).toMatchObject({ latest: { revision: 3 }, total: 2, published: 2, passed: 2, agentCount: 1, agentTested: true, status: 'agent_tested' });
  });
  it('is partially published or unpublished from the publication list, and ignores failed agent tests', async () => {
    const partial = await loadBusinessTestingRow({ id: u(1), name: '招聘' }, deps({ publications: { list: async () => [item(u(10), u(20))] }, agentTests: {} }));
    expect(partial).toMatchObject({ published: 1, status: 'partial', agentTested: false });
    const none = await loadBusinessTestingRow({ id: u(1), name: '招聘' }, deps({ publications: { list: async () => [] } }));
    expect(none).toMatchObject({ published: 0, agentCount: 0, status: 'unpublished' });
    const unfrozen = await loadBusinessTestingRow({ id: u(1), name: '招聘' }, deps({ versions: async () => [] }));
    expect(unfrozen).toMatchObject({ total: 0, status: 'unpublished' });
  });
});
