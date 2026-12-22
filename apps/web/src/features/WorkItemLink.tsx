import { useState } from 'react';
import { MyAgentsClient } from '../data/my-agents';
import { platform } from '../data/service';
import { resolveWorkHref } from '../data/work-link';
import { Button } from '../ui/components';
import { navigate } from '../ui/router';

/** 查看工单: resolves the agent that handles the work item when clicked, then opens its page on that item. */
export function WorkItemLink({ instanceId, taskId, mobile, onNavigate, onFailure }: { instanceId: string; taskId?: string | null; mobile: boolean; onNavigate: () => void; onFailure: (message: string) => void }) {
  const [busy, setBusy] = useState(false);
  const open = async () => {
    setBusy(true); onFailure('');
    const result = await resolveWorkHref(new MyAgentsClient(platform.http), instanceId, taskId, mobile);
    setBusy(false);
    if ('href' in result) { onNavigate(); navigate(result.href); } else onFailure(result.error);
  };
  return <Button variant="secondary" disabled={busy} onClick={() => void open()}>查看工单</Button>;
}
