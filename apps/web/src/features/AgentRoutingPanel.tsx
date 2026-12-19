import { useEffect, useState } from 'react';
import type { FrozenAgentVersion } from '../data/agent-assembly';
import { loadRoutingContext, routingSeedName, type RoutingContext } from '../data/routing-context';
import { Skeleton } from '../ui/components';
import { RoutingEvaluationPanel } from './RoutingEvaluationPanel';

/** Whether a frozen version has anything for the routing evaluation to choose between. */
export const hasRoutingTargets = (version: Pick<FrozenAgentVersion, 'capabilities' | 'configuration'>): boolean =>
  version.capabilities.length > 0 || (version.configuration.data_qa_models ?? []).length > 0;

/** The routing evaluation of one frozen agent version: capability names of its business capabilities (may be none) and its 问数 models. */
/** `name` is the agent's name, used unless the version assembles exactly one business; `context` may be preloaded by the page. */
export function AgentRoutingPanel({ name, version, context }: { name: string; version: FrozenAgentVersion; context?: RoutingContext }) {
  const [fetched, setLoaded] = useState<RoutingContext>();
  const loaded = context ?? fetched;
  useEffect(() => {
    if (context) return;
    let live = true;
    void loadRoutingContext(version).then(next => { if (live) setLoaded(next); });
    return () => { live = false; };
  }, [version, context]);
  if (!loaded) return <Skeleton />;
  return <RoutingEvaluationPanel key={version.id} businessName={routingSeedName(name, loaded)} version={version} rows={loaded.rows} businessVersion={loaded.businessVersion} />;
}
