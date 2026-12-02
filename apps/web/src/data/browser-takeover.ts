import { DataError } from './contracts';
import { platformId } from './access';
import { HttpRepository } from './http';

interface Port { request(path: string, method?: string, body?: unknown): Promise<unknown> }
const http = new HttpRepository(import.meta.env.VITE_API_BASE_URL ?? '/api');

export interface Viewport { width: number; height: number }
export interface Takeover { id: string; state: 'open' | 'ended'; reason: string; endReason: string | null; viewport: Viewport }
export interface Frame { seq: number; src: string; width: number; height: number }
export type TakeoverKey = 'Enter' | 'Tab' | 'Backspace' | 'Escape' | 'ArrowUp' | 'ArrowDown' | 'ArrowLeft' | 'ArrowRight';
export const takeoverKeys: { key: TakeoverKey; label: string }[] = [
  { key: 'Enter', label: '回车' }, { key: 'Tab', label: 'Tab' }, { key: 'Backspace', label: '退格' }, { key: 'Escape', label: 'Esc' },
  { key: 'ArrowUp', label: '↑' }, { key: 'ArrowDown', label: '↓' }, { key: 'ArrowLeft', label: '←' }, { key: 'ArrowRight', label: '→' },
];

const invalid = () => new DataError('validation', '人工接管的响应不符合约定');
export const MAX_DRAG_POINTS = 200;
export const CLICK_SLOP = 5;
export const MAX_WHEEL = 2000;

export function decodeTakeover(value: unknown): Takeover {
  if (!value || typeof value !== 'object') throw invalid();
  const row = value as Record<string, unknown>;
  const viewport = row.viewport as Record<string, unknown> | undefined;
  if (typeof row.id !== 'string' || (row.state !== 'open' && row.state !== 'ended') || typeof viewport?.width !== 'number' || typeof viewport?.height !== 'number') throw invalid();
  return { id: platformId(row.id), state: row.state, reason: String(row.reason ?? ''), endReason: typeof row.end_reason === 'string' ? row.end_reason : null, viewport: { width: viewport.width, height: viewport.height } };
}
export function decodeFrame(value: unknown): Frame {
  if (!value || typeof value !== 'object') throw invalid();
  const row = value as Record<string, unknown>;
  const image = row.image_base64;
  if (typeof image !== 'string' || !/^[A-Za-z0-9+/=]+$/.test(image) || (row.media_type !== 'image/jpeg' && row.media_type !== 'image/png') || typeof row.seq !== 'number') throw invalid();
  return { seq: row.seq, src: 'data:' + row.media_type + ';base64,' + image, width: Number(row.width), height: Number(row.height) };
}

const path = (id: string, tail = '') => '/browser-takeovers/' + platformId(id) + tail;
export const loadTakeover = async (id: string, port: Port = http) => decodeTakeover(await port.request(path(id)));
export const loadFrame = async (id: string, port: Port = http) => decodeFrame(await port.request(path(id, '/frame')));
export const endTakeover = async (id: string, port: Port = http) => decodeTakeover(await port.request(path(id, '/end'), 'POST', {}));

export type TakeoverInput =
  | { kind: 'click'; payload: { x: number; y: number } }
  | { kind: 'drag'; payload: { points: { x: number; y: number; t: number }[] } }
  | { kind: 'wheel'; payload: { x: number; y: number; dx: number; dy: number } }
  | { kind: 'key'; payload: { key: TakeoverKey } }
  | { kind: 'text'; text: string };
/** Typed text goes to the platform only (encrypted there, never logged). */
export async function sendInput(id: string, input: TakeoverInput, port: Port = http): Promise<void> {
  await port.request(path(id, '/input'), 'POST', input.kind === 'text' ? { kind: 'text', text: input.text } : { kind: input.kind, payload: input.payload });
}

export interface Rect { left: number; top: number; width: number; height: number }
export interface PointerSample { clientX: number; clientY: number; time: number }

const clamp = (value: number, low: number, high: number) => Math.min(high, Math.max(low, value));
/** A pointer position over the scaled image, in page CSS pixels. */
export function toPagePoint(clientX: number, clientY: number, rect: Rect, viewport: Viewport): { x: number; y: number } {
  const width = rect.width || 1, height = rect.height || 1;
  return {
    x: Math.round(clamp(((clientX - rect.left) / width) * viewport.width, 0, viewport.width) * 10) / 10,
    y: Math.round(clamp(((clientY - rect.top) / height) * viewport.height, 0, viewport.height) * 10) / 10,
  };
}

/** One press-move-release becomes a click (barely moved) or one drag gesture with the user's own timing. */
export function gestureFromPointer(samples: PointerSample[], rect: Rect, viewport: Viewport): TakeoverInput | undefined {
  if (samples.length === 0) return undefined;
  const first = samples[0], last = samples[samples.length - 1];
  const moved = Math.max(...samples.map(sample => Math.hypot(sample.clientX - first.clientX, sample.clientY - first.clientY)));
  if (samples.length < 2 || moved <= CLICK_SLOP) return { kind: 'click', payload: toPagePoint(first.clientX, first.clientY, rect, viewport) };
  let chosen = samples;
  if (samples.length > MAX_DRAG_POINTS) {
    const step = (samples.length - 1) / (MAX_DRAG_POINTS - 1);
    chosen = Array.from({ length: MAX_DRAG_POINTS }, (_, index) => samples[Math.round(index * step)]);
    chosen[chosen.length - 1] = last;
  }
  let previous = 0;
  const points = chosen.map(sample => {
    previous = Math.max(previous, Math.round(sample.time - first.time));
    return { ...toPagePoint(sample.clientX, sample.clientY, rect, viewport), t: previous };
  });
  return { kind: 'drag', payload: { points } };
}

export function wheelInput(event: { clientX: number; clientY: number; deltaX: number; deltaY: number }, rect: Rect, viewport: Viewport): TakeoverInput {
  return { kind: 'wheel', payload: { ...toPagePoint(event.clientX, event.clientY, rect, viewport), dx: clamp(Math.round(event.deltaX), -MAX_WHEEL, MAX_WHEEL), dy: clamp(Math.round(event.deltaY), -MAX_WHEEL, MAX_WHEEL) } };
}

export const takeoverEndLabels: Record<string, string> = { user: '已交还智能体', context_reclaimed: '浏览器已被回收，接管已结束' };
