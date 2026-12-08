import { useEffect, useState, type ReactNode } from 'react';
import { wechatClient, type Enrollment, type WechatClawbotClient } from '../data/wechat-clawbot';
import { Alert, Card, Skeleton } from '../ui/components';
import { WechatBindFlow } from './WechatBindFlow';

type Port = Pick<WechatClawbotClient, 'enrollment' | 'start' | 'poll' | 'verifyCode'>;
const INVALID = '开通码无效或已过期，请联系管理员';

/** /wechat-bind?code=… — opened from an administrator's enrollment link or QR code. */
export function WechatBindPage({ client = wechatClient, code }: { client?: Port; code?: string }) {
  const given = code ?? new URLSearchParams(window.location.search).get('code') ?? '';
  const [state, setState] = useState<'loading' | 'invalid' | 'ready' | 'done'>(given ? 'loading' : 'invalid');
  const [enrollment, setEnrollment] = useState<Enrollment>();
  useEffect(() => {
    if (!given) return;
    let active = true;
    client.enrollment(given).then(result => { if (!active) return; setEnrollment(result); setState(result.valid ? 'ready' : 'invalid'); }, () => { if (active) setState('invalid'); });
    return () => { active = false; };
  }, [client, given]);
  return <BindPageBody state={state} agentName={enrollment?.agentName ?? ''}>
    <WechatBindFlow client={client} enrollmentCode={given} onConfirmed={() => setState('done')} />
  </BindPageBody>;
}

export type BindPageState = 'loading' | 'invalid' | 'ready' | 'done';
export function BindPageBody({ state, agentName, children }: { state: BindPageState; agentName: string; children?: ReactNode }) {
  return <main className="wechat-bind-page"><Card title="绑定微信">
    {state === 'loading' && <Skeleton rows={2} />}
    {state === 'invalid' && <Alert tone="red">{INVALID}</Alert>}
    {state === 'ready' && <div className="stack"><p>绑定后，你可以在微信里与「{agentName}」交流，并接收业务提醒。</p>{children}</div>}
    {state === 'done' && <Alert tone="green">绑定成功。请在微信里给 Bot 发一条消息，即可开始使用「{agentName}」。</Alert>}
  </Card></main>;
}
