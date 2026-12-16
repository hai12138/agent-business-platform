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

import { DeleteDocumentDialog, StopProcessingButton } from './KnowledgeDocumentActions';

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
  it('asks for a clear confirmation and keeps the delete disabled until it is given', () => {
    h.slots = [];
    const html = render(() => <DeleteDocumentDialog name="合同.pdf" only={false} busy={false} onClose={vi.fn()} onConfirm={vi.fn()} />);
    expect(html).toContain('删除文档 · 合同.pdf');
    expect(html).toContain('历史修订和审计记录保留');
    expect(html).toContain('我已确认删除该文档');
    expect(html).toMatch(/<button[^>]*disabled[^>]*>删除文档/);
  });
  it('refuses to delete the only document of a knowledge base', () => {
    h.slots = [];
    const html = render(() => <DeleteDocumentDialog name="合同.pdf" only busy={false} onClose={vi.fn()} onConfirm={vi.fn()} />);
    expect(html).toContain('唯一的文档');
    expect(html).not.toContain('我已确认删除该文档');
    expect(html).toMatch(/<button[^>]*disabled[^>]*>删除文档/);
  });
});
