import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import page from './PublishedAgentPage.tsx?raw';
import composerSource from './PublishedComposer.tsx?raw';
import { PublishedComposer, ThinkingDots, acceptsFileDrag, leftTheForm, shouldSendOnEnter } from './PublishedComposer';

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
    expect(page).toContain('message.turnId === sent');
    expect(page).toContain('optimisticTurn.current = turn.id;');
    expect(page).not.toContain('baseline.current');
    expect(page).not.toContain('loadedCount');
    expect(page).not.toContain('count > ');
  });
});

describe('streaming preview wiring', () => {
  it('starts the preview after a successful send, falls back silently, reads the session view once at turn_end and loads only the first task page automatically', () => {
    expect(page).toContain('startPreview(id, turn.id)');
    expect(page).toContain('runtime.sessionView(id, turnId)');
    expect(page).toContain('window.setTimeout(() => setListReload(value => value + 1), 2000)');
    expect(page).toContain('加载更多待办');
    expect(page).toContain('if (!taskCursor || runningRef.current || loadingTasks.current) return;');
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

describe('no refresh or jump on send and turn end', () => {
  it('reloads incrementally: views and messages are cleared only when switching to a different existing conversation', () => {
    expect(page).toContain('if (loadedFor.current && loadedFor.current !== conversationId) { setMessages(undefined); setViews({}); }');
    expect(page.match(/setMessages\(undefined\)/g)).toHaveLength(1);
    expect(page).toContain('key={message.id}');
  });
  it('keeps one Transcript mounted across the new-conversation URL change and renders the optimistic turn in the same markup', () => {
    expect(page).toContain('<Transcript runtime={runtime} conversationId={conversationId}');
    expect(page).not.toContain('conversationId ? <Transcript');
    expect(page).toContain('key="optimistic" className="published-turn"');
  });
  it('keeps the preview mounted until the final view is ready and swaps both in one update', () => {
    expect(page).toContain('Promise.all([runtime.sessionView(id, turnId), settle])');
    expect(page).toContain("setFinalView({ turnId, view }); setPreview({ text: '', thinking: false, ended: false });");
  });
  it('sticks to the bottom only when near it, offers a way back and always scrolls on send', () => {
    expect(page).toContain('const NEAR_BOTTOM_PX = 80');
    expect(page).toContain('new ResizeObserver(() => { if (pinnedRef.current) element.scrollTop = element.scrollHeight; })');
    expect(page).toContain('↓ 回到底部');
    expect(page).toContain('pinnedRef.current = true; setPinned(true);');
  });
});

describe('the new turn never shows an empty or skeleton state', () => {
  it('shows the thinking dots for the turn sent from this page until text arrives, and no skeleton for the latest turn', () => {
    expect(page).toContain("message.turnId === activeTurnId && !view?.reply && !view?.session?.items.some(item => item.kind === 'text')");
    expect(page).toContain('view || isLast ? null : <Skeleton />');
  });
});

describe('sidebar delete and collapsible sections', () => {
  it('archives with the current revision, updates the list in place and goes home when the open conversation is deleted', () => {
    expect(page).toContain('const current = await runtime.get(deleting.id);');
    expect(page).toContain('await runtime.archive(deleting.id, current.revision);');
    expect(page).toContain('setConversations(list => list?.filter(item => item.id !== removed));');
    expect(page).toContain('if (removed === conversationId) navigate(agentPageHref(agent.agentId, channel));');
  });
  it('disables delete for the running conversation with the tooltip', () => {
    expect(page).toContain("const blocked = item.id === conversationId && running;");
    expect(page).toContain("'回复进行中，暂不能删除'");
  });
  it('confirm dialog focuses 取消 first and carries the specified wording', () => {
    expect(page).toContain('<Button id="published-delete-cancel" variant="secondary" autoFocus disabled={deleteBusy} onClick={() => setDeleting(undefined)}>取消</Button>');
    expect(page).toContain("document.getElementById('published-delete-cancel')?.focus()");
    expect(page).toContain("(event.target as HTMLElement).closest('a')) setMenu(false)");
    expect(page).toContain('title="删除对话"');
    expect(page).toContain('将从对话列表中移除。已提交的业务申请和办理记录不受影响。');
    expect(page).toContain('<Button variant="danger" busy={deleteBusy}');
  });
  it('section headers are toggle buttons with aria-expanded, aria-controls and a count', () => {
    expect(page).toContain('aria-expanded={open} aria-controls={id}');
    expect(page).toContain("'（' + count + '）'");
    expect(page).toContain('readSidebarState(localStorage, sidebarStorageKey)');
  });
});

describe('task list loading', () => {
  it('loads the first page immediately and further pages only while no send, open or turn is in flight', () => {
    expect(page).not.toContain('TASK_LOAD_DELAY_MS');
    expect(page).toContain('if (taskCursor && idle && !loadingTasks.current) void loadMoreTasks();');
    expect(page).toContain("const idle = !busy && !(latest && ['accepted', 'routing'].includes(latest.status)) && !optimistic;");
    expect(page).toContain('turn created after 1.63 s instead of');
  });
});

describe('main-area scroller and turn navigator wiring', () => {
  it('scrolls the whole main area, keeps the 820px column inside it and renders the navigator in the gutter', () => {
    expect(page).toContain('<div className="published-scroller" ref={scrollRef} onScroll={onScroll}><div className="published-column published-column-flow">');
    expect(page).toContain('aria-label="对话导航"');
    expect(page).toContain('data-turn-id={message.turnId}');
    expect(page).toContain('navigatorVisible(turns.length, viewportWidth, mobile)');
  });
});

describe('offer card labels and composer chips', () => {
  it('shows field labels and the file name from the offer display, never the raw id', async () => {
    const cards = (await import('./SessionTurnCards.tsx?raw')).default;
    expect(cards).toContain('runtime.sessionOfferDisplay(offerId)');
    expect(cards).toContain('display[id]?.label ?? id');
    expect(cards).toContain('display[id]?.fileName ?? String(value)');
  });
  it('keeps chip state in the page so it survives the composer remount', () => {
    expect(composerSource).toContain('export function useComposerChips()');
    expect(composerSource).toContain('chipState ?? ownChips');
    expect(page).toContain('chipState={chipState}');
    expect(page).toContain('chipState.setChips([])');
  });
});

describe('turn navigator hover label', () => {
  it('keeps the dashes collapsed and labels only the hovered or focused dash', () => {
    expect(page).toContain('className={\'turn-nav-dash\' + (turn.id === current ? \' on\' : \'\')}');
    expect(page).toContain('title={turn.text} aria-label={turn.text}');
    expect(page).toContain('<span className="turn-nav-label" aria-hidden="true">{truncateTurn(turn.text)}</span>');
    expect(page).not.toContain('turn-nav-card');
  });
});

describe('dropping files onto the composer', () => {
  it('accepts only a file drag onto an enabled composer; text drags keep their normal behaviour', () => {
    expect(acceptsFileDrag({ types: ['Files'] }, false)).toBe(true);
    expect(acceptsFileDrag({ types: ['text/plain', 'Files'] }, false)).toBe(true);
    expect(acceptsFileDrag({ types: ['text/plain'] }, false)).toBe(false);
    expect(acceptsFileDrag({ types: ['Files'] }, true)).toBe(false);
    expect(acceptsFileDrag(null, false)).toBe(false);
    expect(acceptsFileDrag({}, false)).toBe(false);
  });
  it('clears the highlight only when the pointer really leaves the form', () => {
    const child = {}, form = { contains: (node: unknown) => node === child };
    expect(leftTheForm(form, child)).toBe(false);
    expect(leftTheForm(form, {})).toBe(true);
    expect(leftTheForm(form, null)).toBe(true);
  });
  it('is not highlighted at rest and carries the highlight class and the overlay text when dragging', () => {
    expect(renderToStaticMarkup(<PublishedComposer {...props} />)).not.toContain('pc-dragging');
    expect(renderToStaticMarkup(<PublishedComposer {...props} disabled />)).not.toContain('松开即可上传');
    expect(composerSource).toContain("(dragging ? ' pc-dragging' : '')");
    expect(composerSource).toContain('松开即可上传');
  });
  it('drops into the same upload path as the picker, and a disabled or text drop does nothing', () => {
    expect(composerSource).toContain('void add(event.dataTransfer.files);');
    expect(composerSource).toContain("event.dataTransfer.dropEffect = 'copy';");
    expect(composerSource).toContain('if (!acceptsFileDrag(event.dataTransfer, disabled)) { setDragging(false); return; }');
    expect(composerSource).toContain('void add(event.target.files)');
    expect(composerSource).toMatch(/onDragEnter=\{onDragOver\} onDragOver=\{onDragOver\} onDragLeave=\{onDragLeave\} onDrop=\{onDrop\}/);
  });
});
