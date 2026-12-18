import { copyText } from '../data/clipboard';
import { useCallback, useEffect, useState } from 'react';
import { HttpResponseError } from '../data/contracts';
import { formatDateTime } from '../ui/datetime';
import { wechatClient, type CreatedLink, type EnrollmentLink, type WechatClawbotClient } from '../data/wechat-clawbot';
import { Alert, Button, Card, Field, Input, Table } from '../ui/components';
import { WechatQr } from './WechatQr';

type Port = Pick<WechatClawbotClient, 'links' | 'createLink' | 'revoke'>;
export const isLocalHost = (host: string) => ['localhost', '127.0.0.1', '[::1]', '::1'].includes(host.replace(/:\d+$/, ''));
export const CHANNEL_NEEDED = '需要先完成上面发布向导里的“微信渠道”一步（校验、绑定并启用）';
export const CHANNEL_UNDECLARED = '当前版本没有声明微信渠道：请在『装配』页勾选“微信”，冻结新版本并配置测试入口后，再完成发布向导';
export const message = (reason: unknown, declared = true) => {
  if (reason instanceof HttpResponseError && reason.status === 409) return declared ? CHANNEL_NEEDED : CHANNEL_UNDECLARED;
  return reason instanceof Error && reason.message ? reason.message : '操作失败，请稍后再试';
};

/** 微信开通码: administrators hand out one link / QR per agent; only the creation response has the code. */
export function WechatEnrollmentCard({ agentId, client = wechatClient, origin = typeof window === 'undefined' ? '' : window.location.origin, host = typeof window === 'undefined' ? '' : window.location.host, declared = true }: { agentId: string; declared?: boolean; client?: Port; origin?: string; host?: string }) {
  const [links, setLinks] = useState<EnrollmentLink[]>([]);
  const [needChannel, setNeedChannel] = useState(false);
  const [days, setDays] = useState('30'), [created, setCreated] = useState<CreatedLink>(), [error, setError] = useState(''), [busy, setBusy] = useState(false), [copied, setCopied] = useState(false);
  const load = useCallback(async () => { try { setLinks(await client.links(agentId)); setError(''); setNeedChannel(false); } catch (reason) { setNeedChannel(reason instanceof HttpResponseError && reason.status === 409); setError(message(reason, declared)); } }, [client, agentId, declared]);
  useEffect(() => { void load(); }, [load]);
  const url = created ? origin + created.path : '';
  const create = async () => {
    setBusy(true); setError(''); setCopied(false);
    try { setCreated(await client.createLink(agentId, Number(days))); setNeedChannel(false); await load(); } catch (reason) { setNeedChannel(reason instanceof HttpResponseError && reason.status === 409); setError(message(reason, declared)); } finally { setBusy(false); }
  };
  const download = async () => {
    const QRCode = (await import('qrcode')).default;
    const anchor = document.createElement('a');
    anchor.href = await QRCode.toDataURL(url, { width: 480, margin: 2 }); anchor.download = 'wechat-enrollment.png'; anchor.click();
  };
  return <Card title="微信开通码" description="生成后，员工用微信扫码或打开链接，登录平台后绑定自己的微信，并自动对接这个智能体。需要先为它启用并绑定微信渠道。">
    <div className="stack">
      {isLocalHost(host) && <Alert tone="amber">需要平台部署在公网，手机才能打开</Alert>}
      {!declared && <Alert tone="amber">{CHANNEL_UNDECLARED}</Alert>}
      {error && !(!declared && error === CHANNEL_UNDECLARED) && <Alert tone="red">{error}</Alert>}
      <Field label="有效期（天）"><Input type="number" min={1} max={90} value={days} onChange={event => setDays(event.target.value)} /></Field>
      <div className="actions"><Button busy={busy} disabled={busy || needChannel || !declared} onClick={() => void create()}>生成开通码</Button></div>
      {created && <div className="stack"><WechatQr content={url} label="微信开通码二维码" />
        <p><code className="release-address">{url}</code></p>
        <div className="actions"><Button variant="secondary" onClick={() => { void copyText(url).then(setCopied); }}>{copied ? '已复制' : '复制链接'}</Button><Button variant="secondary" onClick={() => void download()}>下载二维码</Button></div>
        <p className="muted">这个开通码只显示一次，有效期至 {formatDateTime(created.expiresAt)}。</p></div>}
      <Table caption="已生成的开通码" rows={links} rowKey={row => row.id} columns={[
        { key: 'created', title: '创建时间', render: row => formatDateTime(row.createdAt) },
        { key: 'expires', title: '有效期至', render: row => formatDateTime(row.expiresAt) },
        { key: 'uses', title: '使用次数', render: row => String(row.uses) },
        { key: 'state', title: '状态', render: row => row.revokedAt ? '已作废' : new Date(row.expiresAt) < new Date() ? '已过期' : '有效' },
        { key: 'action', title: '操作', render: row => row.revokedAt ? null : <Button variant="secondary" onClick={() => { void client.revoke(row.id).then(load, reason => setError(message(reason))); }}>作废</Button> },
      ]} />
    </div>
  </Card>;
}
