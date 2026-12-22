import { agentPageHref, type MyAgentChannel } from './my-agents';

export const NO_WORK_AGENT = '没有找到可办理这条工单的智能体，请确认该业务已装配到你可使用的智能体';

/** Where a work item opens: the agent page of the agent that handles it, with the task selected when known. */
export async function resolveWorkHref(
  client: { workAgent(instanceId: string, channel: MyAgentChannel): Promise<string | null> },
  instanceId: string, taskId: string | null | undefined, mobile: boolean,
): Promise<{ href: string } | { error: string }> {
  const channel: MyAgentChannel = mobile ? 'h5' : 'web';
  try {
    const agent = await client.workAgent(instanceId, channel);
    if (agent === null) return { error: NO_WORK_AGENT };
    return { href: agentPageHref(agent, channel, taskId ? { task: taskId } : {}) };
  } catch (reason) {
    return { error: reason instanceof Error && reason.message ? reason.message : '操作失败，请稍后再试' };
  }
}
