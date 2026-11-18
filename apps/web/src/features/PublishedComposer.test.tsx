import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import page from './PublishedAgentPage.tsx?raw';
import composerSource from './PublishedComposer.tsx?raw';
import { PublishedComposer, ThinkingDots, shouldSendOnEnter } from './PublishedComposer';

const props = { text: '', onText: () => undefined, onSend: () => undefined, running: false, onStop: () => undefined, disabled: false, canSend: false, conversationId: '', subjectId: 's', ensureConversation: async () => 'c', hero: true, error: '' };

describe('Enter handling', () => {
  it('sends on a plain Enter only', () => {
    expect(shouldSendOnEnter({ key: 'Enter', shiftKey: false })).toBe(true);
    expect(shouldSendOnEnter({ key: 'Enter', shiftKey: true })).toBe(false);
    expect(shouldSendOnEnter({ key: 'a', shiftKey: false })).toBe(false);
  });
  it('never sends while an IME composition is active', () => {
    expect(shouldSendOnEnter({ key: 'Enter', shiftKey: false, nativeEvent: { isComposing: true } })).toBe(false);
    expect(shouldSendOnEnter({ key: 'Enter', shiftKey: false, keyCode: 229 })).toBe(false);
  });
});

describe('composer rendering', () => {
  it('has the paperclip, the Chinese placeholder and a disabled send when empty', () => {
    const out = renderToStaticMarkup(<PublishedComposer {...props} />);
    expect(out).toContain('aria-label="添加附件"');
    expect(out).toContain('placeholder="给智能体发消息"');
    expect(out).toMatch(/aria-label="发送"[^>]*disabled/);
    expect(out).not.toContain('取消本轮');
  });
  it('turns the send button into a stop button while a turn runs', () => {
    const out = renderToStaticMarkup(<PublishedComposer {...props} running />);
    expect(out).toContain('aria-label="停止"');
    expect(out).not.toContain('aria-label="发送"');
  });
  it('shows an inline error and the thinking indicator text', () => {
    expect(renderToStaticMarkup(<PublishedComposer {...props} error="发送失败" />)).toContain('发送失败');
    expect(renderToStaticMarkup(<ThinkingDots />)).toContain('智能体正在思考…');
  });
  it('uploads through the existing attachment client and offers removal through its remove call', () => {
    expect(composerSource).toContain('client.upload(chip.file, caps');
    expect(composerSource).toContain('client.attach(');
    expect(composerSource).toContain('client.remove(chip.row');
    expect(page).not.toContain('ConversationAttachments');
  });
});

describe('published page send flow', () => {
  it('shows the pending-opening banner only for an uncertain failure or a record read at load', () => {
    const sets = page.match(/setPendingOpening\(([^)]*)\)/g) ?? [];
    expect(sets.filter(call => call.includes('pending)') && !call.includes('undefined'))).toHaveLength(1);
    expect(page).toContain('if (agentWriteUncertain(reason)) setPendingOpening(pending);');
    expect(page).toContain('setPendingOpening(pending && pending.agent === agent.agentId ? pending : undefined)');
    expect(page).not.toMatch(/journal\.begin\(pending\); setPendingOpening/);
  });
  it('adds the message optimistically, clears the composer and restores both on a definite failure', () => {
    expect(page).toContain('setOptimistic(message); setText(\'\');');
    expect(page).toContain('setOptimistic(undefined); setText(message);');
    expect(page).toContain('if (count > baseline.current) setOptimistic(undefined)');
  });
});

describe('streaming preview wiring', () => {
  it('starts the preview after a successful send, falls back silently, reads the session view once at turn_end and loads only the first task page automatically', () => {
    expect(page).toContain('startPreview(id, turn.id)');
    expect(page).toContain('void runtime.sessionView(id, turnId).then(view => setFinalView({ turnId, view }))');
    expect(page).toContain('window.setTimeout(() => setListReload(value => value + 1), 2000)');
    expect(page).toContain('加载更多待办');
    expect(page).toContain('if (!taskCursor || runningRef.current) return;');
    expect(page).toContain('previewAbort.current?.abort()');
  });
});

describe('a second page opening a conversation', () => {
  it('keeps the text and says another page is opening, instead of the journal wording', () => {
    expect(page).toContain("export const OTHER_PAGE_OPENING_TEXT = '另一个页面正在新建对话，请稍候再发送'");
    expect(page).toContain("reason instanceof DataError && reason.code === 'conflict' ? new Error(OTHER_PAGE_OPENING_TEXT)");
    expect(page).toContain('setOptimistic(undefined); setText(message);');
  });
});
