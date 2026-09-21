import { AppShell } from './ui/AppShell';
import { Testing, Releases, Runtime, MyWork } from './features/Operations';
import { Models, ModelPolicy, PolicyCenter, Login } from './features/System';
import { Portal, Conversation, EndUserWork } from './features/EndUser';
import { Dashboard, Search } from './features/Dashboard';
import { DesignSystem } from './ui/DesignSystem';
import { useLocation, matchRoute } from './ui/router';
import { Users, UserDetail, Organizations } from './features/Security';
import { Catalog } from './features/Catalog';
import { catalogs } from './features/catalog-config';
import { Empty } from './ui/components';
import { Businesses, BusinessInterview, BusinessDetail } from './features/Business';
import { Agents, AgentDetail } from './features/Agents';
import { Knowledge, KnowledgeDetail, Retrieval, DependencyImpact, ResourceCatalog, ResourceDetail } from './features/Resources';

export function App() {
  const location=useLocation(); const path=location.split('?')[0]; const user=matchRoute('/security/users/:id',path); const catalog=catalogs.find(config=>config.path===path); const business=matchRoute('/businesses/:id/:view',path)??matchRoute('/businesses/:id',path);
  const agent=matchRoute('/agents/:id/:view',path)??matchRoute('/agents/:id',path);
  const resource=matchRoute('/resources/:kind/:id',path);const resourceCatalog=path.startsWith('/resources/')&&catalog;
  if(path==='/login') return <Login/>;
  if(path==='/portal'||path==='/h5') return <Portal/>;
  if(path==='/my-work') return <EndUserWork/>;
  const conversation=matchRoute('/conversation/:agentId',path);const agentWork=matchRoute('/agents/:agentId/my-work',path);
  if(conversation) return <Conversation key={conversation.agentId} agentId={conversation.agentId}/>;
  if(agentWork) return <EndUserWork agentId={agentWork.agentId}/>;
  if(path==='/'||path==='/dashboard') return <AppShell><Dashboard/></AppShell>;
  if(path==='/search') return <AppShell><Search query={new URLSearchParams(location.split('?')[1]).get('q')||''}/></AppShell>;
  if(path==='/settings/models'||path.startsWith('/settings/models/')) return <AppShell><Models id={matchRoute('/settings/models/:id',path)?.id}/></AppShell>;
  if(path==='/settings/model-policy') return <AppShell><ModelPolicy/></AppShell>;
  if(path==='/settings/policy') return <AppShell><PolicyCenter/></AppShell>;
  if(path==='/testing'||path==='/testing/regression') return <AppShell><Testing regression={path.endsWith('regression')}/></AppShell>;
  if(path.startsWith('/releases')) return <AppShell><Releases channels={path.endsWith('channels')} versions={path.endsWith('versions')}/></AppShell>;
  if(path==='/runtime/approvals'||path==='/my-work') return <AppShell><MyWork/></AppShell>;
  if(path==='/runtime'||path.startsWith('/runtime/')) return <AppShell><Runtime id={path==='/runtime/traces'?undefined:matchRoute('/runtime/:id',path)?.id} traces={path.endsWith('traces')}/></AppShell>;
  const content=path==='/design-system'||path==='/'||path==='/dashboard'?<DesignSystem />:path==='/resources/knowledge'?<Knowledge />:resource?.kind==='knowledge'?<KnowledgeDetail key={resource.id} id={resource.id} />:path==='/resources/retrieval'?<Retrieval />:path==='/resources/dependencies'?<DependencyImpact />:resource&&catalogs.some(item=>item.module===resource.kind)?<ResourceDetail kind={resource.kind} id={resource.id} />:resourceCatalog?<ResourceCatalog kind={resourceCatalog.module} />:path==='/agents'?<Agents />:agent?<AgentDetail key={agent.id} id={agent.id} builder={agent.view==='builder'} />:path==='/businesses/new'?<BusinessInterview />:path==='/businesses'?<Businesses />:business?<BusinessDetail key={business.id} id={business.id} view={business.view} />:path==='/security/users'?<Users />:user?<UserDetail id={user.id} />:path==='/security/organizations'?<Organizations />:catalog?<Catalog config={catalog} />:<Empty title="页面不存在" description="请从导航进入对应功能。" />;
  return <AppShell>{content}</AppShell>;
}
