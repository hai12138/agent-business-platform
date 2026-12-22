import { useCallback, useEffect, useRef, useState, type DragEvent, type KeyboardEvent } from 'react';
import { accessToken } from '../data/access';
import { AttachmentClient, type Attachment } from '../data/attachments';
import { ContentClient } from '../data/content';
import { platform } from '../data/service';
import { userError } from '../data/user-display';
import { randomId } from '../data/webcrypto';
import { AttachmentPreview } from './AttachmentPreview';
import { FileMark } from './ChatAttachment';
import './published-composer.css';

/** Enter sends; Shift+Enter and IME composition (including keyCode 229) never send. */
export function shouldSendOnEnter(event: { key: string; shiftKey: boolean; keyCode?: number; nativeEvent?: { isComposing?: boolean } }): boolean {
  return event.key === 'Enter' && !event.shiftKey && !event.nativeEvent?.isComposing && event.keyCode !== 229;
}

export interface Chip { id: string; name: string; state: 'uploading' | 'done' | 'failed'; error?: string; file: File; row?: Attachment }
const MAX_LINES = 8;
async function revisionOf(client: AttachmentClient) {
  const revision = await client.currentRevision();
  if (revision === null) throw new Error('会话版本不可用，请稍后重试');
  return revision;
}

/** Chip state lives in the page so it survives the composer remount when the first attachment creates the conversation. */
export function useComposerChips() {
  const [chips, setChips] = useState<Chip[]>([]);
  const queued = useRef<{ chip: Chip; conversation: string }[]>([]);
  const working = useRef(false);
  return { chips, setChips, queued, working };
}
export type ComposerChips = ReturnType<typeof useComposerChips>;

/** Chips that were uploaded and sent leave the composer; uploading and failed chips stay. */
export const sentChips = (chips: readonly Chip[]) => chips.filter(chip => chip.state === 'done');
export const withoutChips = (chips: readonly Chip[], sent: readonly Chip[]) => chips.filter(chip => !sent.some(item => item.id === chip.id));

/** Only a drag that carries files, onto an enabled composer, may be dropped here; text drags keep their normal behaviour. */
export const acceptsFileDrag = (transfer: { types?: ArrayLike<string> } | null | undefined, disabled: boolean): boolean =>
  !disabled && !!transfer?.types && Array.from(transfer.types).includes('Files');
/** The pointer really left the form (not just moved onto one of its children). */
export const leftTheForm = (form: { contains(node: unknown): boolean }, related: unknown): boolean => !related || !form.contains(related);

export function PublishedComposer({ chipState, text, onText, onSend, running, onStop, disabled, canSend, conversationId, subjectId, ensureConversation, hero, error }: {
  chipState?: ComposerChips; text: string; onText: (value: string) => void; onSend: () => void; running: boolean; onStop: () => void; disabled: boolean; canSend: boolean;
  conversationId: string; subjectId: string; ensureConversation: () => Promise<string>; hero: boolean; error: string;
}) {
  const area = useRef<HTMLTextAreaElement>(null), picker = useRef<HTMLInputElement>(null);
  const ownChips = useComposerChips();
  const { chips, setChips, queued, working } = chipState ?? ownChips;
  const patch = useCallback((id: string, update: Partial<Chip>) => setChips(current => current.map(chip => chip.id === id ? { ...chip, ...update } : chip)), []);

  useEffect(() => {
    const element = area.current;
    if (!element) return;
    element.style.height = 'auto';
    const line = parseFloat(getComputedStyle(element).lineHeight) || 22;
    element.style.height = Math.min(element.scrollHeight, line * MAX_LINES) + 'px';
  }, [text]);

  const drain = useCallback(async () => {
    if (working.current) return;
    working.current = true;
    try {
      for (let job = queued.current.shift(); job; job = queued.current.shift()) {
        const { chip, conversation } = job;
        try {
          const client = new AttachmentClient(platform.http, conversation, subjectId, window.sessionStorage, accessToken);
          const caps = await new ContentClient(platform.http).capabilities();
          await client.upload(chip.file, caps, await revisionOf(client));
          await client.attach(chip.file.name.slice(0, 500));
          const rows = await client.page();
          patch(chip.id, { state: 'done', row: [...rows].reverse().find(row => row.state === 'attached' && row.purpose === chip.file.name.slice(0, 500)) });
        } catch (reason) { patch(chip.id, { state: 'failed', error: userError(reason instanceof Error ? reason.message : '上传未完成') }); }
      }
    } finally { working.current = false; }
  }, [patch, subjectId]);

  const [dragging, setDragging] = useState(false);
  // The local file of a chip, so it previews while uploading or after a failed upload too.
  const [opened, setOpened] = useState<File>();
  const onDragOver = (event: DragEvent<HTMLFormElement>) => {
    if (!acceptsFileDrag(event.dataTransfer, disabled)) return;
    event.preventDefault();
    event.dataTransfer.dropEffect = 'copy';
    setDragging(true);
  };
  const onDragLeave = (event: DragEvent<HTMLFormElement>) => { if (leftTheForm(event.currentTarget, event.relatedTarget)) setDragging(false); };
  const onDrop = (event: DragEvent<HTMLFormElement>) => {
    if (!acceptsFileDrag(event.dataTransfer, disabled)) { setDragging(false); return; }
    event.preventDefault();
    setDragging(false);
    void add(event.dataTransfer.files);
  };

  async function add(files: FileList | null) {
    const picked = [...(files ?? [])];
    if (picked.length === 0) return;
    const added = picked.map(file => ({ id: randomId(), name: file.name, state: 'uploading' as const, file }));
    setChips(current => [...current, ...added]);
    try {
      const conversation = conversationId || await ensureConversation();
      for (const chip of added) queued.current.push({ chip, conversation });
      void drain();
    } catch (reason) { for (const chip of added) patch(chip.id, { state: 'failed', error: userError(reason instanceof Error ? reason.message : '会话未建立') }); }
  }
  function retry(chip: Chip) {
    patch(chip.id, { state: 'uploading', error: undefined });
    void (async () => {
      try { queued.current.push({ chip, conversation: conversationId || await ensureConversation() }); void drain(); }
      catch (reason) { patch(chip.id, { state: 'failed', error: userError(reason instanceof Error ? reason.message : '会话未建立') }); }
    })();
  }
  async function detach(chip: Chip) {
    if (!chip.row || !conversationId) { setChips(current => current.filter(item => item.id !== chip.id)); return; }
    try {
      const client = new AttachmentClient(platform.http, conversationId, subjectId, window.sessionStorage, accessToken);
      await client.remove(chip.row, await revisionOf(client));
      setChips(current => current.filter(item => item.id !== chip.id));
    } catch (reason) { patch(chip.id, { error: userError(reason instanceof Error ? reason.message : '撤销未完成') }); }
  }
  const uploading = chips.some(chip => chip.state === 'uploading');
  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (shouldSendOnEnter({ key: event.key, shiftKey: event.shiftKey, keyCode: event.keyCode, nativeEvent: event.nativeEvent })) { event.preventDefault(); if (canSend && !uploading) onSend(); }
  };
  // The preview sits outside the form: its buttons must never submit a message.
  return <><form className={'pc-root' + (hero ? ' pc-hero' : '') + (dragging ? ' pc-dragging' : '')} onDragEnter={onDragOver} onDragOver={onDragOver} onDragLeave={onDragLeave} onDrop={onDrop} onSubmit={event => { event.preventDefault(); if (canSend && !uploading) onSend(); }}>
    {error && <div className="pc-error" role="alert">{error}</div>}
    <div className="pc-box">
      {dragging && <div className="pc-drop-hint" aria-hidden="true">松开即可上传</div>}
      {chips.length > 0 && <ul className="pc-chips" aria-label="已选附件">{chips.map(chip => <li key={chip.id} className={'pc-chip pc-' + chip.state}>
        {chip.state === 'uploading' && <span className="spinner" aria-label="上传中" />}
        <button type="button" className="pc-open" aria-label={'预览 ' + chip.name} title={chip.name} onClick={() => setOpened(chip.file)}><FileMark file={chip.file} /><span className="pc-name">{chip.name}</span></button>
        {chip.state === 'failed' && <><span className="pc-fail" title={chip.error}>上传失败</span><button type="button" onClick={() => retry(chip)}>重试</button></>}
        {chip.state !== 'uploading' && <button type="button" aria-label={'移除 ' + chip.name} onClick={() => void detach(chip)}>×</button>}
      </li>)}</ul>}
      <textarea ref={area} rows={1} aria-label="消息" value={text} maxLength={4000} placeholder="给智能体发消息" disabled={disabled} onChange={event => onText(event.target.value)} onKeyDown={onKeyDown} />
      <div className="pc-bar">
        <input ref={picker} type="file" multiple hidden onChange={event => { void add(event.target.files); event.target.value = ''; }} />
        <button type="button" className="pc-icon" aria-label="添加附件" title="添加附件" disabled={disabled} onClick={() => picker.current?.click()}>
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="m21 11-8.6 8.6a5 5 0 0 1-7.1-7.1l8.6-8.6a3.4 3.4 0 0 1 4.8 4.8l-8.6 8.6a1.7 1.7 0 0 1-2.4-2.4l7.9-7.9" /></svg>
        </button>
        {running
          ? <button type="button" className="pc-send pc-stop" aria-label="停止" title="停止本轮" onClick={onStop}><svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true"><rect width="12" height="12" rx="2" fill="currentColor" /></svg></button>
          : <button type="submit" className={'pc-send' + (canSend && !uploading ? ' pc-ready' : '')} aria-label="发送" title="发送" disabled={!canSend || uploading}>
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M12 19V5M5 12l7-7 7 7" /></svg></button>}
      </div>
    </div>
  </form>
    <AttachmentPreview blob={opened ?? null} fallbackName={opened?.name ?? ''} onClose={() => setOpened(undefined)} />
  </>;
}

/** Three animated dots; static under reduced motion. */
export function ThinkingDots() {
  return <div className="pc-thinking" role="status" aria-live="polite"><span className="pc-dots" aria-hidden="true"><i /><i /><i /></span>智能体正在思考…</div>;
}
