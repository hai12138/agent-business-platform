import { renderToStaticMarkup } from 'react-dom/server';
import { expect, it, vi } from 'vitest';
import { ExpandableDiagram } from './BusinessAgentShared';

const h = vi.hoisted(() => ({ expanded: undefined as boolean | undefined }));
vi.mock('react', async importOriginal => {
  const actual = await importOriginal<typeof import('react')>();
  return { ...actual, useState: (initial: unknown) => actual.useState(h.expanded === undefined || typeof initial !== 'boolean' ? initial : h.expanded) };
});

it('shows the diagram in place with an enlarge button', () => {
  h.expanded = undefined;
  const html = renderToStaticMarkup(<ExpandableDiagram title="流程设计器"><div className="blueprint-graph">图</div></ExpandableDiagram>);
  expect(html).toContain('class="diagram-frame"');
  expect(html).toContain('>放大查看</button>');
  expect(html).toContain('<div class="blueprint-graph">图</div>');
  expect(html).not.toContain('role="dialog"');
  expect(html).not.toContain('<strong>流程设计器</strong>');
});

it('fills the window as a titled dialog with a restore button when enlarged', () => {
  h.expanded = true;
  const html = renderToStaticMarkup(<ExpandableDiagram title="流程设计器"><div className="blueprint-graph">图</div></ExpandableDiagram>);
  expect(html).toContain('class="diagram-frame expanded"');
  expect(html).toContain('role="dialog"');
  expect(html).toContain('aria-modal="true"');
  expect(html).toContain('aria-label="流程设计器"');
  expect(html).toContain('<strong>流程设计器</strong>');
  expect(html).toContain('>退出放大</button>');
  expect(html).toContain('<div class="blueprint-graph">图</div>');
  h.expanded = undefined;
});
