import { expect, it } from 'vitest';
import { navigation, navigationArea } from './navigation';
import { isProductRoute } from './product-routes';

it('places 问数 between 业务中心 and 智能体中心 with the dataset page', () => {
  const labels = navigation.map(item => item.label);
  expect(labels.indexOf('问数')).toBe(labels.indexOf('业务中心') + 1);
  expect(labels.indexOf('智能体中心')).toBe(labels.indexOf('问数') + 1);
  const item = navigation[labels.indexOf('问数')];
  expect(item.children).toEqual([{ label: '数据集', path: '/data-qa/datasets' }, { label: '问数模型', path: '/data-qa/models' }, { label: '探索', path: '/data-qa/explore' }]);
  expect(navigationArea('/data-qa/datasets/abc')?.label).toBe('问数');
  for (const path of ['/data-qa/models', '/data-qa/explore', '/data-qa/models/a8900000-0000-4000-8000-000000000002', '/data-qa/datasets', '/data-qa/datasets/new', '/data-qa/datasets/' + 'a8900000-0000-4000-8000-000000000001']) expect(isProductRoute(path)).toBe(true);
});
