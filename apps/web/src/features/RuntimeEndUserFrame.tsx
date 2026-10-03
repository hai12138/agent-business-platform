import { useState, type ReactNode } from 'react';
import { ContentLayout, Input } from '../ui/components';
import { Link, navigate, useLocation } from '../ui/router';
import { globalWorkHref } from '../ui/runtime-navigation';
import './user-side.css';

/** Formal user chrome with explicit current API read models, never a preview actor lookup. */
export function RuntimeEndUserFrame({ children, title, subjectId, agentId, mobile = false, recent = [], backHref }: {
  children: ReactNode; title: string; subjectId?: string; agentId?: string; mobile?: boolean;
  recent?: { id: string; agentId: string; title: string }[]; backHref?: string;
}) {
  const location = useLocation(), [search, setSearch] = useState('');
  const portalHref = mobile ? '/h5' : '/portal';
  const workHref = mobile ? globalWorkHref(true) : agentId ? '/agents/' + agentId + '/my-work' : '/my-work';
  const conversationHref = (id: string, ownerAgent: string) => (mobile ? '/h5' : '/conversation/' + ownerAgent) + '?conversation=' + id;
  return <div className={'user-root' + (mobile ? ' user-mobile' : '')}>
    <header className="user-topbar">
      <Link className="brand" href={portalHref}><img src="/assets/logo.png" alt="" />Agent业务产出平台</Link>
      <form className="user-global-search" onSubmit={event => { event.preventDefault(); navigate(portalHref + '?search=' + encodeURIComponent(search)); }}>
        <img src="/assets/search.svg" alt="" /><Input aria-label="搜索 Agent 与我的工作" placeholder="搜索 Agent 与我的工作…" value={search} onChange={event => setSearch(event.target.value)} />
      </form>
      <div className="user-topbar-account"><Link href={workHref + (mobile ? '&' : '?') + 'view=tasks'} aria-label="我的待办通知"><img src="/assets/bell.svg" alt="" /></Link>
        <img className="user-photo" src="/assets/avatar.png" alt="" /><div className="runtime-account"><strong title={subjectId}>{subjectId ?? '身份核验中'}</strong><small>Platform User</small></div>
      </div>
    </header>
    <header className="user-h5-header"><Link className="button button-secondary" href={backHref ?? portalHref} aria-label="返回">‹</Link><h1>{title}</h1>{mobile && <Link className="button button-secondary" href={globalWorkHref(true)}>My Work</Link>}</header>
    <div className="user-body"><aside className="user-sidebar"><nav aria-label="用户导航">
      <Link className={location.includes('conversation') || location.startsWith('/portal') ? 'active' : ''} href={portalHref}><span>●</span>{agentId ? '对话' : 'Agent 首页'}</Link>
      <Link className={location.includes('my-work') && !location.includes('view=tasks') ? 'active' : ''} href={workHref}><span>▤</span>{agentId ? '我的工作' : '全局 My Work'}</Link>
      <Link href={workHref + (mobile ? '&' : '?') + 'view=tasks'}><span>✓</span>{agentId ? '我的待办' : '需要关注'}</Link>
      <Link href={portalHref + '?view=history'}><span>◷</span>{agentId ? '历史会话' : '最近使用'}</Link>
    </nav><div className="user-recent"><small>最近会话</small>{recent.slice(0, 3).map(row => <Link key={row.id} href={conversationHref(row.id, row.agentId)}>{row.title}</Link>)}</div>
      <footer><Link href={portalHref}>帮助与反馈</Link><small>当前身份 · Runtime 实时校验</small></footer>
    </aside><ContentLayout className="user-main">{children}</ContentLayout></div>
  </div>;
}
