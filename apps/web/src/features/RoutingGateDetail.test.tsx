import { renderToStaticMarkup } from 'react-dom/server';
import { expect, it } from 'vitest';
import { ROUTING_GATE_PERCENT, checkLabels, type Check } from '../data/release-center';
import { RoutingGateDetail } from './RealReleaseCenter';

const u = (n: number) => 'a9000000-0000-4000-8000-' + String(n).padStart(12, '0');
const check = (patch: Partial<Check>): Check => ({ code: 'routing_evaluation_passed', passed: false, source_id: null, source_hash: null, ...patch });

it('labels the check in Chinese and states the threshold', () => {
  expect(checkLabels.routing_evaluation_passed).toBe('自动测试通过率');
  expect(ROUTING_GATE_PERCENT).toBe(90);
});

it('says there is no completed auto-test when the check carries no run', () => {
  const html = renderToStaticMarkup(<RoutingGateDetail check={check({})} businessIds={[u(1)]} />);
  expect(html).toContain('还没有已完成的自动测试');
  expect(html).toContain('/testing/businesses/' + u(1));
  expect(html).toContain('去业务测试页');
});

it('shows rate, time, uncovered capabilities and a missing negative case', () => {
  const html = renderToStaticMarkup(<RoutingGateDetail check={check({ rate_percent: 74, observed_at: '2026-11-11T08:54:17Z', uncovered_publication_ids: [u(5), u(6)], has_negative: false })} businessIds={[u(1), u(2)]} />);
  expect(html).toContain('通过率 74%（需达到 90%）');
  expect(html).toContain('测试时间 2026-11-11 16:54:17');
  expect(html).toContain('未覆盖能力：');
  expect(html).toContain('缺少反例');
  expect(html).toContain('/testing/businesses/' + u(1));
  expect(html).toContain('/testing/businesses/' + u(2));
});

it('shows the rate without warnings for a complete run', () => {
  const html = renderToStaticMarkup(<RoutingGateDetail check={check({ passed: true, rate_percent: 95, observed_at: '2026-11-11T08:54:17Z', has_negative: true })} businessIds={[]} />);
  expect(html).toContain('通过率 95%');
  expect(html).not.toContain('未覆盖');
  expect(html).not.toContain('缺少反例');
});

it('shows uncovered capabilities by name and falls back to the short id when unresolved', () => {
  const html = renderToStaticMarkup(<RoutingGateDetail check={check({ rate_percent: 80, observed_at: '2026-11-11T08:54:17Z', uncovered_publication_ids: [u(5), u(6)], has_negative: true })} businessIds={[]} names={new Map([[u(5), '办理「初试」·批准']])} />);
  expect(html).toContain('未覆盖能力：办理「初试」·批准、' + u(6).slice(0, 8));
});

it('shows how many cases passed by manual judgement in the release row', () => {
  const html = renderToStaticMarkup(<RoutingGateDetail check={{ code: 'routing_evaluation_passed', passed: true, source_id: null, source_hash: null, rate_percent: 95, manual_passed: 2 }} businessIds={[]} />);
  expect(html).toContain('人工通过 2 条');
  expect(renderToStaticMarkup(<RoutingGateDetail check={{ code: 'routing_evaluation_passed', passed: true, source_id: null, source_hash: null, rate_percent: 95 }} businessIds={[]} />)).not.toContain('人工通过');
});
