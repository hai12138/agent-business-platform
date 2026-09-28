import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';
import { DataError } from './contracts';
import { existingDraftDesignerPath } from './business-workspace';
import { BusinessInterview } from '../features/BusinessWorkspace';

const draftId = 'a1100000-0000-4000-8000-000000000001';

describe('existing draft designer entry', () => {
  it('points at the same draft and does not allocate a new draft path', () => {
    expect(existingDraftDesignerPath(draftId)).toBe('/businesses/' + draftId + '/designer');
  });

  it('refuses a blank or new-draft token instead of creating one', () => {
    expect(() => existingDraftDesignerPath('')).toThrow(DataError);
    expect(() => existingDraftDesignerPath('new')).toThrow(DataError);
  });

  it('shows the formal designer entry on the interview page without a generate action', () => {
    vi.stubGlobal('window', { location: { origin: 'http://127.0.0.1' } });
    const markup = renderToStaticMarkup(createElement(BusinessInterview));
    expect(markup).toContain('打开业务设计器');
    expect(markup).not.toContain('继续生成蓝图');
    expect(markup).toContain('保存草稿');
  });
});
