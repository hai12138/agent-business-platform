import {useCallback,useState} from 'react';
import {access} from '../data/access';
import {accountName} from '../data/account-labels';
import {useAccountLabels} from '../ui/use-account-labels';
import {ContentLayout,Input} from '../ui/components';
import {Link,navigate,useLocation} from '../ui/router';
import {RealRuntimeDetail,RealWorkItems} from './RealRuntime';
import {useRuntimeRead} from './RuntimeInteraction';
import {agentWorkHref,globalWorkHref} from '../ui/runtime-navigation';
import {RealAgentMyWork} from './RealAgentMyWork';
import './user-side.css';

/** Same formal user shell, without preview identity, conversation facts or synthetic grants. */
export function RealUserRuntime({instanceId,agentId,mobile=false}:{instanceId?:string;agentId?:string;mobile?:boolean}){
 const location=useLocation(),[query,setQuery]=useState('');
 const read=useCallback(()=>access.session(),[]),session=useRuntimeRead(read);
 const humanId=session.data?.subject_type==='human'?session.data.subject_id:undefined;
 const labels=useAccountLabels(humanId?[humanId]:[],!!humanId);
 const params=new URLSearchParams(location.split('?')[1]),businessId=params.get('business_id')??undefined;
 const title=instanceId?'业务办理进度':agentId?'本智能体 · 我的工作':'全局我的工作',workHref=agentId?agentWorkHref(agentId,mobile,params.get('configuration_id')??undefined):globalWorkHref(mobile);
 return <div className={'user-root'+(mobile?' user-mobile':'')}><header className="user-topbar"><Link className="brand" href={mobile?'/h5':'/portal'}><img src="/assets/logo.png" alt=""/>Agent业务产出平台</Link><form className="user-global-search" onSubmit={event=>{event.preventDefault();navigate(globalWorkHref(mobile,{query}));}}><img src="/assets/search.svg" alt=""/><Input aria-label="搜索全局我的工作" placeholder="搜索全局我的工作…" value={query} onChange={event=>setQuery(event.target.value)}/></form><div className="user-topbar-account"><Link href={globalWorkHref(mobile,{view:'tasks'})} aria-label="我的待办通知"><img src="/assets/bell.svg" alt=""/></Link><div><strong title={session.data?.subject_id}>{humanId?accountName(humanId,labels):session.data?session.data.subject_id.slice(0,8):'请登录'}</strong><small>{session.data?'已验证平台主体 · '+session.data.subject_id.slice(0,8):'当前会话未验证'}</small></div></div></header>
 <header className="user-h5-header"><Link className="button button-secondary" href={instanceId?globalWorkHref(mobile):mobile?'/h5':'/portal'} aria-label="返回">‹</Link><h1>{title}</h1></header><div className="user-body"><aside className="user-sidebar"><nav aria-label="用户导航"><Link href={mobile?'/h5':'/portal'}><span>●</span>智能体首页</Link><Link className="active" href={workHref}><span>▤</span>{agentId?'我的工作':'全局我的工作'}</Link><Link href={workHref+(workHref.includes('?')?'&':'?')+'view=tasks'}><span>✓</span>待我处理</Link></nav><div className="user-recent"><small>测试环境 · 运行事实</small></div><footer><Link href="/login">登录与会话</Link><small>真实接口 · 每次操作重新校验</small></footer></aside><ContentLayout className="user-main">
 <header className="user-heading"><div><h1>{title}</h1><p>同一运行任务 / 业务实例；固定版本与历史事实保持不变。</p></div><div><span className="user-available">● 测试环境运行时</span><small>{session.data?'已验证平台主体':'需要有效会话'}</small></div></header>
 {instanceId?<RealRuntimeDetail id={instanceId} endUser mobile={mobile}/>:agentId?<RealAgentMyWork key={location} agentId={agentId} mobile={mobile} configurationId={params.get('configuration_id')??undefined} activeOnly={params.get('view')==='tasks'} query={params.get('query')??''}/>:<RealWorkItems key={location} businessId={businessId} initialQuery={params.get('query')??''} activeOnly={params.get('view')==='tasks'} endUser mobile={mobile}/>}
 </ContentLayout></div></div>;
}
