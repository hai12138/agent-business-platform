import { expect, it } from 'vitest';
import { autoLabel, type AutoProcess } from './knowledge-auto';

const row = (state: AutoProcess['state'], error_code: string | null = null, source_revision = 2): AutoProcess => ({ source_revision, state, error_code, publication_id: null });

it('labels automatic processing for the current source revision', () => {
  expect(autoLabel(null, 2, false)).toBe('等待上传');
  expect(autoLabel(null, 2, true)).toBe('等待处理');
  expect(autoLabel(row('published', null, 1), 2, true)).toBe('等待处理');
  expect(autoLabel(row('processing'), 2, true)).toBe('处理中');
  expect(autoLabel(row('published'), 2, true)).toBe('可用');
  expect(autoLabel(row('failed', 'processing_failed'), 2, true)).toBe('处理失败（解析或建立索引失败）');
  expect(autoLabel(row('failed', 'odd_code'), 2, true)).toBe('处理失败（odd_code）');
  expect(autoLabel(null, 2, true, 2)).toBe('可用');
  expect(autoLabel(row('processing'), 2, true, 2)).toBe('处理中');
});
