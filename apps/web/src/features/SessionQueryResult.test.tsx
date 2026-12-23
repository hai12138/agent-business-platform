import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { SessionQueryResult } from './SessionQueryResult';

const html = (result: unknown) => renderToStaticMarkup(<SessionQueryResult result={result} />);
const id = (n: number) => 'a1100000-0000-4000-8000-00000000000' + n;
const summary = { business_name: '采购业务', applicant_name: '陈少如', current_node_name: '方案部审批', business_status_label: '待审批', created_at: '2026-12-23T08:00:00+08:00' };

describe('keyword lookup', () => {
  it('counts the matches and lists their labels folded away, without any id', () => {
    const out = html({ matches: [{ target_id: id(1), label: '采购笔记本 · 陈少如' }, { target_id: id(2), label: '采购打印机' }], scanned: 9, more: true, withheld: [] });
    expect(out).toContain('找到 2 条相关流程，仅显示最近的');
    expect(out).toContain('<details><summary>查看列表</summary><ul><li>采购笔记本 · 陈少如</li>');
    for (const raw of [id(1), 'target_id', 'scanned', '{']) expect(out).not.toContain(raw);
  });
  it('says so when nothing matched', () => {
    expect(html({ matches: [], scanned: 3, more: false, note: '未找到' })).toBe('<div><p>没有找到相关流程</p></div>');
  });
});

describe('one record', () => {
  const fields = [
    { id: id(1), label: '事项', field_type: 'text', value: '采购笔记本' }, { id: id(2), label: '加急', field_type: 'boolean', value: false },
    { id: id(3), label: '备注', field_type: 'text', value: null }, { id: id(4), label: '合同', field_type: 'file', value: id(9) },
    { id: id(5), label: '成本', field_type: 'integer', value: '已屏蔽' },
  ];
  it('shows yes or no, a dash, an attached file without its id and leaves out what was withheld', () => {
    const out = html({ summary, fields, withheld: ['成本'] });
    for (const text of ['<dt>事项</dt><dd>采购笔记本</dd>', '<dt>加急</dt><dd>否</dd>', '<dt>备注</dt><dd>—</dd>', '<dt>合同</dt><dd>已附加文件</dd>']) expect(out).toContain(text);
    expect(out).not.toContain(id(9));
    expect(out).not.toContain('<dt>成本</dt>');
    expect(out).not.toContain('已屏蔽');
    expect(out).toContain('以下字段按数据外发规则没有发给智能体：成本。可在待办页查看。');
  });
  it('shows the summary in Chinese when no field can be shown', () => {
    const out = html({ summary: { ...summary, current_node_name: undefined }, node_name: '总经理审批', fields: [fields[4]], withheld: ['成本'] });
    for (const text of ['<dt>业务</dt><dd>采购业务</dd>', '<dt>申请人</dt><dd>陈少如</dd>', '<dt>当前节点</dt><dd>总经理审批</dd>', '<dt>状态</dt><dd>待审批</dd>', '<dt>发起时间</dt><dd>2026-12-23 08:00:00</dd>']) expect(out).toContain(text);
    expect(out).toContain('没有发给智能体：成本');
  });
});

describe('lists', () => {
  it('shows an instance page as a table', () => {
    const out = html({ items: [{ id: id(1), business_name: '采购业务', applicant_name: '陈少如', business_status_label: '待审批', updated_at: '2026-12-23T08:00:00+08:00' }], next_cursor: null });
    for (const text of ['业务', '申请人', '状态', '更新时间', '采购业务', '陈少如', '待审批', '2026-12-23 08:00:00']) expect(out).toContain(text);
    expect(out).not.toContain(id(1));
  });
  it('shows external rows under their field labels', () => {
    const out = html({ rows: [{ fields: [{ id: id(1), label: '客户', value: '甲公司' }, { id: id(2), label: '金额', value: '已屏蔽' }] }], truncated: false, withheld: ['金额'] });
    expect(out).toContain('客户</th>');
    expect(out).toContain('甲公司');
    expect(out).toContain('未发给智能体');
    expect(out).not.toContain(id(1));
  });
});

it('never prints a payload it does not recognise', () => {
  for (const result of [{ deployment: { id: id(1) } }, { whatever: [1, 2] }, 'raw {"a":1}', null, [{ a: 1 }]]) {
    const out = html(result);
    expect(out).toBe('<div><p>查询已完成，结果见智能体的回复。</p></div>');
  }
  expect(html({ fields: [{ id: id(1), label: '嵌套', value: { a: 1 } }] })).not.toContain('{');
});
