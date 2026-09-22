import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, describe, expect, it } from 'vitest';
import { accessToken } from '../data/access';
import { RealRoles } from './RealRoleViews';

afterEach(() => accessToken.clear());

describe('real role page initial presentation', () => {
  it.each([
    { business: false, title: '平台角色与菜单权限', createLabel: '新建平台角色' },
    { business: true, title: '业务角色', createLabel: '新增角色' },
  ])('shows the $title loading surface after authentication before roles arrive', ({ business, title, createLabel }) => {
    // Public render boundary: no internal hooks, selected records or matrices are mocked.
    // This is the first render also reached by the browser after its PKCE callback.
    accessToken.accept('synthetic-render-test-token', 60);
    const markup = renderToStaticMarkup(createElement(RealRoles, { business }));

    expect(markup).toContain(`<h1>${title}</h1>`);
    expect(markup).toContain('aria-label="正在加载"');
    expect(markup).toContain('aria-label="搜索角色"');
    expect(markup).toMatch(new RegExp(`<button[^>]*disabled=""[^>]*>${createLabel}</button>`));
  });
});
