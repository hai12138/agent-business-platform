import { useEffect, useState } from 'react';
import { ENVIRONMENT_TEXT, MyAgentsClient, agentPageHref, type MyAgent } from '../data/my-agents';
import { platform } from '../data/service';
import { Dropdown } from '../ui/components';

export const MY_AGENTS_EMPTY = '暂无可访问的已发布智能体';

/** Dropdown items for the top bar: each accessible published agent opens its page in a new tab. */
export function myAgentItems(agents: readonly MyAgent[] | undefined, open: (url: string) => void) {
  if (!agents?.length) return [{ label: MY_AGENTS_EMPTY, action: () => undefined, disabled: true }];
  return agents.map(agent => ({ label: agent.name + ' · ' + ENVIRONMENT_TEXT[agent.environment], action: () => open(agentPageHref(agent.agentId, 'web')) }));
}

export function MyAgentsMenu() {
  const [agents, setAgents] = useState<MyAgent[]>();
  useEffect(() => {
    let live = true;
    void new MyAgentsClient(platform.http).list('web').then(list => { if (live) setAgents(list); }).catch(() => { if (live) setAgents([]); });
    return () => { live = false; };
  }, []);
  return <Dropdown label="我的智能体" className="my-agents-dropdown" trigger={<span className="topbar-link">我的智能体</span>} items={myAgentItems(agents, url => { window.open(url, '_blank', 'noopener'); })} />;
}
