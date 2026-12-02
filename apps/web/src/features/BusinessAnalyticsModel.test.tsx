import { renderToStaticMarkup } from 'react-dom/server';
import { beforeEach, expect, it, vi } from 'vitest';
import type { ModelDraft, ModelVersion } from '../data/analytics-model';
import { emptyContent } from '../data/analytics-model';

const state = vi.hoisted(() => ({ draft: undefined as unknown, versions: undefined as unknown, call: 0 }));
vi.mock('./RuntimeInteraction', () => ({
  useRuntimeRead: () => {
    state.call += 1;
    const data = state.call % 2 === 1 ? state.draft : state.versions;
    return { loading: false, data, error: undefined, reload: vi.fn() };
  },
}));

import { BusinessAnalyticsModel } from './BusinessAnalyticsModel';

const fields = [
  { id: 'f1', name: '金额', code: 'amount', type: 'decimal', required: false, sensitive: false, nodes: [], validation: '' },
  { id: 'f2', name: '备注', code: 'note', type: 'text', required: false, sensitive: true, nodes: [], validation: '' },
];
const draft = (extra: Partial<ModelDraft> = {}): ModelDraft => ({ revision: 2, content: { ...emptyContent(), attributes: [{ field_id: 'f2', role: 'forbidden' }], metrics: [{ id: 'amount_total', name: '总金额', type: 'sum', measure_field_id: 'f1', filters: [], time_basis: 'started' }], synonyms: [{ term: '金额合计', target_kind: 'metric', target: 'amount_total' }], examples: [{ id: 'q1', question: '总金额多少', negative: false, expected: { metrics: ['amount_total'], group_by: [], time_basis: 'started', filters: [] } }, { id: 'q2', question: '天气如何', negative: true }] }, published_version_id: null, coverage_issues: ['examples_fewer_than_10', 'no_negative_example'], ...extra });
const version = (extra: Partial<ModelVersion> = {}): ModelVersion => ({ id: 'a9000000-0000-4000-8000-000000000001', number: 1, content_hash: 'h', created_at: '2026-12-02T09:00:00', published: false, latest_run: null, evidence_valid: false, coverage_issues: [], content: emptyContent(), ...extra });
const render = (live = true) => renderToStaticMarkup(<BusinessAnalyticsModel businessId="a9000000-0000-4000-8000-000000000009" fields={fields} live={live} />);

beforeEach(() => { state.call = 0; state.draft = draft(); state.versions = []; });

it('shows every editing section with the draft content in Chinese', () => {
  const html = render();
  for (const text of ['数据分析模型草稿', '字段属性', '业务指标', '同义词', '示例问答', '冻结版本与准确性测试', 'AI 起草', '保存草稿', '冻结版本']) expect(html).toContain(text);
  expect(html).toContain('总金额');
  expect(html).toContain('金额合计');
  expect(html).toContain('总金额多少');
  expect(html).toContain('无法回答（反例）');
  expect(html).toContain('草稿修订 2');
  expect(html).toContain('禁止分析');
});

it('explains the gate thresholds and unmet coverage', () => {
  const html = render();
  expect(html).toContain('至少 10 条示例问答');
  expect(html).toContain('选择正确率 ≥ 90%');
  expect(html).toContain('示例问答不足 10 条');
  expect(html).toContain('至少需要 1 条无法回答的反例');
});

it('keeps publishing disabled without passing evidence and enables it with valid evidence', () => {
  state.versions = [version()];
  const blocked = render();
  expect(blocked).toContain('尚未测试');
  expect(/<button[^>]*disabled[^>]*>发布<\/button>/.test(blocked)).toBe(true);
  const run = { id: 'r', version_id: 'v', state: 'completed' as const, selection_accuracy: 0.95, numeric_ok: true, permission_ok: true, coverage_ok: true, passed: true, error_code: null, model_registry_version: '4', created_at: 'c', threshold: 0.9 };
  state.call = 0;
  state.versions = [version({ latest_run: run, evidence_valid: true })];
  const ready = render();
  expect(ready).toContain('通过 · 选择正确率 95%');
  expect(/<button[^>]*disabled[^>]*>发布<\/button>/.test(ready)).toBe(false);
  state.call = 0;
  state.versions = [version({ latest_run: run, evidence_valid: false })];
  const stale = render();
  expect(stale).toContain('证据已失效，需重测');
  expect(/<button[^>]*disabled[^>]*>发布<\/button>/.test(stale)).toBe(true);
  state.call = 0;
  state.versions = [version({ published: true, latest_run: run, evidence_valid: true })];
  const published = render();
  expect(published).toContain('已发布');
  expect(/<button[^>]*disabled[^>]*>发布<\/button>/.test(published)).toBe(true);
});

it('lists the version history and refuses non-live businesses', () => {
  state.versions = [version({ number: 2 }), version({ number: 1, id: 'a9000000-0000-4000-8000-000000000002' })];
  const html = render();
  expect(html).toContain('V2');
  expect(html).toContain('V1');
  expect(render(false)).toContain('仅真实业务提供数据分析模型');
});
