import { describe, expect, it } from 'vitest';
import { auditProductObservation, type ProductObservation } from './product-policy';
import { isProductRoute } from './product-routes';
import { navigation } from './navigation';

const observation = (change: Partial<ProductObservation> = {}): ProductObservation => ({
  path: '/resources/requirements', heading: '知识需求', text: '业务分析生成的知识需求',
  controls: [{ role: 'button', name: '查看需求', disabled: false }], navigation: [], ...change,
});

describe('frozen product observation contract', () => {
  it('keeps K03 actions in their approved contexts and unresolved deployments read-only', () => {
    const deploy = { role: 'button', name: '部署到测试环境', disabled: false };
    for (const path of ['/businesses/biz1/designer', '/businesses/biz1/versions']) {
      expect(auditProductObservation(observation({ path, text: 'Frozen 版本，可部署', controls: [deploy] }))).toEqual([]);
      expect(auditProductObservation(observation({ path, text: '部署结果待核对', controls: [deploy] })).map(item => item.rule)).toContain('K03-UNKNOWN');
      expect(auditProductObservation(observation({ path, text: '部署结果待核对', controls: [{ ...deploy, disabled: true }, { role: 'button', name: '读取部署状态', disabled: false }] }))).toEqual([]);
    }
    for (const path of ['/releases', '/agents/agent1/builder', '/businesses']) {
      expect(auditProductObservation(observation({ path, controls: [deploy] })).map(item => item.rule)).toContain('K03-CONTEXT');
    }
    for (const name of ['编辑业务能力权限', '保存能力权限', '编辑业务权限', '保存业务权限']) {
      const controls = [{ role: 'button', name, disabled: false }];
      expect(auditProductObservation(observation({ path: '/security/business-roles', controls }))).toEqual([]);
      expect(auditProductObservation(observation({ path: '/security/platform-roles', controls })).map(item => item.rule)).toContain('K03-CONTEXT');
    }
  });
  it('rejects template and invented API-console actions, but permits independent Business derivation', () => {
    for (const name of ['从业务模板创建', '导入模板', '模板市场', '用户 API 控制台', '交互预览场景']) {
      expect(auditProductObservation(observation({ path: '/businesses', controls: [{ role: 'button', name, disabled: false }] })).length, name).toBeGreaterThan(0);
    }
    expect(auditProductObservation(observation({ path: '/businesses', controls: [{ role: 'button', name: '基于现有业务衍生', disabled: false }] }))).toEqual([]);
  });
  it('rejects fabricated modeling percentages, not measured test-result ratios', () => {
    expect(auditProductObservation(observation({ path: '/dashboard', text: '采购业务\n完成度 82%' })).map(item => item.rule)).toContain('UI-03');
    expect(auditProductObservation(observation({ path: '/businesses/biz1/designer', text: '建模进度\n91%' })).map(item => item.rule)).toContain('UI-03');
    expect(auditProductObservation(observation({ path: '/testing', text: '测试成功率 90% (9/10)' }))).toEqual([]);
    expect(auditProductObservation(observation({ path: '/dashboard', text: 'Design Ready\nNeeds Confirmation' }))).toEqual([]);
  });
  it('rejects Business-definition edits in Agent Builder while allowing readonly provenance and assembly actions', () => {
    for (const name of ['编辑 Workflow', '保存业务规则', '修改权限策略', '编辑数据结构', '编辑交互 Schema', '编辑 SLA', '修改 Trigger', '绑定 Enterprise Capability']) {
      expect(auditProductObservation(observation({ path: '/agents/agent1/builder', controls: [{ role: 'button', name, disabled: false }] })).map(item => item.rule), name).toContain('UI-07');
    }
    expect(auditProductObservation(observation({ path: '/agents/agent1/builder', controls: [{ role: 'textbox', name: 'Business Workflow', disabled: false, editable: true }] })).map(item => item.rule)).toContain('UI-07');
    expect(auditProductObservation(observation({ path: '/agents/agent1/builder', controls: [{ role: 'textbox', name: 'Business Workflow', disabled: false, editable: false }, { role: 'button', name: '选择业务', disabled: false }, { role: 'button', name: '查看业务定义', disabled: false }] }))).toEqual([]);
  });
  it('flags misleading terminology without prohibiting canonical ownership explanations', () => {
    expect(auditProductObservation(observation({ text: '平台管理员自动拥有审批权限' })).map(item => item.rule)).toContain('TERMS');
    expect(auditProductObservation(observation({ text: 'Agent 编辑业务流程' })).map(item => item.rule)).toContain('TERMS');
    expect(auditProductObservation(observation({ text: '平台管理员不自动获得业务审批权。Enterprise Capability → Published Business Capability → Agent' }))).toEqual([]);
  });
  it('fails closed when browser rendering is empty instead of accepting absence of forbidden CTAs', () => {
    expect(auditProductObservation(observation({ heading: '', text: '' })).map(item => item.rule)).toContain('RENDER');
  });
  it('keeps exactly the nine formal primary navigation destinations (问数 added 2026-12-03) and rejects invented sections', () => {
    const expected = [
      ['工作台', '/dashboard'], ['业务中心', '/businesses'], ['问数', '/data-qa/datasets'], ['智能体中心', '/agents'], ['资源中心', '/resources/knowledge'],
      ['测试评估', '/testing'], ['发布与运行', '/releases'], ['组织与安全', '/security/users'], ['系统设置', '/settings/models'],
    ];
    expect(navigation.map(item => [item.label, item.path])).toEqual(expected);
    const links = expected.map(([name, path]) => ({ name, path }));
    expect(auditProductObservation(observation({ navigation: links }))).toEqual([]);
    expect(auditProductObservation(observation({ navigation: [...links, { name: 'Plugin Registry', path: '/resources/plugins' }] })).map(item => item.rule)).toContain('NAV');
    expect(auditProductObservation(observation({ navigation: links.slice(1) })).map(item => item.rule)).toContain('NAV');
  });
  it('accepts formal destinations and rejects unknown tabs, resources and encoded path escapes', () => {
    for (const path of ['/businesses/new', '/businesses/biz1/designer', '/agents/agent1/builder', '/resources/requirements/requirement1', '/releases/channels', '/security/identity-bindings', '/my-work/instances/instance1', '/settings/integration-identities', '/me/site-accounts']) expect(isProductRoute(path), path).toBe(true);
    for (const path of ['/business-templates', '/releases/not-a-page', '/businesses/biz1/not-a-tab', '/agents/agent1/not-a-tab', '/resources/users/u1', '/settings/models/id/extra', '/agents/%2F', '/agents/%2e%2e', '/agents/%ZZ']) expect(isProductRoute(path), path).toBe(false);
  });
  it('rejects manual requirement creation without banning legitimate knowledge asset creation', () => {
    const invalid = auditProductObservation(observation({ controls: [{ role: 'button', name: '新增知识需求', disabled: false }] }));
    expect(invalid.map(item => item.rule)).toContain('UI-01');
    expect(auditProductObservation(observation())).toEqual([]);
    expect(auditProductObservation(observation({ path: '/resources/knowledge', heading: '知识库', controls: [{ role: 'button', name: '新建知识库', disabled: false }] }))).toEqual([]);
  });
});
