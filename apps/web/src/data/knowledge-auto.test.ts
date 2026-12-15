import { expect, it, vi } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import { autoLabel, autoProgress, loadAutoProcess, type AutoProcess } from './knowledge-auto';
import { platform } from './service';
import { ProcessingProgress } from '../features/KnowledgeWorkspace';

const row = (state: AutoProcess['state'], error_code: string | null = null, source_revision = 2): AutoProcess => ({ source_revision, state, error_code, publication_id: null, progress: null });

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

it('names the embedding failure and keeps the retry hint', () => {
  const label = autoLabel(row('failed', 'knowledge_embedding_failed'), 2, true);
  expect(label).toContain('向量化失败');
  expect(label).toContain('重新处理');
  expect(autoLabel(row('failed', 'knowledge_engine_processing_failed'), 2, true)).toBe('处理失败（解析或建立索引失败）');
});

it('shows progress only while the current revision is processing', () => {
  const processing: AutoProcess = { ...row('processing'), progress: { percent: 42, stage: 'parsing' } };
  expect(autoProgress(processing, 2)).toEqual({ percent: 42, text: '解析并向量化' });
  expect(autoProgress({ ...processing, progress: null }, 2)).toEqual({ percent: null, text: '处理中' });
  expect(autoProgress({ ...processing, progress: { percent: null, stage: 'queued' } }, 2)).toEqual({ percent: null, text: '排队等待解析' });
  expect(autoProgress(processing, 3)).toBeNull();
  expect(autoProgress(row('published'), 2)).toBeNull();
  expect(autoProgress(null, 2)).toBeNull();
});

it('reads the progress the server sends and ignores anything malformed', async () => {
  const base = { source_revision: 2, state: 'processing', error_code: null, publication_id: null };
  const read = async (progress: unknown) => { vi.spyOn(platform.http, 'request').mockResolvedValue({ ...base, progress }); return (await loadAutoProcess('a8800000-0000-4000-8000-000000000001'))?.progress; };
  expect(await read({ percent: 41.6, stage: 'parsing' })).toEqual({ percent: 42, stage: 'parsing' });
  expect(await read({ percent: 400, stage: 'parsing' })).toEqual({ percent: 100, stage: 'parsing' });
  expect(await read({ percent: null, stage: 'queued' })).toEqual({ percent: null, stage: 'queued' });
  expect(await read({ percent: 5, stage: 'weird' })).toBeNull();
  expect(await read('x')).toBeNull();
  expect(await read(undefined)).toBeNull();
  vi.restoreAllMocks();
});

it('renders a percent bar with the stage text, and an unknown-percent bar without a number', () => {
  const known = renderToStaticMarkup(ProcessingProgress({ progress: { percent: 42, text: '解析并向量化' } }) as never);
  expect(known).toContain('role="progressbar"');
  expect(known).toContain('aria-valuenow="42"');
  expect(known).toContain('42% · 解析并向量化');
  const unknown = renderToStaticMarkup(ProcessingProgress({ progress: { percent: null, text: '处理中' } }) as never);
  expect(unknown).not.toContain('aria-valuenow');
  expect(unknown).toContain('处理中');
  expect(ProcessingProgress({ progress: null })).toBeNull();
});
