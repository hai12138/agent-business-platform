import { renderToStaticMarkup } from 'react-dom/server';
import { expect, it } from 'vitest';
import { OrgTree, type OrgTreeRowView } from './OrgTree';

const row = (over: Partial<OrgTreeRowView>): OrgTreeRowView => ({ key: 'k', kind: 'unit', label: '销售部', depth: 1, hasChildren: false, expanded: true, ...over });
const html = (rows: OrgTreeRowView[], select = true) => renderToStaticMarkup(<OrgTree label="树" rows={rows} onToggle={() => undefined} onSelect={select ? () => undefined : undefined} />);

it('renders chevrons and aria-expanded only for nodes with children, with indentation guides per level', () => {
  const out = html([row({ key: 'a', hasChildren: true, expanded: false, label: '父', depth: 0 }), row({ key: 'b', label: '子', depth: 2 })]);
  expect(out).toContain('aria-expanded="false"');
  expect(out.match(/aria-expanded/g)).toHaveLength(2);
  expect(out).toContain('aria-label="展开 父"');
  expect(out.match(/org-tree-guide/g)).toHaveLength(2);
});
it('marks the selected row and exposes pressed state when selectable', () => {
  const out = html([row({ selected: true })]);
  expect(out).toContain('aria-selected="true"');
  expect(out).toContain('aria-pressed="true"');
  expect(out).toContain('org-tree-row org-tree-unit selected');
});
it('renders a labelled checkbox per row, disabled when not selectable, and no label button without onSelect', () => {
  const out = html([row({ kind: 'person', label: '张三', subtitle: 'zhangsan · u1', check: { state: 'checked', disabled: true, label: '张三', onChange: () => undefined } })], false);
  expect(out).toContain('aria-label="张三"');
  expect(out).toContain('checked');
  expect(out).toContain('disabled');
  expect(out).not.toContain('aria-pressed');
  expect(out).toContain('zhangsan · u1');
});
