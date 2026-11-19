import { PageHeader } from '../ui/components';
import { AgentTabs } from './BusinessAgentShared';
import { ResourceGraphPanel } from './RealResourceGovernance';
import './business-agent.css';

/** The agent's resource reference graph inside the agent tabs. */
export function AgentReferences({ id }: { id: string }) {
  return <div className="formal-workspace"><PageHeader title="资源引用" description="该智能体引用的业务、知识与模型，以及依赖它的部署。" />
    <AgentTabs id={id} view="references" />
    <ResourceGraphPanel kind="agent" id={id} />
  </div>;
}
