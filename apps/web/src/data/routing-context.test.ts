import { describe, expect, it } from 'vitest';
import type { FrozenAgentVersion } from './agent-assembly';
import type { BusinessVersion } from './business-modeling-contract';
import type { CapabilityResultRow } from './business-testing';
import { planForScope, type RoutingContext } from './routing-context';

const row = (capabilityId: string, name: string): CapabilityResultRow => ({ capabilityId, name, kind: 'Action', published: true, enabled: true, testId: null, publishedAt: null, operation: 'task_action' });
const business = (id: string, node: string) => ({ id, business_id: 'b1', blueprint: { workflow: { nodes: [{ id: node, name: '总经办审核', kind: 'human_task' }] } } }) as unknown as BusinessVersion;
const scope = (publication: string, capability: string, businessVersion: string, node: string): RoutingContext => ({
  version: { capabilities: [{ publication_id: publication, capability_id: capability, business_id: 'b1', business_version_id: businessVersion }] } as unknown as FrozenAgentVersion,
  rows: [row(capability, '办理「总经办审核」·认领')], businessVersion: business(businessVersion, node),
});

describe('the todos a run needs, per test scope', () => {
  const before = scope('p-old', 'c-old', 'bv-old', 'n-old'), after = scope('p-new', 'c-new', 'bv-new', 'n-new');
  const repairedCases = [{ utterance: '我认领总经办审核这个待办', expectedPublicationId: 'p-new' }];
  it('plans the repaired cases against the repaired business version', () => {
    expect(planForScope(after, repairedCases).needs).toEqual([{ key: 'n-new:unclaimed', nodeId: 'n-new', stepName: '总经办审核', state: 'unclaimed', actions: ['claim'], publicationIds: ['p-new'] }]);
  });
  it('the scope the page opened with knows none of the repaired capabilities (the 1.2.22 failure)', () => {
    expect(planForScope(before, repairedCases).needs).toEqual([]);
  });
  it('a scope without a single business version plans nothing', () => {
    expect(planForScope({ ...after, businessVersion: undefined }, repairedCases)).toEqual({ needs: [], unresolved: [] });
  });
});
