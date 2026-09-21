import { AppShell } from './ui/AppShell';
import { DesignSystem } from './ui/DesignSystem';
import { useLocation, matchRoute } from './ui/router';
import { Users, UserDetail, Organizations } from './features/Security';
import { Catalog } from './features/Catalog';
import { catalogs } from './features/catalog-config';
import { Empty } from './ui/components';

export function App() {
  const location=useLocation(); const path=location.split('?')[0]; const user=matchRoute('/security/users/:id',path); const catalog=catalogs.find(config=>config.path===path);
  const content=path==='/design-system'||path==='/'||path==='/dashboard'?<DesignSystem />:path==='/security/users'?<Users />:user?<UserDetail id={user.id} />:path==='/security/organizations'?<Organizations />:catalog?<Catalog config={catalog} />:<Empty title="页面不存在" description="请从导航进入对应功能。" />;
  return <AppShell>{content}</AppShell>;
}
