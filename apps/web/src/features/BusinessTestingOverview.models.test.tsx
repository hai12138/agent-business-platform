import type { ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { AgentAssemblyClient } from '../data/agent-assembly';
import { AgentRuntimeTestClient } from '../data/agent-runtime-test';
import { platform } from '../data/service';
import { BusinessTestingOverview } from './BusinessTestingOverview';

const h = vi.hoisted(() => ({ slots: [] as unknown[], cursor: 0, effects: [] as (() => void | (() => void))[] }));
vi.mock('react', async original => ({
  ...await original<typeof import('react')>(),
  useState: (initial: unknown) => {
    const i = h.cursor++;
    if (!(i in h.slots)) h.slots[i] = typeof initial === 'function' ? (initial as () => unknown)() : initial;
    return [h.slots[i], (value: unknown) => { h.slots[i] = typeof value === 'function' ? (value as (v: unknown) => unknown)(h.slots[i]) : value; }];
  },
  useRef: (initial: unknown) => { const i = h.cursor++; if (!(i in h.slots)) h.slots[i] = { current: initial }; return h.slots[i]; },
  useEffect: (effect: () => void | (() => void)) => h.effects.push(effect),
}));
vi.mock('../data/data-qa', async original => ({ ...await original<typeof import('../data/data-qa')>(), listModels: async () => [{ id: 'qa-model-1', name: '销售问数' }] }));
vi.mock('../data/business-api', async original => ({ ...await original<typeof import('../data/business-api')>(), adaptBusiness: (raw: { id: string; name: string }) => ({ id: raw.id, name: raw.name }) }));

const html = (tree: ReactNode) => renderToStaticMarkup(<>{tree}</>);
const render = () => { h.cursor = 0; h.effects = []; return BusinessTestingOverview(); };
const flush = async () => { for (let i = 0; i < 60; i++) await Promise.resolve(); };
beforeEach(() => { h.slots = []; h.effects = []; });
afterEach(() => vi.restoreAllMocks());

it('lists the data-QA models next to the businesses, labelled 问数模型, linking to the same test route', async () => {
  vi.spyOn(platform.http, 'request').mockResolvedValue([{ id: 'biz-1', name: '采购业务', created_at: '2026-11-11T00:00:00Z' }] as never);
  vi.spyOn(AgentAssemblyClient.prototype, 'list').mockResolvedValue([{ id: 'agent-1', revision: 1, configuration: { name: '问数助手', data_qa_models: ['qa-model-1'], publication_ids: [] } }] as never);
  vi.spyOn(AgentAssemblyClient.prototype, 'versions').mockResolvedValue([]);
  vi.spyOn(AgentRuntimeTestClient.prototype, 'configuration').mockResolvedValue(null);
  render(); h.effects.forEach(effect => effect()); await flush();
  const page = html(render());
  expect(page).toContain('问数模型测试列表');
  expect(page).toContain('销售问数');
  expect(page).toContain('href="/testing/businesses/qa-model-1"');
  expect(page).toContain('href="/testing/businesses/biz-1"');
  expect(page).toContain('1 个');
});
