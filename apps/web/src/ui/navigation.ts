export interface NavigationTab { label: string; path: string }
export interface NavigationChild extends NavigationTab { sub?: NavigationTab[] }
export interface NavigationItem { label: string; path: string; icon: string; areaTabs?: boolean; children: NavigationChild[] }

export const navigation: NavigationItem[] = [
  { label: '工作台', path: '/dashboard', icon: 'home', children: [] },
  { label: '业务中心', path: '/businesses', icon: 'grid', areaTabs: false, children: [{ label: '业务列表', path: '/businesses' }, { label: '创建业务', path: '/businesses/new' }] },
  { label: '问数', path: '/data-qa/datasets', icon: 'db', children: [{ label: '数据集', path: '/data-qa/datasets' }, { label: '问数模型', path: '/data-qa/models' }, { label: '探索', path: '/data-qa/explore' }] },
  { label: '智能体中心', path: '/agents', icon: 'agent', children: [{ label: '智能体列表', path: '/agents' }] },
  { label: '资源中心', path: '/resources/knowledge', icon: 'db', children: [
    { label: '知识库', path: '/resources/knowledge', sub: [{ label: '知识库', path: '/resources/knowledge' }, { label: '检索测试', path: '/resources/retrieval' }, { label: '知识需求', path: '/resources/requirements' }] },
    { label: '资料库', path: '/resources/data-spaces' },
    { label: '数据源', path: '/resources/data-sources', sub: [{ label: '数据源', path: '/resources/data-sources' }, { label: '能力与契约', path: '/resources/capabilities' }, { label: '事件接入', path: '/resources/events' }] },
    { label: 'API 接口', path: '/resources/data-sources?type=rest' },
  ] },
  { label: '测试评估', path: '/testing', icon: 'test', children: [{ label: '业务测试', path: '/testing' }, { label: '回归测试', path: '/testing/regression' }] },
  { label: '发布与运行', path: '/releases', icon: 'send', children: [
    { label: '发布管理', path: '/releases', sub: [{ label: '发布概览', path: '/releases' }, { label: '版本对比', path: '/releases/versions' }, { label: '渠道配置', path: '/releases/channels' }] },
    { label: '运行监控', path: '/runtime', sub: [{ label: '业务实例', path: '/runtime' }, { label: '待办审批', path: '/runtime/approvals' }, { label: '执行链与异常', path: '/runtime/traces' }] },
  ] },
  { label: '组织与安全', path: '/security/users', icon: 'shield', children: [{ label: '人员', path: '/security/users' }, { label: '组织架构', path: '/security/organizations' }, { label: '审计', path: '/security/audit' }] },
  { label: '系统设置', path: '/settings/models', icon: 'setting', children: [
    { label: '模型配置', path: '/settings/models' },
    { label: '集成身份', path: '/settings/integration-identities' },
  ] },
];

export function navigationArea(location: string): NavigationItem | undefined {
  const pathname = location.split(/[?#]/)[0];
  return navigation.find(item => item.path.split('/')[1] === pathname.split('/')[1] || (item.path === '/releases' && pathname.startsWith('/runtime')));
}

export function resourceNavigationActive(path:string,location:string):boolean {
  const [pathname,query]=location.split('?'),api=new URLSearchParams(query).get('type')==='rest';
  if(path==='/resources/data-sources?type=rest')return pathname==='/resources/data-sources'&&api;
  if(path==='/resources/data-sources'&&api&&pathname===path)return false;
  if(path==='/resources/data-spaces'&&pathname.startsWith('/resources/data-tables/'))return true;
  return pathname===path||pathname.startsWith(path+'/');
}
