export const navigation = [
  { label: '工作台', path: '/dashboard', icon: 'home', children: [] },
  { label: '业务中心', path: '/businesses', icon: 'grid', children: [['业务列表', '/businesses'], ['创建业务', '/businesses/new']] },
  { label: '智能体中心', path: '/agents', icon: 'agent', children: [['智能体列表', '/agents']] },
  { label: '资源中心', path: '/resources/knowledge', icon: 'db', children: [['知识库', '/resources/knowledge'], ['知识需求', '/resources/requirements'], ['检索测试', '/resources/retrieval'], ['数据源', '/resources/data-sources'], ['API 接口', '/resources/data-sources?type=rest'], ['能力与契约', '/resources/capabilities'], ['事件接入', '/resources/events'], ['资产目录', '/resources/assets'], ['依赖影响', '/resources/dependencies']] },
  { label: '测试评估', path: '/testing', icon: 'test', children: [['调试与测试', '/testing'], ['回归测试', '/testing/regression']] },
  { label: '发布与运行', path: '/releases', icon: 'send', children: [['部署管理', '/releases'], ['版本与回滚', '/releases/versions'], ['渠道配置', '/releases/channels'], ['业务实例', '/runtime'], ['待办审批', '/runtime/approvals'], ['执行链与异常', '/runtime/traces']] },
  { label: '组织与安全', path: '/security/users', icon: 'shield', children: [['用户', '/security/users'], ['组织架构', '/security/organizations'], ['平台角色', '/security/platform-roles'], ['业务角色', '/security/business-roles'], ['身份映射', '/security/identity-bindings'], ['审计', '/security/audit']] },
  { label: '系统设置', path: '/settings/models', icon: 'setting', children: [['模型配置', '/settings/models'], ['平台模型策略', '/settings/model-policy'], ['策略与授权', '/settings/policy']] },
];

export function resourceNavigationActive(path:string,location:string):boolean {
  const [pathname,query]=location.split('?'),api=new URLSearchParams(query).get('type')==='rest';
  if(path==='/resources/data-sources?type=rest')return pathname==='/resources/data-sources'&&api;
  if(path==='/resources/data-sources'&&api&&pathname===path)return false;
  return pathname===path||pathname.startsWith(path+'/');
}
