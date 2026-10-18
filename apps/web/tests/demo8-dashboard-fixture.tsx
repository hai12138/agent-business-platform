/** Synthetic, server-rendered layout fixture; no effects, login or live requests. */
import { renderToStaticMarkup } from 'react-dom/server';
import type { RealDashboardData } from '../src/data/real-dashboard';
import { RealDashboardView } from '../src/features/RealDashboard';
import { AppShell } from '../src/ui/AppShell';

export function renderFixture(state: 'empty' | 'filled' | 'denied' | 'error') {
  const data: RealDashboardData = {
    subjectId: 'demo8-person', businesses: { status: 'ok', value: [] }, agents: { status: 'ok', value: [] },
    tasks: { status: 'ok', value: { items: [], next_cursor: null } },
    instances: { status: 'ok', value: { items: [], next_cursor: null } },
    deployments: { status: 'ok', value: { items: [], next_cursor: null } },
  };
  if (state === 'filled') data.businesses = { status: 'ok', value: [1, 2, 3].map(index => ({
    id: `demo8-business-${index}`, name: `资料核验（虚构）${index}`, description: '核对资料与归档结果（虚构）',
    revision: 1, updatedAt: '2026-10-18T00:00:00Z', needs: [
      { id: `demo8-data-${index}`, kind: 'data_source', confirmed: false, mandatory: true, description: '登记核验资料与归档记录，保留核验依据及后续补充说明（虚构）' },
      { id: `demo8-knowledge-${index}`, kind: 'knowledge_asset', confirmed: false, mandatory: true, description: '提供资料核验规范与归档要求，以便逐项确认覆盖范围（虚构）' },
    ],
  })) };
  if (state === 'denied' || state === 'error') {
    data.businesses = { status: state, message: state === 'denied' ? '没有读取权限，请联系管理员确认范围（虚构）。' : '读取失败，请稍后重试（虚构）。' };
    data.agents = { status: state, message: '此区域暂不可读取（虚构）。' };
  }
  return renderToStaticMarkup(<AppShell><RealDashboardView data={data} reload={() => undefined}/></AppShell>);
}
