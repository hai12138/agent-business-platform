import { renderToString } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';
import { VisitorPage } from './VisitorPage';
import type { VisitorClient } from '../data/visitor';

describe('visitor page', () => {
  it('renders only a conversation area: no navigation, menus or login', () => {
    const client = { agent: vi.fn().mockReturnValue(new Promise(() => undefined)) } as unknown as VisitorClient;
    const html = renderToString(<VisitorPage link="L1" client={client} />);
    expect(html).toContain('visitor-page');
    expect(html).toContain('发送');
    expect(html).not.toContain('<nav');
    expect(html).not.toContain('登录');
  });
});
