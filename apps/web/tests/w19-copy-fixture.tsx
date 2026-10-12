/** Synthetic view-only fixture. No login, credentials, real service or policy changes. */
import { createRoot } from 'react-dom/client';
import type { RealDashboardData } from '../src/data/real-dashboard';
import { RealDashboardView } from '../src/features/RealDashboard';
import { RealCapabilityState, realCapabilityState } from '../src/features/RealCapabilityState';
import '../src/styles.css';
import '../src/ui/foundation.css';
import '../src/ui/motion.css';
import '../src/ui/workspaces.css';

const query = new URLSearchParams(location.search);
const view = query.get('view') ?? 'dashboard';
const actor = 'a7190000-0000-4000-8000-000000000001';
const data: RealDashboardData = {
  subjectId: actor,
  businesses: { status: 'ok', value: [{ id: actor, name: '资料复核', description: '登记、复核并归档资料', revision: 3, updatedAt: '2026-10-12T00:00:00Z', needs: [{ id: 'a7190000-0000-4000-8000-000000000002', description: '资料核验规范', kind: 'knowledge_asset', confirmed: true, mandatory: true }] }] },
  agents: { status: 'ok', value: [] },
  tasks: { status: 'ok', value: { items: [], next_cursor: 'synthetic-next-page' } },
  instances: { status: 'ok', value: { items: [], next_cursor: null } },
  deployments: { status: 'ok', value: { items: [], next_cursor: null } },
};
if (view === 'denied') data.businesses = { status: 'denied', message: '当前账号没有此区域的读取权限（403）。请联系管理员按所需范围授权。' };
if (view === 'error') {
  data.instances = { status: 'error', message: '暂无法加载此区域的数据，请重试。' };
  data.deployments = { status: 'denied', message: '当前账号没有此区域的读取权限（403）。请联系管理员按所需范围授权。' };
}
const gap = realCapabilityState(view === 'search' ? '/search?q=资料复核' : '/' + view, { real: true, runtime: true, agents: true });
createRoot(document.getElementById('root')!).render(<main style={{ padding: 20 }}>
  <p className="muted" data-w19-fixture>隔离合成界面检查；未连接真实服务。</p>
  <div data-w19-product>{gap ? <RealCapabilityState state={gap}/> : <RealDashboardView data={data} reload={() => undefined}/>}</div>
</main>);
