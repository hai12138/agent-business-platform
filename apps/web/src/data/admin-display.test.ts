import {describe,expect,it} from 'vitest';
import {adminDisplay,adminError,adminPrincipal,adminTone,adminResource,adminAction,adminScope,adminEffect,adminEnvironment,adminPermission,adminImportField,adminImportRoleState,adminDashboardTaskState,adminGovernanceValue} from './admin-display';

describe('administration display boundaries',()=>{
 it('translates finite lifecycle and mapping facts without changing their original values',()=>{
  const rows=[['enabled','启用','green'],['disabled','停用','muted'],['archived','已归档','muted'],['active','有效','green'],['inactive','无效','muted'],['unbound','已解绑','blue'],['success','成功','green'],['failed','失败','red'],['Pending','待处理','amber'],['Conflict','冲突','red'],['pending','待处理','blue'],['unmapped','待映射','blue'],['conflict','冲突','blue']];
  const before=structuredClone(rows);
  for(const [raw,label,tone] of rows){expect(adminDisplay(raw)).toBe(label);expect(adminTone(raw)).toBe(tone);}
  expect(rows).toEqual(before);
 });
 it('keeps principal kinds separate from state and open business fields',()=>{
  expect(adminPrincipal('human')).toBe('人员');expect(adminPrincipal('service')).toBe('服务身份');
  expect(adminDisplay('human')).toBe('human');expect(adminPrincipal('enabled')).toBe('enabled');
  expect(adminDisplay('employee')).toBe('employee');expect(adminPrincipal('employee')).toBe('employee');
 });
 it.each(['constructor','__proto__','toString','FutureState','自定义值（虚构）'])('preserves unknown or prototype key %s',value=>{
  expect(adminDisplay(value)).toBe(value);expect(adminPrincipal(value)).toBe(value);
 });
 it('explains only complete error codes and keeps arbitrary diagnostics unchanged',()=>{
  for(const value of ['profile_denied','Error: profile_denied','DataError: profile_denied'])expect(adminError(value)).toBe('操作未完成，请核对当前状态（错误码：profile_denied）');
  expect(adminError('PROFILE.V1:denied-42')).toBe('操作未完成，请核对当前状态（错误码：PROFILE.V1:denied-42）');
  for(const value of ['Error: upstream response unavailable','DataError: 已有中文说明','TypeError: profile_denied','https://example.invalid/private','profile_denied extra',''])expect(adminError(value)).toBe(value);
 });
});

describe('role policy display',()=>{
 it('labels current platform catalog additions and role state',()=>{
  expect(adminResource('platform_user_profile')).toBe('人员资料');expect(adminResource('menu_models')).toBe('模型菜单');expect(adminResource('installation_admin')).toBe('安装管理员权限');
  expect(adminResource('workflow_deployment')).toBe('流程部署');expect(adminAction('enable')).toBe('启用');expect(adminAction('access')).toBe('访问');expect(adminAction('test_connection')).toBe('测试连接');expect(adminDisplay('Draft')).toBe('草稿');
 });
 it('keeps scope, effect, environment and full menu permissions in separate contexts',()=>{
  expect(['self_owned','explicit_resources','organization','organization_unit','organization_subtree','all'].map(adminScope)).toEqual(['当前主体所有','精确资源 ID','有效成员所属组织','直接成员部门','成员部门及有效子树','当前策略边界内全部']);
  expect(['allow','deny'].map(adminEffect)).toEqual(['允许','明确拒绝']);expect(['TEST','PROD','default'].map(adminEnvironment)).toEqual(['测试环境','生产环境','默认环境']);
  expect(adminPermission('security.view')).toBe('组织与安全 · 查看');expect(adminPermission('businesses.versions.publish')).toBe('业务版本 · 发布');expect(adminPermission('businesses.designer.nodes.edit')).toBe('节点配置 · 编辑');
  expect(adminEnvironment('read')).toBe('read');expect(adminAction('TEST')).toBe('TEST');expect(adminPermission('security.publish')).toBe('security.publish');
 });
 it.each(['constructor','__proto__','toString','FutureValue','自定义值（虚构）'])('preserves unknown policy value %s in every context',value=>{
  for(const display of [adminResource,adminAction,adminScope,adminEffect,adminEnvironment,adminPermission])expect(display(value)).toBe(value);
 });
});

describe('import display context',()=>{
 it('labels only the declared user or organization difference fields',()=>{
  expect(['name','phone','department'].map(value=>adminImportField(value,'user'))).toEqual(['姓名','手机号','部门']);
  expect(['name','code','parent'].map(value=>adminImportField(value,'organization'))).toEqual(['名称','编码','父级']);
  expect(adminImportField('phone','organization')).toBe('phone');expect(adminImportField('code','user')).toBe('code');
 });
 it('labels only valid role import states, keeping invalid lifecycle input visibly unchanged',()=>{
  expect(['enabled','disabled'].map(adminImportRoleState)).toEqual(['启用','停用']);
  for(const value of ['Draft','Published','active','TEST','platform','自定义值（虚构）'])expect(adminImportRoleState(value)).toBe(value);
 });
 it.each(['constructor','__proto__','toString','FutureField'])('keeps unknown import key %s',value=>{
  expect(adminImportField(value,'user')).toBe(value);expect(adminImportField(value,'organization')).toBe(value);expect(adminImportRoleState(value)).toBe(value);
 });
});

describe('dashboard and governance context',()=>{
 it('labels only closed task states and retains the original Status colors',()=>{
  const states=['unclaimed','assigned','in_progress','completed','cancelled','intervention_required'];expect(states.map(adminDashboardTaskState)).toEqual(['待领取','已分配','处理中','已完成','已取消','需人工介入']);expect(states.map(adminTone)).toEqual(states.map(()=> 'blue'));
 });
 it('changes only the declared channel fallback display, never its stored choice',()=>{
  expect(adminGovernanceValue('channel_fallback','认证 H5')).toBe('认证移动端');expect(adminGovernanceValue('other','认证 H5')).toBe('认证 H5');expect(adminGovernanceValue('channel_fallback','TEST')).toBe('TEST');
 });
 it.each(['constructor','__proto__','toString','FutureState'])('preserves unknown value %s',value=>{expect(adminDashboardTaskState(value)).toBe(value);expect(adminGovernanceValue('channel_fallback',value)).toBe(value);});
});

// Runtime labels must not become protocol or persisted-value transformations.
it('labels only finite runtime, trace and audit display keys',async()=>{
 const {adminRuntimeState,adminTraceMetric,adminRecoveryField,adminAuditField}=await import('./admin-display');
 expect(adminRuntimeState('WAITING_EXTERNAL')).toBe('等待外部结果');expect(adminRuntimeState('NOT_STARTED')).toBe('未开始');
 expect(adminTraceMetric('latencyMs')).toBe('延迟（毫秒）');expect(adminTraceMetric('tokens')).toBe('词元用量');
 expect(adminRecoveryField('eventId')).toBe('事件 ID');expect(adminAuditField('actor')).toBe('主体');
 for(const value of ['constructor','__proto__','TEST raw user text'])for(const fn of [adminTraceMetric,adminRecoveryField,adminAuditField])expect(fn(value)).toBe(value);
});

it('limits catalog display translations to the owning module and field',async()=>{
 const {adminCatalogField,adminCatalogStatus}=await import('./admin-display');
 expect(adminCatalogField('capabilities','kind','Action')).toBe('操作');expect(adminCatalogField('channels','type','Web')).toBe('网页');expect(adminCatalogField('businesses','readiness','Ready')).toBe('就绪');expect(adminCatalogField('models','type','Embedding')).toBe('文本向量');
 expect(adminCatalogStatus('agents','Published')).toBe('已发布');expect(adminCatalogStatus('instances','Published')).toBe('Published');
 for(const value of ['constructor','__proto__','Custom Agent','Action'])expect(adminCatalogField('capabilities','input',value)).toBe(value);
 expect(adminCatalogField('constructor','type','Action')).toBe('Action');expect(adminCatalogField('capabilities','constructor','Action')).toBe('Action');
});
