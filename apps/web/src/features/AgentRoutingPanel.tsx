import { useEffect, useState } from 'react';
import type { FrozenAgentVersion } from '../data/agent-assembly';
import type { BusinessVersion } from '../data/business-modeling-contract';
import { BusinessTestPublicationClient } from '../data/business-test-publication';
import { capabilityResults, type CapabilityResultRow } from '../data/business-testing';
import { platform } from '../data/service';
import { Skeleton } from '../ui/components';
import { RoutingEvaluationPanel } from './RoutingEvaluationPanel';

/** Whether a frozen version has anything for the routing evaluation to choose between. */
export const hasRoutingTargets = (version: Pick<FrozenAgentVersion, 'capabilities' | 'configuration'>): boolean =>
  version.capabilities.length > 0 || (version.configuration.data_qa_models ?? []).length > 0;

/** The routing evaluation of one frozen agent version: capability names of its business capabilities (may be none) and its 问数 models. */
export function AgentRoutingPanel({ name, version }: { name: string; version: FrozenAgentVersion }) {
  const [loaded, setLoaded] = useState<{ rows: CapabilityResultRow[]; businessVersion?: BusinessVersion }>();
  useEffect(() => {
    let live = true;
    void (async () => {
      const rows: CapabilityResultRow[] = [];
      const businesses = [...new Set(version.capabilities.map(item => item.business_id))];
      let businessVersion: BusinessVersion | undefined;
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
      if (live) setLoaded({ rows, businessVersion });
    })();
    return () => { live = false; };
  }, [version]);
  if (!loaded) return <Skeleton />;
  return <RoutingEvaluationPanel key={version.id} businessName={name} version={version} rows={loaded.rows} businessVersion={loaded.businessVersion} />;
}
