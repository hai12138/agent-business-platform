import { renderToStaticMarkup } from 'react-dom/server';
import { expect, it, vi } from 'vitest';
import type { ConversationRuntimeClient, SessionTurnView } from '../data/conversation-runtime';

vi.mock('./ProcessAnalytics', () => ({
  ProcessMetricsCard: ({ resultId }: { resultId: unknown }) => <p>table:{String(resultId)}</p>,
  ProcessChartCard: ({ spec }: { spec: { type?: string } }) => <p>chart:{String(spec.type)}</p>,
}));

import { SessionTurnCards } from './SessionTurnCards';

const view = (items: SessionTurnView['items']): SessionTurnView => ({ isSession: true, runStatus: 'completed', items });
const render = (items: SessionTurnView['items']) => renderToStaticMarkup(<SessionTurnCards view={view(items)} runtime={{} as ConversationRuntimeClient} busy={false} canCancel={false} onCancel={() => undefined} onConfirmed={() => undefined} />);

it('renders query_process_metrics as a table card and show_chart as a chart card', () => {
  const html = render([
    { kind: 'tool', toolName: 'query_process_metrics', capabilityName: '流程数据分析', toolKind: 'Query', status: 'ok', result: { result_id: 'r-1', rows: 2 } },
    { kind: 'tool', toolName: 'show_chart', capabilityName: '流程数据分析', toolKind: 'Query', status: 'ok', result: { result_id: 'r-1', type: 'bar', x: 'a', y: ['b'] } },
  ]);
  expect(html).toContain('流程数据分析');
  expect(html).toContain('table:r-1');
  expect(html).toContain('chart:bar');
});

it('explains an analytics failure in plain words', () => {
  expect(render([{ kind: 'tool', toolName: 'query_process_metrics', capabilityName: '流程数据分析', toolKind: 'Query', status: 'error', result: undefined, errorCode: 'analytics_field_not_visible' }])).toContain('不在你的数据权限内');
  expect(render([{ kind: 'tool', toolName: 'query_process_metrics', capabilityName: '流程数据分析', toolKind: 'Query', status: 'error', result: undefined, errorCode: 'analytics_result_too_large' }])).toContain('结果行数过多');
});
