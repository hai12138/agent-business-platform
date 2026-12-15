import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';

const state = vi.hoisted(() => ({ confirming: false }));
vi.mock('react', async original => ({
  ...await original<typeof import('react')>(),
  useState: (initial: unknown) => [initial === false ? state.confirming : initial, vi.fn()],
}));

import wizardSource from './BusinessWizard.tsx?raw';
import workspaceSource from './BusinessWorkspace.tsx?raw';
import { AnalystStopButton } from './AnalystStopButton';

const html = (visible: boolean, busy = false) => renderToStaticMarkup(<AnalystStopButton visible={visible} busy={busy} onStop={vi.fn()} />);

describe('终止 control', () => {
  it('is absent unless a turn is running', () => {
    state.confirming = false;
    expect(html(false)).toBe('');
  });
  it('is one plain button first, then an inline confirm with the consequences', () => {
    state.confirming = false;
    const first = html(true);
    expect(first).toContain('终止');
    expect(first).not.toContain('确认终止');
    state.confirming = true;
    const asking = html(true);
    expect(asking).toContain('确认终止');
    expect(asking).toContain('取消');
    expect(asking).toContain('草稿不变');
  });
});

describe('status rows cannot flicker the scrollbar', () => {
  it('keeps every spinner of the analyst panes inside a status row (ui/motion.css clips those rows)', () => {
    for (const source of [wizardSource as string, workspaceSource as string]) {
      const spinners = source.match(/<span className="spinner"[^>]*\/>/g) ?? [];
      expect(spinners.length).toBeGreaterThan(0);
      for (const line of source.split('\n').filter((text: string) => text.includes('className="spinner"'))) {
        expect(line).toMatch(/className="business-analysis-progress"|<Button/);
      }
    }
  });
});
