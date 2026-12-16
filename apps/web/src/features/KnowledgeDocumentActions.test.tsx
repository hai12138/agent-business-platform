import { renderToStaticMarkup } from 'react-dom/server';
import type { ReactNode } from 'react';
import { describe, expect, it, vi } from 'vitest';

const h = vi.hoisted(() => ({ slots: [] as unknown[], cursor: 0 }));
vi.mock('react', async original => ({
  ...await original<typeof import('react')>(),
  useState: (initial: unknown) => {
    const i = h.cursor++;
    if (!(i in h.slots)) h.slots[i] = initial;
    return [h.slots[i], (value: unknown) => { h.slots[i] = value; }];
  },
  useRef: (initial: unknown) => { const i = h.cursor++; if (!(i in h.slots)) h.slots[i] = { current: initial }; return h.slots[i]; },
  useEffect: () => undefined, useLayoutEffect: () => undefined,
  useContext: () => ({ notice: null, blocked: () => false }),
  useId: () => 'test-id',
}));

import { DeleteDocumentDialog, PendingDeletions, StopProcessingButton } from './KnowledgeDocumentActions';

const render = (tree: () => ReactNode) => { h.cursor = 0; return renderToStaticMarkup(<>{tree()}</>); };

describe('终止处理', () => {
  it('is one plain button first, then a confirm that names the consequences', () => {
    h.slots = [];
    const element = () => <StopProcessingButton busy={false} onStop={vi.fn()} />;
    const first = render(element);
    expect(first).toContain('终止处理');
    expect(first).not.toContain('确认终止');
    h.slots[0] = true;
    const asking = render(element);
    expect(asking).toContain('确认终止');
    expect(asking).toContain('不会发布本次处理结果');
    expect(asking).toContain('可随时重新处理');
  });
});

describe('删除文档', () => {
  it('states that deletion is immediate and irreversible, and keeps the delete disabled until confirmed', () => {
    h.slots = [];
    const html = render(() => <DeleteDocumentDialog name="合同.pdf" busy={false} onClose={vi.fn()} onConfirm={vi.fn()} />);
    expect(html).toContain('删除文档 · 合同.pdf');
    expect(html).toContain('删除后立即不再被检索，并从知识引擎中删除，无法恢复。');
    expect(html).toContain('我已确认删除该文档');
    expect(html).toMatch(/<button[^>]*disabled[^>]*>删除文档/);
  });
  it('enables the delete after the confirmation, also for the last document', () => {
    h.slots = [];
    const element = () => <DeleteDocumentDialog name="合同.pdf" busy={false} onClose={vi.fn()} onConfirm={vi.fn()} />;
    render(element);
    h.slots[0] = true;
    expect(render(element)).not.toMatch(/<button[^>]*disabled[^>]*>删除文档/);
  });
});

describe('删除被拒绝', () => {
  it('keeps the dialog open and shows the refusal inside it', () => {
    h.slots = [];
    const html = render(() => <DeleteDocumentDialog name="合同.pdf" busy={false} error="没有权限执行此操作，页面上的内容保持不变。" onClose={vi.fn()} onConfirm={vi.fn()} />);
    expect(html).toContain('没有权限执行此操作');
    expect(html).toContain('删除文档 · 合同.pdf');
  });
});

describe('知识引擎中的删除未完成', () => {
  it('lists unfinished deletions with an explicit retry and shows nothing when all are done', () => {
    expect(render(() => <PendingDeletions items={[]} busy={false} onRetry={vi.fn()} />)).toBe('');
    const html = render(() => <PendingDeletions items={[{ file_id: 'f1', label: '合同.pdf', engine_state: 'failed' }]} busy={false} onRetry={vi.fn()} />);
    expect(html).toContain('知识引擎中的删除未完成');
    expect(html).toContain('合同.pdf');
    expect(html).toContain('重试删除');
    expect(html).toContain('已经不会再被检索');
    expect(render(() => <PendingDeletions items={[{ file_id: 'f1', label: 'a', engine_state: 'failed' }]} busy onRetry={vi.fn()} />)).toMatch(/<button[^>]*disabled[^>]*>重试删除/);
  });
});
