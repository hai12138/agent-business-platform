import { describe, expect, it, vi } from 'vitest';
import type { FrozenAgentVersion } from './agent-assembly';
import type { AgentTestConfiguration } from './agent-runtime-test';
import type { EvaluationListItem } from './routing-evaluation';
import { historicalCaseSources, historicalLabel, latestCases, remapCases } from './routing-cases-memory';

const version = (id: string, revision: number, capabilities: [string, string][], models: string[] = [], instruction = '') => ({
  id, agent_id: 'a', revision, configuration: { data_qa_models: models, instruction },
  capabilities: capabilities.map(([publication_id, capability_id]) => ({ publication_id, capability_id, business_id: 'b' })),
}) as unknown as FrozenAgentVersion;
const v12 = version('v12', 12, [['p-new-1', 'c1'], ['p-new-2', 'c2']], ['m1']);
const v13 = version('v13', 13, [['p-old-1', 'c1'], ['p-old-2', 'c2']]);
const run = (id: string, createdAt: string, cases: unknown[], purpose?: string) => ({ run: { id, createdAt, cases, ...(purpose ? { purpose } : {}) } }) as unknown as EvaluationListItem;

describe('carrying cases between agent versions', () => {
  it('follows each capability to its publication in the target, keeps supplements, drops what is gone', () => {
    const carried = remapCases([
      { utterance: '认领', expectedPublicationId: 'p-new-1', followUp: '我要认领', sourceCaseIndex: 4 },
      { utterance: '天气', expectedPublicationId: null },
      { utterance: '问数', expectedPublicationId: null, expectedDataQaModelId: 'm1' },
      { utterance: '未知', expectedPublicationId: 'p-gone' },
    ], v12, v13);
    expect(carried).toEqual({ cases: [{ utterance: '认领', expectedPublicationId: 'p-old-1', followUp: '我要认领' }, { utterance: '天气', expectedPublicationId: null }], dropped: 2 });
  });
});

describe('the cases the table opens with', () => {
  const deps = (runs: Record<string, EvaluationListItem[]>) => ({
    versions: vi.fn(async () => [v12, v13, version('v3', 3, [['p-old-1', 'c1']])]),
    configuration: vi.fn(async (target: FrozenAgentVersion) => ({ id: 'conf-' + target.id }) as AgentTestConfiguration),
    runs: vi.fn(async (configuration: AgentTestConfiguration) => runs[configuration.id] ?? []),
  });
  it('takes the latest ordinary run of the nearest version that has one, carried to the current version', async () => {
    const found = await latestCases(deps({
      'conf-v12': [run('r1', '2026-12-18T00:14:00Z', [{ utterance: '认领', expectedPublicationId: 'p-new-1' }]), run('r2', '2026-12-18T00:20:00Z', [{ utterance: '复测', expectedPublicationId: 'p-new-2' }], 'retest')],
      'conf-v3': [run('r0', '2026-12-17T00:00:00Z', [{ utterance: '旧', expectedPublicationId: 'p-old-1' }])],
    }), v13);
    expect(found).toEqual({ cases: [{ utterance: '认领', expectedPublicationId: 'p-old-1' }], dropped: 0, createdAt: '2026-12-18T00:14:00Z', fromRevision: 12 });
  });
  it('finds nothing when no version has a run', async () => {
    expect(await latestCases(deps({}), v13)).toBeUndefined();
  });
});

describe('after an undone repair', () => {
  // v3 (original) -> v12 (repaired, different publications) -> v13 (undone: same publications as v3)
  const v3 = version('v3', 3, [['p-old-1', 'c1'], ['p-old-2', 'c2']]);
  const v13b = version('v13', 13, [['p-old-1', 'c1'], ['p-old-2', 'c2']]);
  const rewritten = [{ utterance: '改写后', expectedPublicationId: 'p-new-1' }];
  const original = [{ utterance: '原始', expectedPublicationId: 'p-old-1', followUp: '补充说明' }, { utterance: '天气', expectedPublicationId: null }];
  const base = (over: Record<string, unknown> = {}) => ({
    versions: vi.fn(async () => [v3, v12, v13b]),
    configuration: vi.fn(async (target: FrozenAgentVersion) => ({ id: 'conf-' + target.id }) as AgentTestConfiguration),
    runs: vi.fn(async (configuration: AgentTestConfiguration) => ({ 'conf-v12': [run('rerun', '2026-12-18T00:14:00Z', rewritten)] } as Record<string, EvaluationListItem[]>)[configuration.id] ?? []),
    repairSource: vi.fn(async (id: string) => id === 'rerun' ? { baseRunId: 'base', baseAgentVersionId: 'v3' } : undefined),
    readRun: vi.fn(async (id: string) => id === 'base' ? ({ id, createdAt: '2026-12-17T12:31:00Z', cases: original } as never) : undefined),
    ...over,
  });
  it('loads the cases of the test the repair was made from, with their supplements, marked as such', async () => {
    const found = await latestCases(base(), v13b);
    expect(found).toEqual({ cases: original, dropped: 0, createdAt: '2026-12-17T12:31:00Z', fromRevision: 3, fromRepairBase: true });
  });
  it('keeps today\'s behaviour when the repair stands (the current version is the repaired one)', async () => {
    const found = await latestCases(base(), v12);
    expect(found).toMatchObject({ cases: rewritten, fromRevision: 12 });
    expect(found?.fromRepairBase).toBeUndefined();
  });
  it('keeps today\'s behaviour when a later version has a different set than the base', async () => {
    const later = version('v14', 14, [['p-x', 'c9']]);
    const found = await latestCases(base({ versions: vi.fn(async () => [v3, v12, v13b, later]) }), later);
    expect(found?.fromRepairBase).toBeUndefined();
  });
  it.each([
    ['repairSource fails', { repairSource: vi.fn(async () => { throw new Error('x'); }) }],
    ['the base run cannot be read', { readRun: vi.fn(async () => { throw new Error('x'); }) }],
    ['there is no repair source', { repairSource: vi.fn(async () => undefined) }],
  ])('falls back when %s', async (_name, over) => {
    const found = await latestCases(base(over), v13b);
    expect(found?.fromRepairBase).toBeUndefined();
    expect(found?.createdAt).toBe('2026-12-18T00:14:00Z');
  });
});

describe('after an undone instruction-only repair', () => {
  const same: [string, string][] = [['p-old-1', 'c1'], ['p-old-2', 'c2']];
  const v13 = version('v13', 13, same), v14 = version('v14', 14, same, [], '新的说明'), v15 = version('v15', 15, same);
  const rewritten = [{ utterance: '改写后', expectedPublicationId: 'p-old-1' }];
  const original = [{ utterance: '原始', expectedPublicationId: 'p-old-1', followUp: '补充说明' }];
  const deps = () => ({
    versions: vi.fn(async () => [v13, v14, v15]),
    configuration: vi.fn(async (target: FrozenAgentVersion) => ({ id: 'conf-' + target.id }) as AgentTestConfiguration),
    runs: vi.fn(async (configuration: AgentTestConfiguration) => ({ 'conf-v14': [run('rerun', '2026-12-18T00:14:00Z', rewritten)] } as Record<string, EvaluationListItem[]>)[configuration.id] ?? []),
    repairSource: vi.fn(async (id: string) => id === 'rerun' ? { baseRunId: 'base', baseAgentVersionId: 'v13' } : undefined),
    readRun: vi.fn(async (id: string) => id === 'base' ? ({ id, createdAt: '2026-12-17T12:31:00Z', cases: original } as never) : undefined),
  });
  it('loads the base run cases once the instruction is back, though the publications never changed', async () => {
    expect(await latestCases(deps(), v15)).toEqual({ cases: original, dropped: 0, createdAt: '2026-12-17T12:31:00Z', fromRevision: 13, fromRepairBase: true });
  });
  it('keeps today\'s behaviour while the instruction-only repair is the current version', async () => {
    const found = await latestCases(deps(), v14);
    expect(found).toMatchObject({ cases: rewritten, fromRevision: 14 });
    expect(found?.fromRepairBase).toBeUndefined();
  });
});

describe('choosing a historical test', () => {
  it('lists the ordinary runs of the latest five versions newest first with their counts, never retests', async () => {
    const versions = [3, 4, 5, 6, 7, 8, 9].map(revision => version('v' + revision, revision, [['p-' + revision, 'c1']]));
    const withPassed = (item: EvaluationListItem, passed: number) => ({ ...item, summary: { passed } }) as unknown as EvaluationListItem;
    const runs: Record<string, EvaluationListItem[]> = {
      'conf-v9': [withPassed(run('a', '2026-12-17T12:31:00Z', [{ utterance: '1', followUp: 'x' }, { utterance: '2' }]), 1), run('r', '2026-12-17T13:00:00Z', [{ utterance: '复测' }], 'retest')],
      'conf-v8': [withPassed(run('b', '2026-12-18T01:00:00Z', [{ utterance: '1', followUp: 'x' }, { utterance: '2', followUp: 'y' }, { utterance: '3' }]), 3)],
      'conf-v4': [run('old', '2026-12-01T00:00:00Z', [{ utterance: '1' }])],
    };
    const found = await historicalCaseSources({
      versions: async () => versions,
      configuration: async target => ({ id: 'conf-' + target.id }) as AgentTestConfiguration,
      runs: async configuration => runs[configuration.id] ?? [],
    }, versions[6]);
    expect(found.map(item => item.runId)).toEqual(['b', 'a']); // v4 is outside the latest five; the retest is excluded
    expect(found[0]).toMatchObject({ revision: 8, total: 3, withFollowUp: 2, passed: 3 });
    expect(found[1]).toMatchObject({ revision: 9, total: 2, withFollowUp: 1, passed: 1 });
    expect(historicalLabel(found[1], '2026-12-17 12:31')).toBe('2026-12-17 12:31 · 修订 9 · 2 条（1 条带补充）· 通过 1');
  });
  it('lists only versions up to the current one', async () => {
    const versions = [3, 4].map(revision => version('v' + revision, revision, [['p', 'c1']]));
    const found = await historicalCaseSources({
      versions: async () => versions,
      configuration: async target => ({ id: 'conf-' + target.id }) as AgentTestConfiguration,
      runs: async configuration => [run('r-' + configuration.id, '2026-12-18T00:00:00Z', [{ utterance: '1' }])],
    }, versions[0]);
    expect(found.map(item => item.revision)).toEqual([3]);
  });
});
