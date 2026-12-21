/** Public F9 observation contract; consumes rendered UI facts, never component source. */
/** Formal product destinations; modal/state boards do not create synthetic routes. */
export const productRoutePatterns = [
  '/', '/dashboard', '/search', '/login', '/portal', '/h5', '/my-work',
  '/businesses', '/businesses/new', '/businesses/:id', '/businesses/:id/designer',
  '/businesses/:id/capabilities', '/businesses/:id/knowledge', '/businesses/:id/data', '/businesses/:id/data-access', '/businesses/:id/versions',
  '/resources/data-spaces', '/resources/data-spaces/:id', '/resources/data-tables/:id',
  '/data-qa/datasets', '/data-qa/datasets/new', '/data-qa/datasets/:id', '/data-qa/models', '/data-qa/models/:id', '/data-qa/explore',
  '/agents', '/agents/:id', '/agents/:id/builder', '/agents/:id/capabilities',
  '/agents/:id/knowledge', '/agents/:id/versions',
  '/agents/:id/testing', '/agents/:id/releases', '/agents/:id/references', '/agents/:agentId/my-work',
  '/resources/knowledge', '/resources/knowledge/:id', '/resources/requirements', '/resources/requirements/:id',
  '/resources/retrieval', '/resources/data-sources', '/resources/data-sources/:id',
  '/resources/capabilities', '/resources/capabilities/:id', '/resources/events', '/resources/events/:id',
  '/resources/plugins', '/resources/plugins/:id', '/resources/assets', '/resources/assets/:id', '/resources/dependencies',
  '/testing', '/testing/regression', '/testing/businesses/:id', '/testing/workflows', '/releases', '/releases/versions', '/releases/channels',
  '/runtime', '/runtime/approvals', '/runtime/traces', '/runtime/:id',
  '/security/users', '/security/users/:id', '/security/organizations',
  '/security/identity-providers', '/security/identity-bindings', '/security/audit',
  '/settings/models', '/settings/models/:id', '/settings/policy',
  '/settings/integration-identities',
  '/me/site-accounts', '/me/wechat', '/wechat-bind',
  '/conversation/:agentId', '/my-work/instances/:id', '/h5/instances/:id',
] as const;
export const productPrimaryNavigation = [
  { name: '工作台', path: '/dashboard' }, { name: '业务中心', path: '/businesses' },
  { name: '问数', path: '/data-qa/datasets' }, { name: '智能体中心', path: '/agents' },
  { name: '资源中心', path: '/resources/knowledge' },
  { name: '测试评估', path: '/testing' }, { name: '发布与运行', path: '/releases' },
  { name: '组织与安全', path: '/security/users' }, { name: '系统设置', path: '/settings/models' },
] as const;
export interface ProductControl { role: string; name: string; disabled: boolean; editable?: boolean }
export interface ProductObservation {
  path: string; heading: string; text: string; controls: ProductControl[];
  navigation: { name: string; path: string }[];
}
export interface ProductViolation { rule: string; detail: string }

export function auditProductObservation(view: ProductObservation): ProductViolation[] {
  const violations: ProductViolation[] = [];
  const add = (rule: string, detail: string) => violations.push({ rule, detail });
  if (!view.heading.trim() || !view.text.trim()) add('RENDER', 'A loaded product page must have visible content and a heading.');
  for (const control of view.controls) {
    if (control.name === '部署') {
      if (!/^\/businesses\/[^/]+\/(?:designer|versions)$/.test(view.path)) add('K03-CONTEXT', 'Workflow TEST deployment belongs beside a Frozen Business result.');
      if (/部署结果待核对|部署结果未知|部署状态：(?:待处理|处理中|待核对)/.test(view.text) && !control.disabled) add('K03-UNKNOWN', 'An unresolved deployment must offer read-only recovery, not another deployment write.');
    }
    if (/^(?:编辑业务能力权限|保存能力权限|编辑业务权限|保存业务权限)$/.test(control.name) && view.path !== '/security/business-roles') add('K03-CONTEXT', 'Business capability grants belong in the existing Business Role detail.');
    if (/业务模板|模板市场|模板商城|导入模板|从模板创建|Business\s+Template|Template\s+Marketplace/i.test(control.name)) add('UI-02', 'Business templates are not a product feature: ' + control.name);
    if (/API\s*(?:控制台|调试|console)|交互预览场景|设计系统工作区/i.test(control.name)) add('CTA', 'Unapproved product action: ' + control.name);
    if (/^\/agents\/[^/]+(?:\/|$)/.test(view.path)) {
      const ownedByBusiness = /Workflow|业务流程|业务规则|\bRule\b|权限策略|Permission|数据结构|Data\s*Schema|交互\s*Schema|UI\s*Schema|\bSLA\b|\bTrigger\b|Enterprise\s*(?:Capability|Binding)|企业能力绑定|业务状态/i.test(control.name);
      const mutation = /编辑|修改|保存|配置|绑定|删除|新增|创建|Edit|Save|Create|Delete/i.test(control.name);
      if (ownedByBusiness && ((mutation && !control.disabled) || control.editable)) add('UI-07', 'Business definition is readonly inside Agent: ' + control.name);
    }
  }
  if (/^\/(?:dashboard|businesses)(?:\/|$)/.test(view.path) && /(?:完成度|完整度|建模进度|建模完成|业务完成率|业务进度|completeness)[^\n%]{0,30}\s*\d+(?:\.\d+)?\s*%/i.test(view.text)) add('UI-03', 'Modeling completeness must use fact/readiness states, not fabricated percentages.');
  if (/平台管理员(?:自动|默认)(?:拥有|获得|具备)(?:业务)?审批|Agent\s*(?:编辑|修改|定义)业务流程|知识上传即(?:满足|确认)需求|模型(?:声称|声明)能力即验证/i.test(view.text)) add('TERMS', 'Rendered terminology contradicts a frozen responsibility boundary.');
  if (view.navigation.length && (view.navigation.length !== productPrimaryNavigation.length || view.navigation.some((item, index) => item.path !== productPrimaryNavigation[index]?.path || item.name.replace(/\s/g, '') !== productPrimaryNavigation[index]?.name))) {
    violations.push({ rule: 'NAV', detail: 'Primary navigation must contain exactly nine formal destinations in order.' });
  }
  if (view.path.startsWith('/resources/requirements')) {
    for (const control of view.controls) {
      if (/(?:新增|新建|创建|添加|手动录入)\s*(?:知识)?需求|手动创建|Create\s+(?:Knowledge\s+)?Requirement/i.test(control.name)) {
        violations.push({ rule: 'UI-01', detail: 'Knowledge Requirements must be generated: ' + control.name });
      }
    }
  }
  return violations;
}
