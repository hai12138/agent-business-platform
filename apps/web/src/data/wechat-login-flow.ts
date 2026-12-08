import type { LoginStateName, LoginView, WechatBinding, WechatClawbotClient } from './wechat-clawbot';

export type FlowStatus = 'idle' | 'starting' | LoginStateName | 'error';
export interface FlowSnapshot { status: FlowStatus; qrContent: string; binding: WechatBinding | null; error: string; refreshes: number }
export const FLOW_TEXT: Record<FlowStatus, string> = {
  idle: '', starting: '正在生成绑定码…', wait: '等待扫码', scanned: '已扫码，请在微信里确认', need_verify_code: '需要验证码',
  expired: '绑定码已过期', binded_redirect: '该微信已绑定过，请换一个微信或先解绑', confirmed: '绑定成功', failed: '绑定没有成功，请重试', error: '操作失败，请稍后再试',
};
type Port = Pick<WechatClawbotClient, 'start' | 'poll' | 'verifyCode'>;

/** One login attempt: polls the server sequentially (one request in flight) until a terminal state. */
export class LoginFlow {
  private snap: FlowSnapshot = { status: 'idle', qrContent: '', binding: null, error: '', refreshes: 0 };
  private attempt = '';
  private generation = 0;
  private timer: ReturnType<typeof setTimeout> | undefined;
  inFlight = 0;
  constructor(
    private readonly client: Port,
    private readonly onChange: (snapshot: FlowSnapshot) => void,
    private readonly options: { enrollmentCode?: string; intervalMs?: number } = {},
  ) {}

  snapshot(): FlowSnapshot { return this.snap; }
  private set(change: Partial<FlowSnapshot>) { this.snap = { ...this.snap, ...change }; this.onChange(this.snap); }

  async start(): Promise<void> {
    this.stop();
    const generation = ++this.generation;
    this.set({ status: 'starting', error: '', binding: null, qrContent: '' });
    try {
      const started = await this.client.start(this.options.enrollmentCode);
      if (generation !== this.generation) return;
      this.attempt = started.attemptId;
      this.set({ status: 'wait', qrContent: started.qrContent });
      this.schedule(generation, 0);
    } catch (reason) {
      if (generation === this.generation) this.set({ status: 'error', error: reason instanceof Error ? reason.message : '' });
    }
  }

  stop(): void { this.generation++; if (this.timer) clearTimeout(this.timer); this.timer = undefined; }

  private schedule(generation: number, delay: number) {
    this.timer = setTimeout(() => void this.tick(generation), delay);
  }

  private async tick(generation: number): Promise<void> {
    if (generation !== this.generation || this.inFlight) return;
    this.inFlight++;
    let view: LoginView | undefined;
    try { view = await this.client.poll(this.attempt); } catch (reason) {
      if (generation === this.generation) this.set({ status: 'error', error: reason instanceof Error ? reason.message : '' });
    } finally { this.inFlight--; }
    if (!view || generation !== this.generation) return;
    this.apply(view);
    if (!['expired', 'binded_redirect', 'confirmed', 'failed'].includes(view.state)) this.schedule(generation, this.options.intervalMs ?? 2000);
  }

  private apply(view: LoginView) {
    if (view.state === 'wait' && view.refreshed && view.qrContent) this.set({ status: 'wait', qrContent: view.qrContent, refreshes: this.snap.refreshes + 1 });
    else this.set({ status: view.state, binding: view.binding ?? this.snap.binding });
  }

  async submitCode(code: string): Promise<void> {
    try { await this.client.verifyCode(this.attempt, code); } catch (reason) { this.set({ error: reason instanceof Error ? reason.message : '验证码没有提交成功' }); return; }
    this.set({ status: 'wait', error: '' });
  }
}
