import { useEffect, useState, useSyncExternalStore, type ReactNode } from 'react';
import { accessToken } from '../data/access';
import { realDashboard, type DashboardRead, type RealDashboardData } from '../data/real-dashboard';
import { Alert, Button, Card, Empty, ErrorState, PageHeader, Skeleton, Status } from '../ui/components';
import { Link } from '../ui/router';
import './dashboard.css';

function Read<T>({ value, children }: { value: DashboardRead<T>; children: (value: T) => ReactNode }) {
  return value.status === 'ok' ? children(value.value) : <Alert tone={value.status === 'denied' ? 'amber' : 'red'}>{value.message}</Alert>;
}
function WindowNote({ cursor }: { cursor?: string | null }) {
  return <small className="muted">当前授权读取窗口；不是全量统计。{cursor ? '后续仍有读取窗口，请进入对应页面继续查看。' : '空窗口不代表全平台没有记录。'}</small>;
}
export function RealDashboardView({ data, reload }: { data: RealDashboardData; reload: () => void }) {
  const businesses = data.businesses.status === 'ok' ? data.businesses.value : null;
  const agents = data.agents.status === 'ok' ? data.agents.value : null;
  const changes = [...(businesses ?? []).map(row => ({ id: row.id, name: row.name, time: row.updatedAt, href: '/businesses/' + row.id })), ...(agents ?? []).map(row => ({ id: row.id, name: row.configuration.name, time: row.updated_at, href: '/agents/' + row.id }))].sort((a, b) => b.time.localeCompare(a.time)).slice(0, 3);
  const metrics = [
    { label: '业务草稿', count: businesses?.length ?? '—', path: '/businesses', note: '首个授权窗口，最多 100 条' },
    { label: '待确认建议', count: '—', path: '/businesses', note: '尚未汇总；请在所属业务查看' },
    { label: 'Agent 草稿', count: agents?.length ?? '—', path: '/agents', note: '首个授权窗口，最多 100 条' },
    { label: '待发布版本', count: '—', path: '/releases', note: '尚未提供真实发布汇总' },
    { label: '运行告警', count: '—', path: '/runtime/traces', note: '尚未提供全局告警查询' },
  ];
  return <><PageHeader title="工作台" icon="/assets/dashboard-grid.svg" description="查看当前身份有权读取的业务、Agent 和运行事实。" actions={<><Button variant="secondary" onClick={reload}>刷新</Button><Link className="button button-secondary" href="/businesses/new">创建业务</Link><Link className="button button-secondary" href="/agents?create=1">创建 Agent</Link><Link className="button button-secondary" href="/resources/knowledge">上传知识</Link></>}/>
    <Alert>各区域独立校验读取权限。这里只展示当前可见窗口，未读取、拒绝或尚未开放的数据不计为零；创建、发布和办理仍需独立授权。</Alert>
    <div className="f9-dashboard"><div className="metrics">{metrics.map((metric, index) => <Card key={metric.label}><span className={'dashboard-metric-icon tone-' + ['blue', 'amber', 'purple', 'green', 'red'][index]}><img src={'/assets/' + ['dashboard-doc', 'dashboard-doc-amber', 'dashboard-agent', 'dashboard-send', 'dashboard-bell'][index] + '.svg'} alt=""/></span><div><Link href={metric.path} className="muted">{metric.label}</Link><p className="metric-value">{metric.count}</p><small className="muted">{metric.note}</small></div></Card>)}</div>
      <div className="dashboard-main"><Card title="我的待办" actions={<Link href="/my-work">全部 ›</Link>}><Read value={data.tasks}>{page => {
        const mine = page.items.filter(task => !['completed', 'cancelled'].includes(task.state) && (
          task.state === 'unclaimed' && task.candidate_ids.includes(data.subjectId) ||
          task.participants.some(p => p.user_id === data.subjectId && ['active', 'awaiting_confirmation'].includes(p.state) ||
            p.delegate_id === data.subjectId && p.state === 'delegated')
        ));
        return <><WindowNote cursor={page.next_cursor}/><div className="dashboard-todo-list" role="region" aria-label="工作台待办" tabIndex={0}>{mine.length ? mine.slice(0, 5).map(task => <div className="dashboard-todo" key={task.id}><span className="dashboard-todo-mark" aria-hidden="true"/><div><Link href="/my-work">{task.node_id}</Link><p className="muted">当前身份关联的任务</p></div><Status value={task.state}/></div>) : <Empty title="当前窗口没有本人关联的活动任务" description="可进入 My Work 继续查看授权任务；这里不推断全量待办数。"/>}</div></>;
      }}</Read></Card>
      <Card title="业务进展" actions={<Link href="/businesses">全部 ›</Link>}><Read value={data.businesses}>{rows => <><WindowNote/>{rows.length ? rows.slice(0, 3).map(row => <div className="dashboard-business" key={row.id}><div className="inline"><div><Link href={'/businesses/' + row.id}>{row.name}</Link><p className="muted">{row.description}</p></div><Status value="草稿"/></div><div className="dashboard-readiness"><span>当前修订 {row.revision}</span><Link href={'/businesses/' + row.id + '/designer'}>查看准备状态</Link></div><small className="muted dashboard-business-footer">准备度须读取所属业务的当前验证结果。</small></div>) : <Empty title="当前窗口没有可见业务"/>}</>}</Read></Card>
      <div className="stack"><Card title="Agent 概况" actions={<Link href="/agents">全部 ›</Link>}><Read value={data.agents}>{rows => <><WindowNote/><div className="grid-2"><div className="dashboard-stat"><small className="muted">窗口内草稿</small><p className="metric-value">{rows.length}</p></div><div className="dashboard-stat"><small className="muted">已发布 / 可服务</small><p className="metric-value">—</p><small className="muted">草稿目录不能证明可服务数量</small></div></div></>}</Read></Card>
        <Card title="运行概况" actions={<Link href="/runtime">全部 ›</Link>}><Read value={data.deployments}>{page => <><p>窗口内 TEST 工作流部署：{page.items.length}</p><WindowNote cursor={page.next_cursor}/></>}</Read><Read value={data.instances}>{page => <><p>窗口内活动业务实例：{page.items.filter(row => !['completed', 'cancelled'].includes(row.workflow_state)).length}</p><WindowNote cursor={page.next_cursor}/></>}</Read><p>整体健康状态：未提供汇总，不作推断</p></Card></div></div>
      <div className="dashboard-bottom"><Card title="最近变更" actions={<Link href="/businesses">全部 ›</Link>}><small className="muted">仅比较本次成功读取的业务和 Agent 窗口。</small>{data.businesses.status !== 'ok' && <Alert tone="amber">业务变更未纳入：{data.businesses.message}</Alert>}{data.agents.status !== 'ok' && <Alert tone="amber">Agent 变更未纳入：{data.agents.message}</Alert>}{changes.length ? changes.map(row => <div className="dashboard-summary" key={row.href}><Link href={row.href}>{row.name}</Link><small className="muted">{new Date(row.time).toLocaleDateString()}</small></div>) : <Empty title="本次没有可展示的变更"/>}</Card>
        <Card title="待接入数据需求" actions={<Link href="/resources/data-sources">全部 ›</Link>}><Read value={data.businesses}>{rows => { const needs = rows.flatMap(row => row.needs.filter(need => need.kind === 'data_source' || need.kind === 'enterprise_capability').map(need => ({ ...need, business: row.id }))); return <><small className="muted">本窗口业务声明的依赖；是否满足须查看业务准备状态。</small>{needs.length ? needs.slice(0, 3).map(need => <div className="dashboard-summary" key={need.business + need.id}><Link href={'/businesses/' + need.business + '/designer'}>{need.description}</Link></div>) : <Empty title="当前业务窗口没有声明此类需求"/>}</>; }}</Read></Card>
        <Card title="知识需求提醒" actions={<Link href="/resources/requirements">全部 ›</Link>}><Read value={data.businesses}>{rows => { const needs = rows.flatMap(row => row.needs.filter(need => need.kind === 'knowledge_asset').map(need => ({ ...need, business: row.id }))); return <><small className="muted">需求确认不代表知识已满足；仅展示当前业务窗口。</small>{needs.length ? needs.slice(0, 3).map(need => <div className="dashboard-summary" key={need.business + need.id}><div><Link href={'/resources/requirements?business=' + need.business + '&selected=' + need.id}>{need.description}</Link><p className="muted">{need.confirmed ? '需求声明已确认' : '需求声明待确认'}</p></div></div>) : <Empty title="当前业务窗口没有知识需求"/>}</>; }}</Read></Card></div>
    </div></>;
}
export function RealDashboard({ service = realDashboard }: { service?: Pick<typeof realDashboard, 'load'> }) {
  const generation = useSyncExternalStore(accessToken.subscribe, accessToken.snapshot, accessToken.snapshot);
  const [sequence, setSequence] = useState(0);
  const [result, setResult] = useState<{ generation: number; sequence: number; data?: RealDashboardData; error?: string }>();
  useEffect(() => { let active = true; void service.load().then(data => { if (active && generation === accessToken.snapshot()) setResult({ generation, sequence, data }); }).catch(() => { if (active && generation === accessToken.snapshot()) setResult({ generation, sequence, error: '工作台身份验证或读取未完成，请重试；权限未自动增加。' }); }); return () => { active = false; }; }, [service, generation, sequence]);
  const reload = () => setSequence(value => value + 1);
  if (result?.generation !== generation || result.sequence !== sequence) return <Skeleton rows={8}/>;
  return result.data ? <RealDashboardView data={result.data} reload={reload}/> : <ErrorState message={result.error ?? '读取失败'} onRetry={reload}/>;
}
