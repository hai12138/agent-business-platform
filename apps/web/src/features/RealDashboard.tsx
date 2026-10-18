import { useEffect, useState, useSyncExternalStore, type ReactNode } from 'react';
import { adminDashboardTaskState,adminTone } from '../data/admin-display';
import { accessToken } from '../data/access';
import { realDashboard, type DashboardRead, type RealDashboardData } from '../data/real-dashboard';
import { Alert, Badge, Button, Card, Empty, ErrorState, PageHeader, Skeleton, Status } from '../ui/components';
import { Link } from '../ui/router';
import './dashboard.css';

function Read<T>({ value, children }: { value: DashboardRead<T>; children: (value: T) => ReactNode }) {
  return value.status === 'ok' ? children(value.value) : <Alert tone={value.status === 'denied' ? 'amber' : 'red'}>{value.message}</Alert>;
}
function WindowNote({ cursor }: { cursor?: string | null }) {
  return <small className="muted">仅显示本页可见记录。{cursor ? '更多记录请进入对应列表查看。' : '本页数量不是全部记录的总数。'}</small>;
}
export function RealDashboardView({ data, reload }: { data: RealDashboardData; reload: () => void }) {
  const businesses = data.businesses.status === 'ok' ? data.businesses.value : null;
  const agents = data.agents.status === 'ok' ? data.agents.value : null;
  const changes = [...(businesses ?? []).map(row => ({ id: row.id, name: row.name, time: row.updatedAt, href: '/businesses/' + row.id })), ...(agents ?? []).map(row => ({ id: row.id, name: row.configuration.name, time: row.updated_at, href: '/agents/' + row.id }))].sort((a, b) => b.time.localeCompare(a.time)).slice(0, 3);
  const metrics = [
    { label: '业务草稿', count: businesses?.length ?? '—', path: '/businesses', note: '本页可见记录，最多 100 条' },
    { label: '待确认建议', count: '—', path: '/businesses', note: '尚未汇总；请在所属业务查看' },
    { label: '智能体草稿', count: agents?.length ?? '—', path: '/agents', note: '本页可见记录，最多 100 条' },
    { label: '待发布版本', count: '—', path: '/releases', note: '发布统计暂不可用' },
    { label: '运行告警', count: '—', path: '/runtime/traces', note: '全局告警查询尚未开放' },
  ];
  return <><PageHeader title="工作台" icon="/assets/dashboard-grid.svg" description="查看您有权访问的业务、智能体和运行情况。" actions={<><Button variant="secondary" onClick={reload}>刷新</Button><Link className="button button-secondary" href="/businesses/new">创建业务</Link><Link className="button button-secondary" href="/agents?create=1">创建智能体</Link><Link className="button button-secondary" href="/resources/knowledge">上传知识</Link></>}/>
    <Alert>仅显示您有权查看的记录。统计按当前页计算；暂无法获取的数据以“—”显示。</Alert>
    <div className="f9-dashboard"><div className="metrics">{metrics.map((metric, index) => <Card key={metric.label}><span className={'dashboard-metric-icon tone-' + ['blue', 'amber', 'purple', 'green', 'red'][index]}><img src={'/assets/' + ['dashboard-doc', 'dashboard-doc-amber', 'dashboard-agent', 'dashboard-send', 'dashboard-bell'][index] + '.svg'} alt=""/></span><div><Link href={metric.path} className="muted">{metric.label}</Link><p className="metric-value">{metric.count}</p><small className="muted">{metric.note}</small></div></Card>)}</div>
      <div className="dashboard-main"><Card title="我的待办" actions={<Link href="/my-work">全部 ›</Link>}><Read value={data.tasks}>{page => {
        const mine = page.items.filter(task => !['completed', 'cancelled'].includes(task.state) && (
          task.state === 'unclaimed' && task.candidate_ids.includes(data.subjectId) ||
          task.participants.some(p => p.user_id === data.subjectId && ['active', 'awaiting_confirmation'].includes(p.state) ||
            p.delegate_id === data.subjectId && p.state === 'delegated')
        ));
        return <><WindowNote cursor={page.next_cursor}/><div className="dashboard-todo-list" role="region" aria-label="工作台待办" tabIndex={0}>{mine.length ? mine.slice(0, 5).map(task => <div className="dashboard-todo" key={task.id}><span className="dashboard-todo-mark" aria-hidden="true"/><div><Link href="/my-work">{task.node_id}</Link><p className="muted">与您相关的任务</p></div><Badge tone={adminTone(task.state)}>{adminDashboardTaskState(task.state)}</Badge></div>) : <Empty title="本页暂无您的待办事项" description="更多任务请进入“我的工作”查看。"/>}</div></>;
      }}</Read></Card>
      <Card title="业务进展" actions={<Link href="/businesses">全部 ›</Link>}><Read value={data.businesses}>{rows => <><WindowNote/>{rows.length ? rows.slice(0, 3).map(row => <div className="dashboard-business" key={row.id}><div className="inline"><div><Link href={'/businesses/' + row.id}>{row.name}</Link><p className="muted">{row.description}</p></div><Status value="草稿"/></div><div className="dashboard-readiness"><span>当前修订 {row.revision}</span><Link href={'/businesses/' + row.id + '/designer'}>查看准备状态</Link></div><small className="muted dashboard-business-footer">准备状态以该业务的最新验证结果为准。</small></div>) : <Empty title="本页暂无可见业务"/>}</>}</Read></Card>
      <div className="stack"><Card title="智能体概况" actions={<Link href="/agents">全部 ›</Link>}><Read value={data.agents}>{rows => <><WindowNote/><div className="grid-2"><div className="dashboard-stat"><small className="muted">本页草稿</small><p className="metric-value">{rows.length}</p></div><div className="dashboard-stat"><small className="muted">已发布 / 可服务</small><p className="metric-value">—</p><small className="muted">可服务数量暂无法获取</small></div></div></>}</Read></Card>
        <Card title="运行概况" actions={<Link href="/runtime">全部 ›</Link>}><Read value={data.deployments}>{page => <><p>本页测试环境工作流部署：{page.items.length}</p><WindowNote cursor={page.next_cursor}/></>}</Read><Read value={data.instances}>{page => <><p>本页活动业务实例：{page.items.filter(row => !['completed', 'cancelled'].includes(row.workflow_state)).length}</p><WindowNote cursor={page.next_cursor}/></>}</Read><p>整体健康状态：暂无法获取</p></Card></div></div>
      <div className="dashboard-bottom"><Card title="最近变更" actions={<Link href="/businesses">全部 ›</Link>}><small className="muted">来自本页已加载的业务和智能体。</small>{data.businesses.status !== 'ok' && <Alert tone="amber">业务变更暂无法显示：{data.businesses.message}</Alert>}{data.agents.status !== 'ok' && <Alert tone="amber">智能体变更暂无法显示：{data.agents.message}</Alert>}{changes.length ? changes.map(row => <div className="dashboard-summary" key={row.href}><Link href={row.href}>{row.name}</Link><small className="muted">{new Date(row.time).toLocaleDateString()}</small></div>) : <Empty title="暂无可显示的变更"/>}</Card>
        <Card title="待接入数据需求" actions={<Link href="/resources/data-sources">全部 ›</Link>}><Read value={data.businesses}>{rows => { const needs = rows.flatMap(row => row.needs.filter(need => need.kind === 'data_source' || need.kind === 'enterprise_capability').map(need => ({ ...need, business: row.id }))); return <><small className="muted">本页业务的数据需求；接入情况请查看业务准备状态。</small>{needs.length ? needs.slice(0, 3).map(need => <div className="dashboard-summary" key={need.business + need.id}><Link href={'/businesses/' + need.business + '/designer'}>{need.description}</Link></div>) : <Empty title="本页业务暂无此类需求"/>}</>; }}</Read></Card>
        <Card title="知识需求提醒" actions={<Link href="/resources/requirements">全部 ›</Link>}><Read value={data.businesses}>{rows => { const needs = rows.flatMap(row => row.needs.filter(need => need.kind === 'knowledge_asset').map(need => ({ ...need, business: row.id }))); return <><small className="muted">仅显示本页业务的知识需求；确认需求后仍须核验知识是否满足。</small>{needs.length ? needs.slice(0, 3).map(need => <div className="dashboard-summary" key={need.business + need.id}><div><Link href={'/resources/requirements?business=' + need.business + '&selected=' + need.id}>{need.description}</Link><p className="muted">{need.confirmed ? '需求声明已确认' : '需求声明待确认'}</p></div></div>) : <Empty title="本页业务暂无知识需求"/>}</>; }}</Read></Card></div>
    </div></>;
}
export function RealDashboard({ service = realDashboard }: { service?: Pick<typeof realDashboard, 'load'> }) {
  const generation = useSyncExternalStore(accessToken.subscribe, accessToken.snapshot, accessToken.snapshot);
  const [sequence, setSequence] = useState(0);
  const [result, setResult] = useState<{ generation: number; sequence: number; data?: RealDashboardData; error?: string }>();
  useEffect(() => { let active = true; void service.load().then(data => { if (active && generation === accessToken.snapshot()) setResult({ generation, sequence, data }); }).catch(() => { if (active && generation === accessToken.snapshot()) setResult({ generation, sequence, error: '暂无法加载工作台，请确认登录状态后重试。' }); }); return () => { active = false; }; }, [service, generation, sequence]);
  const reload = () => setSequence(value => value + 1);
  if (result?.generation !== generation || result.sequence !== sequence) return <Skeleton rows={8}/>;
  return result.data ? <RealDashboardView data={result.data} reload={reload}/> : <ErrorState message={result.error ?? '读取失败'} onRetry={reload}/>;
}
