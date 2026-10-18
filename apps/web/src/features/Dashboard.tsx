import { useEffect, useState } from 'react';
import { adminError } from '../data/admin-display';
import { userDisplay } from '../data/user-display';
import type { RecordModel } from '../data/contracts';
import { platform } from '../data/service';
import { dashboard,dashboardRecordPath,type DashboardView } from '../data/dashboard';
import { Card, Empty, ErrorState, PageHeader, Skeleton, Status } from '../ui/components';
import { Link } from '../ui/router';
import { usePreviewActorId } from '../ui/session';
import { catalogs } from './catalog-config';
import './dashboard.css';
import { realAccessEnabled } from '../data/oidc';
import { RealDashboard } from './RealDashboard';
export function Dashboard(){return realAccessEnabled?<RealDashboard/>:<PreviewDashboard/>;}
function PreviewDashboard(){
  const actorId=usePreviewActorId();const [data,setData]=useState<DashboardView|null>(null);const [error,setError]=useState('');const [reload,setReload]=useState(0);
  useEffect(()=>{let active=true;dashboard.load(actorId).then(result=>{if(active)setData(result);}).catch(reason=>{if(active)setError(String(reason));});return()=>{active=false;};},[actorId,reload]);
  return <>
    <PageHeader title="工作台" icon="/assets/dashboard-grid.svg" description="查看待办事项、业务进展与平台运行概况。" actions={<><Link className="button button-secondary" href="/businesses/new">创建业务</Link><Link className="button button-secondary" href="/agents?create=1">创建智能体</Link><Link className="button button-secondary" href="/resources/knowledge">上传知识</Link></>}/>
    {error?<ErrorState message={adminError(error)} onRetry={()=>{setError('');setReload(value=>value+1);}}/>:!data?<Skeleton rows={8}/>:<div className="f9-dashboard">
      <div className="metrics">{data.metrics.map((metric,index)=><Card key={metric.label}><span className={'dashboard-metric-icon tone-'+['blue','amber','purple','green','red'][index]}><img src={'/assets/'+metric.icon+'.svg'} alt=""/></span><div><Link href={metric.path} className="muted">{metric.label}</Link><p className="metric-value">{metric.value}</p><small className="muted">{metric.detail}</small></div></Card>)}</div>
      <div className="dashboard-main">
        <Card title="我的待办" actions={<Link href="/my-work">全部 ›</Link>}>
          <div className="dashboard-todo-list" role="region" aria-label="工作台待办" tabIndex={0}>{data.todo.length?data.todo.map(row=><div className="dashboard-todo" key={row.id}><span className="dashboard-todo-mark" aria-hidden="true"/><div><Link href={row.path}>{row.name}</Link><p className="muted">{row.description}</p><small className="muted">当前处理人 · 待办理</small></div><Status value={row.status}/></div>):<Empty title="暂无待我处理的事项" description="当前身份的任务会在这里显示。"/>}</div>
        </Card>
        <Card title="业务进展" actions={<Link href="/businesses">全部 ›</Link>}>
          {data.businesses.slice(0,3).map(({record,readiness,facts,associations})=><div className="dashboard-business" key={record.id}>
            <div className="inline"><span className={'dashboard-metric-icon tone-'+(record.fields.dashboard_icon==='doc-purple'?'purple':'blue')}><img src={'/assets/dashboard-'+(['cart','wrench','doc-purple'].includes(String(record.fields.dashboard_icon))?String(record.fields.dashboard_icon):'doc')+'.svg'} alt=""/></span><div><Link href={'/businesses/'+record.id}>{record.name}</Link><p className="muted" title={record.description}>{record.description}</p></div><Status value={record.status}/></div>
            <div className="dashboard-readiness"><Status value={readiness}/><small className="muted" title={facts.filter(fact=>fact.state!=='Confirmed'&&fact.state!=='Not Applicable').map(fact=>fact.label).join('、')}>{facts.filter(fact=>fact.state!=='Confirmed'&&fact.state!=='Not Applicable').map(fact=>fact.label).slice(0,2).join('、')||'关键事实已确认'}</small></div>
            <small className="muted dashboard-business-footer"><span>角色 {associations.roles}</span><span title="尚未记录数据集引用；业务字段不等于数据集">数据集 {associations.datasets??'—'}</span><span>关联智能体 {associations.agents}</span><span>· {new Date(record.updatedAt).toLocaleDateString()} 更新</span></small>
          </div>)}
        </Card>
        <div className="stack">
          <Card title="智能体概况" actions={<Link href="/agents">全部 ›</Link>}><div className="grid-2"><div className="dashboard-stat"><small className="muted">草稿智能体</small><p className="metric-value">{data.agents.draft}</p><small className="muted" title="尚未记录上周同口径快照">较上周 —</small></div><div className="dashboard-stat"><small className="muted">已发布智能体</small><p className="metric-value">{data.agents.published}</p><small className="muted" title="尚未记录上周同口径快照">较上周 —</small></div></div></Card>
          <Card title="运行概况" actions={<Link href="/runtime">全部 ›</Link>}><div className="dashboard-runtime"><div><span className="dashboard-metric-icon tone-green"><img src="/assets/dashboard-send.svg" alt=""/></span><span>运行中部署</span><strong>{data.runtime.deployments}</strong></div><div><span className="dashboard-metric-icon tone-green"><img src="/assets/dashboard-db.svg" alt=""/></span><span>运行中业务实例</span><strong>{data.runtime.instances}</strong></div><div><span className="dashboard-metric-icon tone-green"><img src="/assets/dashboard-shield.svg" alt=""/></span><span>整体健康状态</span><strong className={data.runtime.health==='良好'?'dashboard-health':'muted'}>{data.runtime.health}</strong></div></div></Card>
        </div>
      </div>
      <div className="dashboard-bottom">
        <Card title="最近变更" actions={<Link href="/businesses">全部 ›</Link>}>{data.changes.map(row=><div className="dashboard-summary" key={row.id}><div><Link href={dashboardRecordPath(row)}>{row.name}</Link><p className="muted">{userDisplay(row.status)} · {String(row.fields.version??'草稿')}</p></div><small className="muted">{new Date(row.updatedAt).toLocaleDateString()}</small></div>)}</Card>
        <Card title="待接入数据需求" actions={<Link href="/resources/data-sources">全部 ›</Link>}>{data.dataNeeds.length?data.dataNeeds.map(row=><div className="dashboard-summary" key={row.id}><div><Link href={'/businesses/'+row.id}>{String(row.fields.gap_name)}</Link><p className="muted">{row.name} · {String(row.fields.gap_input??'')}</p></div></div>):<Empty title="暂无待接入需求"/>}</Card>
        <Card title="知识需求提醒" actions={<Link href="/resources/requirements">全部 ›</Link>}>{data.needs.length?data.needs.slice(0,3).map(row=><div className="dashboard-summary" key={row.id}><div><Link href={'/resources/requirements/'+row.id}>{row.name}</Link><p className="muted" title={row.description}>{row.description}</p></div><Status value={row.status}/></div>):<Empty title="暂无待确认知识需求"/>}</Card>
      </div>
    </div>}
  </>;
}
export function Search({query}:{query:string}){
  const [rows,setRows]=useState<RecordModel[]>([]);const [error,setError]=useState('');const [loading,setLoading]=useState(true);
  useEffect(()=>{let active=true;setLoading(true);setError('');Promise.all(catalogs.map(config=>platform.list(config.module))).then(groups=>{if(active)setRows(groups.flat().filter(r=>(r.name+' '+r.description).toLowerCase().includes(query.toLowerCase())));}).catch(reason=>{if(active)setError(String(reason));}).finally(()=>{if(active)setLoading(false);});return()=>{active=false;};},[query]);
  return <><PageHeader title="搜索结果" description={'搜索：'+query}/><Card>{loading?<Skeleton/>:error?<ErrorState message={adminError(error)}/>:rows.length===0?<Empty title="没有匹配的结果"/>:rows.map(row=><div className="list-item" key={row.id}><div><Link href={catalogs.find(config=>config.module===row.module)?.path||'/dashboard'}>{row.name}</Link><p className="muted">{row.description}</p></div><Status value={row.status}/></div>)}</Card></>;
}
