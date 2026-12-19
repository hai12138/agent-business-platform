import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, expect, it, vi } from 'vitest';
import { classificationLabels, confirmSuggestions, decodeRevision, suggestedFields, toWire, type DatasetDefinition } from '../data/datasets';
import { platform } from '../data/service';
import { CredentialFormModal, RevealCredentialModal, credentialKindLabels, storedKind } from './IntegrationCredentialEditor';
import { DatasetCreate } from './DatasetPages';

afterEach(() => vi.restoreAllMocks());

it('offers the four stored credential kinds, write-only, with the audit explanation', () => {
  expect(Object.keys(credentialKindLabels)).toEqual(['database_password', 'bearer', 'api_key', 'basic']);
  expect(storedKind('basic')).toBe('basic');
  expect(storedKind('callback_secret')).toBeNull();
  const basic = renderToStaticMarkup(<CredentialFormModal kind="basic" onClose={() => undefined} onSaved={() => undefined} />);
  expect(basic).toContain('新建Basic 账号密码');
  expect(basic).toContain('用户名');
  expect(basic).toContain('type="password"');
  expect(basic).toContain('记入审计');
  expect(basic).not.toContain('请求头或参数名称');
  const key = renderToStaticMarkup(<CredentialFormModal kind="api_key" onClose={() => undefined} onSaved={() => undefined} />);
  expect(key).toContain('请求头或参数名称');
  expect(key).toContain('请求头');
  expect(key).toContain('查询参数');
  const replace = renderToStaticMarkup(<CredentialFormModal kind="bearer" replaceId="a5500000-0000-4000-8000-000000000002" initialName="旧名称" onClose={() => undefined} onSaved={() => undefined} />);
  expect(replace).toContain('替换持有者令牌');
  expect(replace).toContain('留空则保留原名称');
  expect(replace).toContain('value="旧名称"');
  expect(replace).toContain('替换凭据');
});

it('shows a plaintext credential only after an explicit confirmation', () => {
  const reveal = vi.spyOn(platform.http.integrations, 'revealCredential');
  const html = renderToStaticMarkup(<RevealCredentialModal id="a5500000-0000-4000-8000-000000000002" name="生产库密码" onClose={() => undefined} />);
  expect(html).toContain('显示凭据：生产库密码');
  expect(html).toContain('将显示真实密码或令牌');
  expect(html).toContain('记入审计');
  expect(html).toContain('确认显示');
  expect(reveal).not.toHaveBeenCalled();
  expect(html).not.toContain('data-testid="revealed-');
});

it('guides a person with no data source to create one and offers MySQL tables', () => {
  const html = renderToStaticMarkup(<DatasetCreate />);
  expect(html).toContain('还没有任何数据源');
  expect(html).toContain('href="/resources/data-sources"');
  expect(html).toContain('数据库表 / 视图（MySQL）');
  expect(html).toContain('数据库表 / 视图（PostgreSQL）');
});

const definition = (fields: Record<string, unknown>[]) => ({ fetch_mode: 'synced', time_semantics: 'static', primary_key: [], time_field: null, grain: null, fields }) as unknown as DatasetDefinition;
const field = (name: string, extra: Record<string, unknown> = {}) => ({ source_name: name, label: name, type: 'text', enum_values: [], classification: 'Public', row_permission: false, role: 'none', ...extra });

it('keeps the suggested-classification flag through the wire and clears it when a person confirms', () => {
  const draft = definition([field('phone', { classification: 'Sensitive', classification_suggested: true }), field('region')]);
  expect(suggestedFields(draft).map(f => f.source_name)).toEqual(['phone']);
  expect(toWire(draft).fields[0]).toMatchObject({ classification: 'Sensitive', classification_suggested: true });
  const confirmed = confirmSuggestions(draft);
  expect(suggestedFields(confirmed)).toEqual([]);
  expect(confirmed.fields[0]).toMatchObject({ classification: 'Sensitive', classification_suggested: false });
  expect(confirmed.fields[1]).toEqual(draft.fields[1]);
  expect(classificationLabels.Sensitive).toBe('敏感');
  expect(suggestedFields(undefined)).toEqual([]);
  const decoded = decodeRevision({ dataset_id: 'a5500000-0000-4000-8000-000000000009', revision: 1, state: 'draft', definition: { fetch_mode: 'synced', time_semantics: 'static', primary_key: [], time_field: null, grain: null, fields: [field('phone', { classification: 'Sensitive', classification_suggested: true }), field('b')] }, created_by: 'a5500000-0000-4000-8000-000000000008', created_at: '2026-12-19T00:00:00Z', confirmed_at: null });
  expect(decoded.definition.fields.map(f => f.classification_suggested ?? false)).toEqual([true, false]);
});
