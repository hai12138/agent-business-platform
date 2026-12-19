import type { FrozenAgentVersion } from './agent-assembly';
import type { BusinessVersion } from './business-modeling-contract';
import { BusinessTestPublicationClient } from './business-test-publication';
import { capabilityResults, type CapabilityResultRow } from './business-testing';
import { platform } from './service';
import { seedCapabilities, type EvaluationCase } from './routing-evaluation';
import { planTaskContexts, type TaskContextNeed, type UnresolvedCapability } from './routing-preparation';

/** Everything a routing test of one frozen agent version depends on: the version, its business capabilities
 * (names, kinds, steps) and, for a single-business agent, the exact business version todos are prepared in. */
export interface RoutingContext { version: FrozenAgentVersion; rows: CapabilityResultRow[]; businessVersion?: BusinessVersion; /** Set when every capability of the version belongs to one business. */ businessName?: string }

/** The name that seeds the default test cases: the business's when the version assembles exactly one business, else the agent's. */
export const routingSeedName = (agentName: string, context?: Pick<RoutingContext, 'businessName'>): string => context?.businessName || agentName;

export async function loadRoutingContext(version: FrozenAgentVersion): Promise<RoutingContext> {
  const rows: CapabilityResultRow[] = [];
  const businesses = [...new Set(version.capabilities.map(item => item.business_id))];
  let businessVersion: BusinessVersion | undefined, businessName: string | undefined;
  for (const businessId of businesses) {
    try {
      const wanted = new Set(version.capabilities.filter(item => item.business_id === businessId).map(item => item.business_version_id));
      const versions = await platform.http.businesses.versions(businessId);
      for (const found of versions.filter(item => wanted.has(item.id))) {
        rows.push(...capabilityResults(found, await new BusinessTestPublicationClient(platform.http).list(found)));
        if (businesses.length === 1) businessVersion = found;
      }
    } catch { /* the capability keeps no row and is left out of the targets */ }
  }
  if (businesses.length === 1) businessName = await platform.http.businesses.get(businesses[0]).then(record => record.name, () => undefined);
  return { version, rows, businessVersion, businessName };
}

/** The todos a run of `cases` needs, planned from the scope's own capabilities and steps; a run after a repair
 * therefore plans against the repaired business version, never the one the page opened with. */
export function planForScope(scope: RoutingContext, cases: readonly EvaluationCase[]): { needs: TaskContextNeed[]; unresolved: UnresolvedCapability[] } {
  const target = scope.businessVersion;
  if (!target) return { needs: [], unresolved: [] };
  const nodeOf = (stepName: string) => target.blueprint.workflow?.nodes.find(node => node.name === stepName)?.id ?? null;
  return planTaskContexts(cases, seedCapabilities(scope.version, scope.rows, nodeId => target.blueprint.workflow?.nodes.find(node => node.id === nodeId)?.name ?? null), nodeOf);
}
