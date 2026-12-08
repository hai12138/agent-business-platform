import { useEffect, useRef, useState } from 'react';
import { FLOW_TEXT, LoginFlow, type FlowSnapshot } from '../data/wechat-login-flow';
import { wechatClient, type WechatBinding, type WechatClawbotClient } from '../data/wechat-clawbot';
import { Alert, Button, Field, Input } from '../ui/components';
import { WechatQr } from './WechatQr';

/** The ClawBot login: a QR of the personal bind code, an "open in WeChat" link and the status. */
export function WechatBindFlow({ client = wechatClient, enrollmentCode, intervalMs, onConfirmed }: { client?: Pick<WechatClawbotClient, 'start' | 'poll' | 'verifyCode'>; enrollmentCode?: string; intervalMs?: number; onConfirmed?: (binding: WechatBinding) => void }) {
  const [snap, setSnap] = useState<FlowSnapshot>({ status: 'idle', qrContent: '', binding: null, error: '', refreshes: 0 });
  const [code, setCode] = useState('');
  const flow = useRef<LoginFlow | null>(null);
  const confirmed = useRef(onConfirmed);
  confirmed.current = onConfirmed;
  const begin = () => {
    flow.current?.stop();
    flow.current = new LoginFlow(client, next => { setSnap(next); if (next.status === 'confirmed' && next.binding) confirmed.current?.(next.binding); }, { enrollmentCode, intervalMs });
    void flow.current.start();
  };
  useEffect(() => () => flow.current?.stop(), []);
  const busy = snap.status === 'starting';
  const live = ['wait', 'scanned', 'need_verify_code'].includes(snap.status);
  return <div className="stack wechat-flow">
    {snap.status === 'idle' && <Button onClick={begin}>生成绑定码</Button>}
    {busy && <p>{FLOW_TEXT.starting}</p>}
    {live && snap.qrContent && <div className="stack">
      <WechatQr content={snap.qrContent} label="微信绑定码" />
      <p><a className="button button-secondary" href={snap.qrContent} target="_blank" rel="noreferrer">在微信中打开</a></p>
      <p role="status">{FLOW_TEXT[snap.status]}</p>
      <p className="muted">用微信扫描二维码，或在手机微信里点击“在微信中打开”。</p>
    </div>}
    {snap.status === 'need_verify_code' && <div className="stack"><Field label="验证码" hint="微信里显示的 4 到 8 位数字"><Input inputMode="numeric" maxLength={8} value={code} onChange={event => setCode(event.target.value.replace(/\D/g, ''))} /></Field>
      <Button disabled={code.length < 4} onClick={() => { void flow.current?.submitCode(code).then(() => setCode('')); }}>提交验证码</Button></div>}
    {snap.status === 'expired' && <><Alert tone="amber">{FLOW_TEXT.expired}</Alert><Button onClick={begin}>刷新绑定码</Button></>}
    {snap.status === 'binded_redirect' && <Alert tone="amber">{FLOW_TEXT.binded_redirect}</Alert>}
    {snap.status === 'failed' && <><Alert tone="red">{FLOW_TEXT.failed}</Alert><Button onClick={begin}>重试</Button></>}
    {snap.status === 'error' && <><Alert tone="red">{snap.error || FLOW_TEXT.error}</Alert><Button onClick={begin}>重试</Button></>}
    {snap.status === 'confirmed' && <Alert tone="green">{FLOW_TEXT.confirmed}</Alert>}
    {snap.error && snap.status !== 'error' && <Alert tone="red">{snap.error}</Alert>}
  </div>;
}
