import { AppShell } from './ui/AppShell';
import { DesignSystem } from './ui/DesignSystem';
import { useLocation, matchRoute } from './ui/router';
import { Users, UserDetail, Organizations } from './features/Security';
import { Catalog } from './features/Catalog';
import { catalogs } from './features/catalog-config';
import { Empty } from './ui/components';
import { Businesses, BusinessInterview, BusinessDetail } from './features/Business';
import { Agents, AgentDetail } from './features/Agents';

export function App() {
  const location=useLocation(); const path=location.split('?')[0]; const user=matchRoute('/security/users/:id',path); const catalog=catalogs.find(config=>config.path===path); const business=matchRoute('/businesses/:id/:view',path)??matchRoute('/businesses/:id',path);
  const agent=matchRoute('/agents/:id/:view',path)??matchRoute('/agents/:id',path);
  const content=path==='/design-system'||path==='/'||path==='/dashboard'?<DesignSystem />:path==='/agents'?<Agents />:agent?<AgentDetail key={agent.id} id={agent.id} builder={agent.view==='builder'} />:path==='/businesses/new'?<BusinessInterview />:path==='/businesses'?<Businesses />:business?<BusinessDetail key={business.id} id={business.id} view={business.view} />:path==='/security/users'?<Users />:user?<UserDetail id={user.id} />:path==='/security/organizations'?<Organizations />:catalog?<Catalog config={catalog} />:<Empty title="页面不存在" description="请从导航进入对应功能。" />;
  return <AppShell>{content}</AppShell>;
}
