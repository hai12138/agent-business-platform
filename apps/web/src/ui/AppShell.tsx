import { useEffect, useRef, useState, useSyncExternalStore, type ReactNode } from 'react';
import { Button, ContentLayout, Dropdown, Input } from './components';
import { resourceNavigationActive, navigation } from './navigation';
import { Link, navigate, useLocation } from './router';
import { previewSession } from '../data/session';
import type { RecordModel } from '../data/contracts';
import { usePreviewActorId } from './session';
import { access,accessToken,type AccessSession } from '../data/access';
import { accountName } from '../data/account-labels';
import { useAccountLabels } from './use-account-labels';
import { beginLogoutRedirect,realAccessEnabled } from '../data/oidc';

type ShellActor={kind:'api';stamp:string;session:AccessSession}|{kind:'preview';actor:RecordModel};
const authSnapshot=()=>accessToken.snapshot()+':'+accessToken.availabilitySnapshot();
export function Icon({ name }: { name: string }) { return <img className="icon" src={'/assets/' + name + '.svg'} alt="" />; }
export function AppShell({ children, requireVerifiedIdentity = false }: { children: ReactNode; requireVerifiedIdentity?: boolean }) {
  const location = useLocation(); const [search, setSearch] = useState(''); const [menu, setMenu] = useState(false);
  const apiIdentity=realAccessEnabled||requireVerifiedIdentity;
  const actorId=usePreviewActorId();const [actor,setActor]=useState<ShellActor|null>(null);
  const stamp=useSyncExternalStore(accessToken.subscribe,authSnapshot,authSnapshot);
  const scopeKey=JSON.stringify([stamp,location,actorId,apiIdentity]),scopeRef=useRef<{key:string}|undefined>(undefined);
  if(scopeRef.current?.key!==scopeKey)scopeRef.current={key:scopeKey};
  const scope=scopeRef.current;
  useEffect(()=>{
    let active=true;
    if(apiIdentity){
      const owns=()=>active&&scopeRef.current===scope&&authSnapshot()===stamp;
      const current=()=>{if(!owns())return false;const available=accessToken.checkAvailability();return owns()&&available&&!!accessToken.read();};
      if(!current())return;
      const credential=accessToken.credentialSnapshot();
      void access.session().then(session=>{if(current())setActor({kind:'api',stamp,session});})
        .catch(()=>{if(current()&&credential===accessToken.credentialSnapshot())setActor(null);});
    }else{
      void previewSession.current().then(actor=>{if(active)setActor({kind:'preview',actor});}).catch(()=>{if(active)setActor(null);});
    }
    return()=>{active=false;};
  },[scope,stamp,apiIdentity]);
  const currentSession=apiIdentity&&actor?.kind==='api'&&actor.stamp===stamp&&accessToken.isAvailable()&&accessToken.read()?actor.session:undefined;
  const preview=!apiIdentity&&actor?.kind==='preview'&&actor.actor.id===actorId?actor.actor:undefined;
  const humanId=currentSession?.subject_type==='human'?currentSession.subject_id:undefined;
  const labels=useAccountLabels(humanId?[humanId]:[],!!humanId);
  const name=currentSession?(humanId?accountName(humanId,labels):currentSession.subject_id):preview?.name??(!apiIdentity&&actorId?'正在读取…':'未登录');
  const description=currentSession?(humanId?'人员平台用户':'服务身份')+' · '+currentSession.subject_id.slice(0,8):preview?.description??'';
  const group = navigation.find(item => item.path.split('/')[1] === location.split('/')[1] || (item.path === '/releases' && location.startsWith('/runtime')));
  return <><a className="skip-link" href="#main-content">跳转到内容</a><header className="topbar"><Button variant="ghost" className="mobile-menu" aria-label="切换导航" onClick={() => setMenu(!menu)}>☰</Button><Link className="brand" href="/dashboard"><img src="/assets/logo.png" alt="" />Agent业务产出平台</Link><form className="global-search" onSubmit={event => { event.preventDefault(); navigate('/search?q=' + encodeURIComponent(search)); }}><Icon name="search" /><Input aria-label="全局搜索" placeholder="搜索业务、能力、数据、文档等…" value={search} onChange={event => setSearch(event.target.value)} /></form><div className="topbar-end"><Link href="/my-work" aria-label="我的待办"><Icon name="bell" /></Link><img className="user-avatar" src="/assets/avatar.png" alt="" /><Dropdown label="工作空间" className="profile-dropdown" trigger={<span className="topbar-profile"><span title={currentSession?.subject_id}>{name}</span><small>{description}</small></span>} items={[{ label: '智能体门户', action: () => navigate('/portal') }, { label: '全局我的工作', action: () => navigate('/my-work') }, { label: apiIdentity?'退出平台会话':'退出会话', action: () => { if(apiIdentity){try{beginLogoutRedirect();}catch{navigate('/login?reason=logout',true);}}else{previewSession.signOut();navigate('/login',true);} } }]} /></div></header><div className="app-body"><aside className={'sidebar ' + (menu ? 'is-open' : '')}><nav aria-label="主导航">{navigation.map(item => <div key={item.path} className={item.label === '系统设置' ? 'settings-nav' : ''}><Link className={'nav-item ' + (group?.label === item.label ? 'active' : '')} href={item.path} onClick={() => setMenu(false)}><Icon name={item.icon} />{item.label}</Link>{item.label==='资源中心'&&group===item&&<div className="subnav" aria-label="资源中心菜单">{item.children.map(([label,path])=><Link key={path} href={path} className={resourceNavigationActive(path,location)?'active':''} aria-current={resourceNavigationActive(path,location)?'page':undefined} onClick={()=>setMenu(false)}>{label}</Link>)}</div>}</div>)}</nav></aside><ContentLayout><div className="breadcrumb">{group?.label ?? '工作空间'}</div>{children}</ContentLayout></div></>;
}
