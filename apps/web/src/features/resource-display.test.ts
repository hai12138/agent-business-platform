import {createElement} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {expect,it} from 'vitest';
import {Badge,Status} from '../ui/components';
import {catalogFor} from './catalog-config';
import {initialRecords} from '../data/fixtures';
import {contentOperationDisplay,pluginDisplay,resourceDisplay,resourceError,resourceTone} from './resource-display';

it('maps resource labels while retaining unknown identifiers, names and schema tokens',()=>{
 const values=['Query','Action','Event','TEST','PROD','Candidate','Review','Passed','PASS','预期拒绝 PASS','Simulation / Mock'];
 expect(values.map(resourceDisplay)).toEqual(['查询','操作','事件','测试环境','生产环境','候选','审查中','Passed','通过','预期拒绝通过','模拟预览']);
 for(const value of ['Custom Business（虚构）','PostgreSQL','REST API','string','$.fields.name','constructor','__proto__','future_state'])expect(resourceDisplay(value)).toBe(value);
 expect(resourceDisplay(null)).toBe('—');expect(resourceDisplay(0)).toBe('0');
 expect(values).toEqual(['Query','Action','Event','TEST','PROD','Candidate','Review','Passed','PASS','预期拒绝 PASS','Simulation / Mock']);
});
it('localizes all six content receipt operations without modifying their wire values',()=>{
 const receipts=['file.create','file.disable','knowledge_asset.create','knowledge_asset.update','knowledge_asset.ingest','knowledge_asset.disable'].map(operation=>({operation,key:'receipt-key（虚构）'})),before=structuredClone(receipts);
 expect(receipts.map(receipt=>contentOperationDisplay(receipt.operation))).toEqual(['上传文件','停用文件','创建知识草稿','更新知识草稿','记录处理请求','停用知识库']);
 for(const value of ['future.operation','constructor','__proto__'])expect(contentOperationDisplay(value)).toBe(value);
 expect(receipts).toEqual(before);expect(resourceDisplay('file.create')).toBe('file.create');
});
it('localizes knowledge references without changing generated-only catalog structure or original values',()=>{
 const requirement=catalogFor('requirements'),knowledge=catalogFor('knowledge');
 expect(requirement.fields.map(field=>[field.key,field.label])).toEqual([['business','业务引用'],['knowledge','知识引用'],['version','知识版本']]);
 expect(requirement.readonly).toBe(true);expect(requirement.initialStatus).toBe('Missing Dependency');expect(requirement.path).toBe('/resources/requirements');
 expect(knowledge.initialStatus).toBe('Draft');expect(knowledge.path).toBe('/resources/knowledge');expect(knowledge.fields.map(field=>field.key)).toEqual(['version','access','model','documents']);
});
it('localizes plugin metadata only at display boundaries without broadening general schema mapping',()=>{
 const values=['sla','calendar','trigger','notification','boolean','integer','text','resource_reference','plugin','service_identity','channel','data_egress_policy','Capability Provider','Service','Built-in','compatible','Approved','TEST','Installed'];
 const before=[...values];
 expect(values.map(pluginDisplay)).toEqual(['服务时限','日历','触发器','通知','布尔值','整数','文本','资源引用','插件','服务身份','渠道','数据外发策略','企业能力提供方','服务','内置','兼容','已批准','测试环境','已安装']);
 for(const value of ['constructor','__proto__','Future plugin（虚构）','string','platform.capability.v1','config-demo-v1','credential://demo/adapter'])expect(pluginDisplay(value)).toBe(value);
 for(const value of ['boolean','integer','text','notification'])expect(resourceDisplay(value)).toBe(value);
 expect(values).toEqual(before);
});
it('localizes the plugin catalog and fixed fixture description while retaining stored facts',()=>{
 const config=catalogFor('plugins'),plugin=initialRecords().find(row=>row.id==='plugin1')!;
 expect(config.title).toBe('通用插件注册表');expect(config.path).toBe('/resources/plugins');expect(config.initialStatus).toBe('enabled');
 expect(config.fields.map(field=>[field.key,field.label])).toEqual([['version','版本'],['type','插件类型'],['contract','契约'],['credential_ref','凭据引用']]);
 expect(plugin.description).toBe('通用插件 · 公共契约适配');expect(plugin.name).toBe('企业能力适配器');expect(plugin.status).toBe('enabled');
 expect(plugin.fields).toEqual({version:'1.0.0',type:'Capability Provider',contract:'platform.capability.v1',credential_ref:'credential://demo/adapter',lifecycle:'Enabled',origin:'Built-in',manifest:'configuration_schema / accepted_events / emitted_events / credential_refs / network_policy / compatibility',network_policy:'仅已批准目标',compatibility:'compatible',security_review:'Approved',configuration_snapshot:'config-demo-v1',owner:'平台团队'});
});
it('preserves the shared status tone for every resource lifecycle and receipt state',()=>{
 for(const value of ['Detected','Candidate','Review','Test','Published','Disabled','Deprecated','Draft','Frozen','Archived','Enabled','Installed','Security Review','enabled','disabled','archived','active','inactive','success','failed','queued','dispatching','passed','result_unknown','rejected','running','completed','unknown','Needs Confirmation','Missing Dependency','Conflict','待核对','custom']){
  const original=renderToStaticMarkup(createElement(Status,{value}));
  const translated=renderToStaticMarkup(createElement(Badge,{tone:resourceTone(value),children:resourceDisplay(value)}));
  expect(translated.match(/class="([^"]+)"/)?.[1]).toBe(original.match(/class="([^"]+)"/)?.[1]);
 }
});
it('gives opaque codes a Chinese explanation without rewriting existing explanations',()=>{
 expect(resourceError('integration.binding:stale')).toBe('资源操作未完成，请核对当前状态（错误码：integration.binding:stale）');
 expect(resourceError('配置已变化，请重新读取')).toBe('配置已变化，请重新读取');
});
it('translates only integration catalog labels while preserving all option values and routes',()=>{
 const source=catalogFor('data-sources'),capability=catalogFor('capabilities'),asset=catalogFor('assets');
 expect(source.fields.map(field=>[field.key,field.label])).toEqual([['type','类型'],['endpoint','连接地址'],['credential_ref','凭据引用'],['environment','环境']]);
 expect(source.fields.find(field=>field.key==='environment')?.options).toEqual(['TEST','PROD']);expect(source.path).toBe('/resources/data-sources');
 expect(capability.description).toBe('企业能力、已发布业务能力与提供方绑定。');expect(capability.fields.find(field=>field.key==='scope')?.options).toEqual(['enterprise','business']);expect(capability.fields.find(field=>field.key==='kind')?.options).toEqual(['Query','Action']);
 expect(asset.title).toBe('资产注册与谱系');expect(asset.initialStatus).toBe('Published');expect(asset.fields.find(field=>field.key==='lineage')?.label).toBe('谱系');
});
