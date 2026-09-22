import { useState, type ReactNode } from 'react';
import { Button, ContentLayout, Dropdown, Input } from './components';
import { navigation } from './navigation';
import { Link, navigate, useLocation } from './router';
import { previewSession } from '../data/session';

export function Icon({ name }: { name: string }) { return <img className="icon" src={'/assets/' + name + '.svg'} alt="" />; }
export function AppShell({ children }: { children: ReactNode }) {
  const location = useLocation(); const [search, setSearch] = useState(''); const [menu, setMenu] = useState(false);
  const group = navigation.find(item => item.path.split('/')[1] === location.split('/')[1] || (item.path === '/releases' && location.startsWith('/runtime')));
  return <><a className="skip-link" href="#main-content">跳转到内容</a><header className="topbar"><Button variant="ghost" className="mobile-menu" aria-label="切换导航" onClick={() => setMenu(!menu)}>☰</Button><Link className="brand" href="/dashboard"><img src="/assets/logo.png" alt="" />Agent业务产出平台</Link><form className="global-search" onSubmit={event => { event.preventDefault(); navigate('/search?q=' + encodeURIComponent(search)); }}><Icon name="search" /><Input aria-label="全局搜索" placeholder="搜索业务、能力、数据、文档等…" value={search} onChange={event => setSearch(event.target.value)} /></form><div className="topbar-end"><Link href="/my-work" aria-label="我的待办"><Icon name="bell" /></Link><img className="user-avatar" src="/assets/avatar.png" alt="" /><Dropdown label="工作空间" items={[{ label: 'Agent Portal', action: () => navigate('/portal') }, { label: '全局 My Work', action: () => navigate('/my-work') }, { label: '退出会话', action: () => { previewSession.signOut(); navigate('/login'); } }]} /></div></header><div className="app-body"><aside className={'sidebar ' + (menu ? 'is-open' : '')}><nav aria-label="主导航">{navigation.map(item => <div key={item.path} className={item.label === '系统设置' ? 'settings-nav' : ''}><Link className={'nav-item ' + (group?.label === item.label ? 'active' : '')} href={item.path} onClick={() => setMenu(false)}><Icon name={item.icon} />{item.label}</Link></div>)}</nav></aside><ContentLayout><div className="breadcrumb">{group?.label ?? '工作空间'}</div>{children}</ContentLayout></div></>;
}
