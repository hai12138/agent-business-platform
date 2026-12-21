import { describe, expect, it } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import { createElement } from 'react';
import { DataSpaceClient, dataToolError, decodeProposal, decodeTable, queryCardData, type Port } from './data-spaces';
import { DataProposalView } from '../features/DataTableCards';
import { resourceNavigationActive } from '../ui/navigation';
import { isProductRoute } from '../ui/product-routes';

const id = '00000000-0000-4000-8000-000000000001';
const table = { id, space_id: id, name: '供应目录', description: '', revision: 2, created_via: 'conversation', fields: [
  { key: 'f1', label: '供应商', type: 'text', enum_values: [], required: true, description: '', active: true },
  { key: 'f2', label: '品类', type: 'enum', enum_values: ['服务器'], required: false, description: '', active: true },
], identity: ['供应商'], link: null, archived: false, updated_at: '2026-12-21T00:00:00Z', row_count: 3 };

describe('data spaces client', () => {
  it('decodes tables and refuses unknown field types', () => {
    const decoded = decodeTable(table);
    expect(decoded.fields.map(f => f.label)).toEqual(['供应商', '品类']);
    expect(decoded.identity).toEqual(['供应商']);
    expect(decoded.rowCount).toBe(3);
    expect(() => decodeTable({ ...table, fields: [{ ...table.fields[0], type: 'money' }] })).toThrow();
  });
  it('sends console requests to the data-space routes', async () => {
    const calls: [string, string | undefined, unknown][] = [];
    const port: Port = { async request(path, method, body) { calls.push([path, method, body]); return path.endsWith('/rows/query') ? { total: 0, rows: [] } : table; } };
    const client = new DataSpaceClient(port);
    await client.createTable(id, '供应目录', '', [{ label: ' 供应商 ', type: 'text', enumValues: [], required: true, description: '', active: true }], ['供应商']);
    await client.rows(id, { search: '华信', limit: 20 });
    expect(calls[0]).toEqual(['/data-spaces/' + id + '/tables', 'POST', { name: '供应目录', description: '', fields: [{ label: '供应商', type: 'text', enum_values: [], required: true, description: '' }], identity: ['供应商'] }]);
    expect(calls[1]).toEqual(['/data-tables/' + id + '/rows/query', 'POST', { search: '华信', limit: 20 }]);
  });
  it('reads a query result card and explains tool errors', () => {
    expect(queryCardData({ table: '采购资料/供应目录', kind: 'rows', columns: ['供应商'], rows: [{ _id: id, 供应商: '华信' }], total: 1 })?.rows).toHaveLength(1);
    expect(queryCardData({ message: 'x' })).toBeNull();
    expect(dataToolError('data_row_ambiguous:匹配到多条')).toBe('匹配到多条记录（匹配到多条）');
    expect(dataToolError('data_space_access_denied:资料库「采购」为只读')).toContain('没有这个资料库的相应权限');
  });
  it('shows a proposal with its before and after values and only offers confirmation while proposed', () => {
    const proposal = decodeProposal({ id, state: 'proposed', kind: 'rows', space_name: '采购资料', table_name: '供应目录', error: null,
      changes: [{ op: 'insert', values: { 供应商: '鼎盛办公' } }, { op: 'update', before: { 供应商: '联创网络', 单价: 8800 }, values: { 单价: 8500 } }] });
    const html = renderToStaticMarkup(createElement(DataProposalView, { proposal, busy: false, error: '', onConfirm: () => undefined, onDecline: () => undefined }));
    expect(html).toContain('修改数据表「供应目录」');
    expect(html).toContain('新增');
    expect(html).toContain('（供应商：联创网络，单价：8800）');
    expect(html).toContain('单价：8500');
    expect(html).toContain('确认保存');
    const done = renderToStaticMarkup(createElement(DataProposalView, { proposal: { ...proposal, state: 'failed', error: '记录已被他人修改' }, busy: false, error: '', onConfirm: () => undefined, onDecline: () => undefined }));
    expect(done).toContain('未能保存');
    expect(done).toContain('记录已被他人修改');
    expect(done).not.toContain('确认保存');
    const table = decodeProposal({ id, state: 'proposed', kind: 'create_table', space_name: '采购资料', table_name: '联系人', error: null, fields: [{ label: '电话', type: 'text' }, { label: '级别', type: 'enum', enum_values: ['A', 'B'] }] });
    const created = renderToStaticMarkup(createElement(DataProposalView, { proposal: table, busy: false, error: '', onConfirm: () => undefined, onDecline: () => undefined }));
    expect(created).toContain('电话（文本）');
    expect(created).toContain('级别（枚举：A/B）');
  });
  it('routes the 资料库 pages (an unlisted path shows 页面不存在)', () => {
    for (const path of ['/resources/data-spaces', '/resources/data-spaces/' + id, '/resources/data-tables/' + id]) expect(isProductRoute(path)).toBe(true);
  });
  it('keeps 资料库 active on table pages', () => {
    expect(resourceNavigationActive('/resources/data-spaces', '/resources/data-tables/' + id)).toBe(true);
    expect(resourceNavigationActive('/resources/data-spaces', '/resources/data-spaces/' + id)).toBe(true);
  });
});
