import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';
import { createSiteAccount, decodeSiteAccount, deleteSiteAccount, listSiteAccounts, siteAccountErrors, updateBody, updateSiteAccount } from '../data/site-accounts';
import { SiteAccountsPage } from './SiteAccountsPage';

const id = 'd1000000-0000-4000-8000-000000000001';

describe('site accounts page', () => {
  it('explains that credentials are saved encrypted, kept from the model and never shown again', () => {
    const html = renderToStaticMarkup(<SiteAccountsPage />);
    expect(html).toContain('站点账号');
    expect(html).toContain('不会发给模型');
    expect(html).toContain('不会再显示');
    expect(html).toContain('添加站点账号');
  });
});

describe('site accounts data', () => {
  it('lists names and sites only', async () => {
    const request = vi.fn().mockResolvedValue([{ id, label: '工作邮箱', site: 'mail.example.com', updated_at: '2026-12-02T10:00:00+00:00', username: 'LEAK', password: 'LEAK' }]);
    const accounts = await listSiteAccounts({ request });
    expect(accounts).toEqual([{ id, label: '工作邮箱', site: 'mail.example.com', updatedAt: '2026-12-02T10:00:00+00:00' }]);
    expect(JSON.stringify(accounts)).not.toContain('LEAK');
    await expect(listSiteAccounts({ request: vi.fn().mockResolvedValue({}) })).rejects.toThrow();
    expect(() => decodeSiteAccount({ id })).toThrow();
  });
  it('writes the password on create and update only, and leaves unchanged secrets out', async () => {
    const request = vi.fn().mockResolvedValue({ id, label: 'a', site: 'example.com' });
    await createSiteAccount({ label: 'a', site: 'example.com', username: 'u', password: 'p' }, { request });
    expect(request).toHaveBeenLastCalledWith('/me/site-accounts', 'POST', { label: 'a', site: 'example.com', username: 'u', password: 'p' });
    await updateSiteAccount(id, { label: 'b', site: 'example.com', username: '', password: '' }, { request });
    expect(request).toHaveBeenLastCalledWith('/me/site-accounts/' + id, 'PUT', { label: 'b', site: 'example.com' });
    expect(updateBody({ password: 'new' })).toEqual({ password: 'new' });
    await deleteSiteAccount(id, { request });
    expect(request).toHaveBeenLastCalledWith('/me/site-accounts/' + id, 'DELETE');
    expect(siteAccountErrors.site_account_site_invalid).toContain('域名');
  });
});
