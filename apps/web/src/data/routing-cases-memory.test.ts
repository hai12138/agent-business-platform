import { describe, expect, it, vi } from 'vitest';
import type { FrozenAgentVersion } from './agent-assembly';
import type { AgentTestConfiguration } from './agent-runtime-test';
import type { EvaluationListItem } from './routing-evaluation';
import { latestCases, remapCases } from './routing-cases-memory';

const version = (id: string, revision: number, capabilities: [string, string][], models: string[] = []) => ({
  id, agent_id: 'a', revision, configuration: { data_qa_models: models },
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
