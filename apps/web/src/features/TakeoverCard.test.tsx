import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';
import { decodeFrame, decodeTakeover, endTakeover, gestureFromPointer, loadFrame, loadTakeover, sendInput, takeoverKeys, toPagePoint, wheelInput, type Takeover } from '../data/browser-takeover';
import type { ConversationRuntimeClient, SessionTurnView } from '../data/conversation-runtime';
import { TakeoverCard, TakeoverView, type TakeoverViewProps } from './TakeoverCard';
import { SessionTurnCards } from './SessionTurnCards';

const id = 'e1000000-0000-4000-8000-000000000001';
const viewport = { width: 1280, height: 800 };
const rect = { left: 100, top: 50, width: 640, height: 400 }; // the page shown at half size
const open: Takeover = { id, state: 'open', reason: '出现滑块验证', endReason: null, viewport };
const noop = () => undefined;
const frame = { seq: 3, src: 'data:image/jpeg;base64,AAAA', width: 1280, height: 800 };
const view = (takeover: Partial<Takeover>, over: Partial<TakeoverViewProps> = {}) => renderToStaticMarkup(<TakeoverView takeover={{ ...open, ...takeover }} frame={frame} error="" text="" busy={false} onText={noop} onSendText={noop} onKey={noop} onEnd={noop} {...over} />);

describe('pointer to gesture mapping', () => {
  it('maps a point over the scaled image to page pixels and clamps it', () => {
    expect(toPagePoint(100, 50, rect, viewport)).toEqual({ x: 0, y: 0 });
    expect(toPagePoint(420, 250, rect, viewport)).toEqual({ x: 640, y: 400 });
    expect(toPagePoint(740, 450, rect, viewport)).toEqual({ x: 1280, y: 800 });
    expect(toPagePoint(-50, 9999, rect, viewport)).toEqual({ x: 0, y: 800 });
  });
  it('turns a barely moved press into one click', () => {
    expect(gestureFromPointer([{ clientX: 200, clientY: 150, time: 10 }], rect, viewport)).toEqual({ kind: 'click', payload: { x: 200, y: 200 } });
    const jitter = [{ clientX: 200, clientY: 150, time: 10 }, { clientX: 203, clientY: 152, time: 40 }, { clientX: 201, clientY: 150, time: 90 }];
    expect(gestureFromPointer(jitter, rect, viewport)?.kind).toBe('click');
    expect(gestureFromPointer([], rect, viewport)).toBeUndefined();
  });
  it('turns a real movement into one drag that keeps the path and the user\'s timing', () => {
    const samples = Array.from({ length: 6 }, (_, index) => ({ clientX: 110 + index * 40, clientY: 100, time: 1000 + index * 35 }));
    const gesture = gestureFromPointer(samples, rect, viewport);
    expect(gesture).toEqual({ kind: 'drag', payload: { points: [
      { x: 20, y: 100, t: 0 }, { x: 100, y: 100, t: 35 }, { x: 180, y: 100, t: 70 }, { x: 260, y: 100, t: 105 }, { x: 340, y: 100, t: 140 }, { x: 420, y: 100, t: 175 },
    ] } });
  });
  it('keeps timestamps non-decreasing and caps very long paths while keeping both ends', () => {
    const samples = Array.from({ length: 1000 }, (_, index) => ({ clientX: 100 + index * 0.5, clientY: 60, time: 5000 + (index === 500 ? 1 : index * 2) }));
    const gesture = gestureFromPointer(samples, rect, viewport);
    expect(gesture?.kind).toBe('drag');
    const points = (gesture as { payload: { points: { x: number; t: number }[] } }).payload.points;
    expect(points.length).toBeLessThanOrEqual(200);
    expect(points[0].t).toBe(0);
    expect(points[points.length - 1].x).toBe(toPagePoint(samples[999].clientX, 60, rect, viewport).x);
    for (let index = 1; index < points.length; index += 1) expect(points[index].t).toBeGreaterThanOrEqual(points[index - 1].t);
  });
  it('maps wheel input to page coordinates and bounds the delta', () => {
    expect(wheelInput({ clientX: 420, clientY: 250, deltaX: 0, deltaY: 120 }, rect, viewport)).toEqual({ kind: 'wheel', payload: { x: 640, y: 400, dx: 0, dy: 120 } });
    expect(wheelInput({ clientX: 100, clientY: 50, deltaX: -9000, deltaY: 9000 }, rect, viewport)).toMatchObject({ payload: { dx: -2000, dy: 2000 } });
  });
});

describe('takeover card', () => {
  it('shows the live image, the typing controls and the hand-back button while open', () => {
    const html = view({});
    expect(html).toContain('人工接管浏览器');
    expect(html).toContain('出现滑块验证');
    expect(html).toContain('alt="沙箱浏览器的实时画面"');
    expect(html).toContain('实时画面，约每秒刷新');
    expect(html).toContain('交还智能体');
    expect(html).toContain('发送文字');
    for (const key of takeoverKeys) expect(html).toContain('>' + key.label + '<');
  });
  it('is disabled after the takeover ended', () => {
    const user = view({ state: 'ended', endReason: 'user' });
    expect(user).toContain('已交还智能体');
    expect(user).toContain('接管已结束，画面不再刷新');
    expect(user).not.toContain('交还智能体</button>');
    expect(user).not.toContain('发送文字');
    expect(view({ state: 'ended', endReason: 'context_reclaimed' })).toContain('浏览器已被回收');
  });
  it('waits for the first frame and sends typed text only through the text control', () => {
    expect(renderToStaticMarkup(<TakeoverView takeover={open} error="" text="" busy={false} onText={noop} onSendText={noop} onKey={noop} onEnd={noop} />)).toContain('正在获取实时画面');
    expect(view({}, { text: 'abc' })).toContain('value="abc"');
    expect(renderToStaticMarkup(<TakeoverCard takeoverId={id} />)).toContain('正在读取接管状态');
  });
  it('is chosen by the session cards for takeover items', () => {
    const item = { kind: 'tool', toolName: 'browser_handoff', capabilityName: '浏览器操作', toolKind: 'Action', status: 'ok', result: { takeover_id: id, state: 'open', takeover: true } } as SessionTurnView['items'][number];
    const html = renderToStaticMarkup(<SessionTurnCards view={{ isSession: true, runStatus: 'completed', items: [item] }} runtime={{} as ConversationRuntimeClient} busy={false} canCancel={false} onCancel={noop} onConfirmed={noop} />);
    expect(html).toContain('正在读取接管状态');
  });
});

describe('takeover data', () => {
  it('decodes strictly', () => {
    expect(() => decodeTakeover(null)).toThrow();
    expect(() => decodeTakeover({ id, state: 'weird', viewport })).toThrow();
    expect(() => decodeFrame({ image_base64: '<x>', media_type: 'image/jpeg', seq: 1 })).toThrow();
    expect(() => decodeFrame({ image_base64: 'AAAA', media_type: 'text/html', seq: 1 })).toThrow();
    expect(decodeFrame({ image_base64: 'AAAA', media_type: 'image/jpeg', seq: 2, width: 1280, height: 800 }).src).toBe('data:image/jpeg;base64,AAAA');
    expect(decodeTakeover({ id, state: 'ended', reason: 'r', end_reason: 'user', viewport }).endReason).toBe('user');
  });
  it('reads state and frames, ends it, and sends text only in the text field', async () => {
    const request = vi.fn().mockResolvedValue({ id, state: 'open', reason: 'r', viewport, image_base64: 'AAAA', media_type: 'image/jpeg', seq: 1, width: 1280, height: 800 });
    await loadTakeover(id, { request });
    await loadFrame(id, { request });
    await endTakeover(id, { request });
    await sendInput(id, { kind: 'text', text: '493817' }, { request });
    await sendInput(id, { kind: 'click', payload: { x: 1, y: 2 } }, { request });
    await sendInput(id, { kind: 'key', payload: { key: 'Enter' } }, { request });
    expect(request.mock.calls.map(call => call.slice(0, 2))).toEqual([
      ['/browser-takeovers/' + id], ['/browser-takeovers/' + id + '/frame'], ['/browser-takeovers/' + id + '/end', 'POST'],
      ['/browser-takeovers/' + id + '/input', 'POST'], ['/browser-takeovers/' + id + '/input', 'POST'], ['/browser-takeovers/' + id + '/input', 'POST'],
    ]);
    expect(request.mock.calls[3][2]).toEqual({ kind: 'text', text: '493817' });
    expect(request.mock.calls[4][2]).toEqual({ kind: 'click', payload: { x: 1, y: 2 } });
  });
});
