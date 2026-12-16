import { renderToStaticMarkup } from 'react-dom/server';
import { expect, it } from 'vitest';
import { ProgressBlock } from './Progress';

it('shows stage, counter and a determinate bar', () => {
  const html = renderToStaticMarkup(<ProgressBlock stage="准备待办" done={3} total={10} />);
  expect(html).toContain('准备待办');
  expect(html).toContain('3 / 10');
  expect(html).toContain('30%');
  expect(html).toContain('width:30%');
  expect(html).toContain('aria-valuenow="3"');
  expect(html).toContain('class="spinner"');
  expect(html).not.toContain('indeterminate');
});

it('shows an indeterminate bar without a counter when the total is unknown', () => {
  const html = renderToStaticMarkup(<ProgressBlock stage="正在生成修复方案" />);
  expect(html).toContain('indeterminate');
  expect(html).not.toContain(' / ');
});

it('caps the bar at one hundred percent', () => {
  expect(renderToStaticMarkup(<ProgressBlock stage="清理" done={5} total={4} />)).toContain('width:100%');
});
