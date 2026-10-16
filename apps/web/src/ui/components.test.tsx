import { renderToStaticMarkup } from 'react-dom/server';
import { expect, it } from 'vitest';
import { Status } from './components';

it.each([
  ['Draft', '草稿', 'amber'],
  ['Frozen', '已冻结', 'blue'],
  ['Published', '已发布', 'green'],
  ['Error', '错误', 'red'],
  ['active', '有效', 'green'],
  ['disabled', '停用', 'muted'],
  ['Needs Confirmation', '待确认', 'amber'],
  ['Design Ready', '设计就绪', 'blue'],
  ['Test Ready', '测试就绪', 'blue'],
  ['Production Ready', '生产就绪', 'blue'],
])('localizes %s while retaining the original state and tone', (value, label, tone) => {
  const props = Object.freeze({ value });
  expect(renderToStaticMarkup(<Status {...props} />)).toBe(`<span class="badge tone-${tone}">${label}</span>`);
  expect(props.value).toBe(value);
});

it.each(['custom_state', 'toString', '__proto__', 'v1.2.3', '待人工核验'])('preserves unmapped display value %s', value => {
  const tone = value === '待人工核验' ? 'amber' : 'blue';
  expect(renderToStaticMarkup(<Status value={value} />)).toBe(`<span class="badge tone-${tone}">${value}</span>`);
});
