import {expect,it} from 'vitest';
import type {RecordModel} from './contracts';
import {roleDisplay} from './role-display';

// Synthetic records only; the legacy suffix is fictional, never an installed role code.
const presets=[
  ['platform_access_administrator','Access Control Administrator','Explicit bounded access administration; no Business authority','访问控制管理员','明确范围内的访问权限管理；不包含业务办理权限。'],
  ['local-product-test-20261009','Local product TEST access','Approved P1-P5: 25 Platform ALLOW TEST policies; no bootstrap or tester changes.','本地产品测试权限','已批准 P1-P5 范围内的 25 条平台测试环境允许策略；不修改初始化授权或测试人员。'],
  ['local-model-enable-00000001-admin','Local exact TEST model enable','Approved 0069 rollout: one Human, one TEST model, enable only. No credential or Provider authority.','本地指定模型启用（测试环境）','已批准的 0069 上线范围：一名人员、一个测试环境模型，仅允许启用；不包含凭据或供应商权限。'],
  ['local-platform-test-admin-20261009','Local Platform TEST administrator','Approved fixed 111 Platform ALLOW all TEST actions for one Human; no fee or execution admission.','本地平台测试环境管理员','已批准固定的 111 项平台测试环境全范围允许操作，仅授予一名人员；不包含费用或执行准入。'],
  ['local-model-credential-test-20261009','Local model credential TEST access','Approved five TEST model credential permissions for one reviewed Registry and one Human; no Provider admission.','本地模型凭据测试权限','已批准针对一个已复核模型配置和一名人员的 5 项测试环境模型凭据相关权限；不包含供应商调用准入。'],
  ['local-model-key-00000002-admin','Local exact TEST model Key and test','Approved four actions on one TEST model for one Human. No provider runtime, budget, egress or other credential authority.','本地指定模型密钥与测试权限（测试环境）','已批准一名人员对一个测试环境模型执行四项操作；不包含供应商运行、预算、数据出站或其他凭据权限。'],
  ['installation_super_admin','部署超级管理员','All known functions in this installation; DENY, Owner and execution safety remain mandatory.','部署超级管理员','本部署中的全部已知功能；仍须遵守明确拒绝、所有者约束及执行安全规则。'],
] as const;
const record=([code,name,description]:readonly string[]):RecordModel=>({id:'00000000-0000-4000-8000-000000000001',module:'platform-roles',name,description,fields:{code},status:'enabled',source:'api',revision:1,updatedAt:'2026-10-18T00:00:00Z',links:[]});

it.each(presets)('displays only the exact %s preset without changing its stored record',(code,name,description,zhName,zhDescription)=>{
  const role=record([code,name,description]),before=structuredClone(role);
  expect(roleDisplay(role)).toEqual({name:zhName,description:zhDescription});expect(role).toEqual(before);
});
it('preserves custom text, other catalogs, preview data and unrecognized or prototype codes',()=>{
  for(const preset of presets){
    const role=record(preset);
    const others=[{...role,name:'Custom Administrator（虚构）'},{...role,description:'Custom purpose（虚构）'},{...role,module:'business-roles' as const},{...role,source:'mock' as const},...['custom_code','constructor','__proto__','toString'].map(code=>({...role,fields:{code}}))];
    for(const item of others)expect(roleDisplay(item)).toEqual({name:item.name,description:item.description});
  }
});
it('matches only the complete legacy code shape together with both original texts',()=>{
  const role=record(presets[2]);
  for(const code of ['local-model-enable-0000001-admin','local-model-enable-000000001-admin','local-model-enable-0000000g-admin','prefix-local-model-enable-00000001-admin','local-model-enable-00000001-admin-extra','local-model-enable-00000001-admin\n']){
    const item={...role,fields:{code}};expect(roleDisplay(item)).toEqual({name:role.name,description:role.description});
  }
});
it('matches only the complete verified model-key code shape without using an installed target ID',()=>{
  const role=record(presets[5]);
  expect(roleDisplay({...role,fields:{code:'local-model-key-abcdef01-admin'}})).toEqual({name:presets[5][3],description:presets[5][4]});
  for(const code of ['local-model-key-0000002-admin','local-model-key-000000002-admin','local-model-key-0000000g-admin','local-model-key-ABCDEF01-admin','prefix-local-model-key-00000002-admin','local-model-key-00000002-admin-extra','local-model-key-00000002-admin\n']){
    const item={...role,fields:{code}};expect(roleDisplay(item)).toEqual({name:role.name,description:role.description});
  }
});
