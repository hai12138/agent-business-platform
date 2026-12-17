import { useEffect, useState } from 'react';
import type { FrozenAgentVersion } from '../data/agent-assembly';
import { loadRoutingContext, type RoutingContext } from '../data/routing-context';
import { Skeleton } from '../ui/components';
import { RoutingEvaluationPanel } from './RoutingEvaluationPanel';

/** Whether a frozen version has anything for the routing evaluation to choose between. */
export const hasRoutingTargets = (version: Pick<FrozenAgentVersion, 'capabilities' | 'configuration'>): boolean =>
  version.capabilities.length > 0 || (version.configuration.data_qa_models ?? []).length > 0;

/** The routing evaluation of one frozen agent version: capability names of its business capabilities (may be none) and its 问数 models. */
export function AgentRoutingPanel({ name, version }: { name: string; version: FrozenAgentVersion }) {
  const [loaded, setLoaded] = useState<RoutingContext>();
  useEffect(() => {
    let live = true;
    void loadRoutingContext(version).then(context => { if (live) setLoaded(context); });
    return () => { live = false; };
  }, [version]);
  if (!loaded) return <Skeleton />;
  return <RoutingEvaluationPanel key={version.id} businessName={name} version={version} rows={loaded.rows} businessVersion={loaded.businessVersion} />;
}
