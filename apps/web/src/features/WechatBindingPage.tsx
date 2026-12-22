import { useCallback, useEffect, useState } from 'react';
import { formatDateTime } from '../ui/datetime';
import { wechatClient, type SelectableAgent, type WechatBinding, type WechatClawbotClient } from '../data/wechat-clawbot';
import { Alert, Button, Card, Field, Modal, PageHeader, Select, Skeleton, Status } from '../ui/components';
import { WechatBindFlow } from './WechatBindFlow';

type Port = Pick<WechatClawbotClient, 'binding' | 'agents' | 'setAgent' | 'unbind' | 'start' | 'poll' | 'verifyCode'>;
const message = (reason: unknown) => reason instanceof Error && reason.message ? reason.message : '操作失败，请稍后再试';

export function BindingStatus({ binding }: { binding: WechatBinding }) {
  const active = binding.state === 'active';
  return <>
    {!active && binding.notice?.kind === 'rebound' && <Alert tone="amber">{'你的微信已改绑到其他平台账号（' + formatDateTime(binding.notice.at) + '），如需在本账号继续使用，请重新绑定。'}</Alert>}
    <p><Status value={active ? '已绑定' : '未绑定'} />{active && <> · Bot {binding.bot} · 最近消息 {binding.lastInboundAt ? formatDateTime(binding.lastInboundAt) : '暂无'}</>}</p>
    {active && (binding.pushReady ? <p>提醒推送就绪。</p> : <Alert tone="amber">请先给 Bot 发一条消息，才能接收提醒。</Alert>)}
    {active && binding.pausedUntil && <p className="muted">收消息暂停到 {formatDateTime(binding.pausedUntil)}</p>}
  </>;
}

/** 我的微信：绑定状态、当前对接的智能体、绑定与解绑。 */
export function WechatBindingPage({ client = wechatClient }: { client?: Port }) {
  const [binding, setBinding] = useState<WechatBinding>();
  const [agents, setAgents] = useState<SelectableAgent[]>([]);
  const [error, setError] = useState(''), [binding_, setBinding_] = useState(false), [confirmUnbind, setConfirmUnbind] = useState(false), [busy, setBusy] = useState(false);
  const load = useCallback(async () => {
    try { const [next, list] = await Promise.all([client.binding(), client.agents()]); setBinding(next); setAgents(list); setError(''); } catch (reason) { setError(message(reason)); }
  }, [client]);
  useEffect(() => { void load(); }, [load]);
  const run = async (action: () => Promise<unknown>) => { setBusy(true); setError(''); try { await action(); await load(); } catch (reason) { setError(message(reason)); } finally { setBusy(false); } };
  if (!binding) return <><PageHeader title="绑定微信" description="把微信 ClawBot 绑定到你的账号，在微信里与智能体交流并接收业务提醒。" />{error ? <Alert tone="red">{error}</Alert> : <Skeleton />}</>;
  const active = binding.state === 'active';
  return <><PageHeader title="绑定微信" description="把微信 ClawBot 绑定到你的账号，在微信里与智能体交流并接收业务提醒。" />
    {error && <Alert tone="red">{error}</Alert>}
    <Card title="绑定状态">
      <div className="stack">
        <BindingStatus binding={binding} />
        <div className="actions">
          <Button disabled={busy || binding_} onClick={() => setBinding_(true)}>{active ? '重新绑定' : '绑定微信'}</Button>
          {active && <Button variant="secondary" disabled={busy} onClick={() => setConfirmUnbind(true)}>解绑</Button>}
        </div>
      </div>
    </Card>
    {binding_ && <Card title="扫码绑定"><WechatBindFlow client={client} onConfirmed={() => { setBinding_(false); void load(); }} /></Card>}
    {active && <Card title="当前对接的智能体">
      <Field label="智能体" hint="微信里发来的文字会交给它；也可以在微信里回复“智能体列表”“切换 名称”。">
        <Select value={binding.currentAgentId ?? ''} disabled={busy} onChange={event => void run(() => client.setAgent(event.target.value || null))}>
          <option value="">未选择</option>{agents.map(agent => <option key={agent.id} value={agent.id}>{agent.name}</option>)}
        </Select></Field>
      {!agents.length && <p className="muted">暂时没有可对接的智能体，请联系管理员开通。</p>}
    </Card>}
    <Modal open={confirmUnbind} title="解绑微信" onClose={() => setConfirmUnbind(false)} footer={<><Button variant="secondary" onClick={() => setConfirmUnbind(false)}>取消</Button><Button onClick={() => { setConfirmUnbind(false); void run(() => client.unbind()); }}>确认解绑</Button></>}>
      <p>解绑后，微信里的消息不再交给智能体，也不会再收到业务提醒。站内通知不受影响。</p>
    </Modal>
  </>;
}
