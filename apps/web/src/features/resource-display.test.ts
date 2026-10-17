import {createElement} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {expect,it} from 'vitest';
import {Badge,Status} from '../ui/components';
import {catalogFor} from './catalog-config';
import {resourceDisplay,resourceError,resourceTone} from './resource-display';

it('maps resource labels while retaining unknown identifiers, names and schema tokens',()=>{
 const values=['Query','Action','Event','TEST','PROD','Candidate','Review','Passed','PASS','预期拒绝 PASS','Simulation / Mock'];
 expect(values.map(resourceDisplay)).toEqual(['查询','操作','事件','测试环境','生产环境','候选','审查中','Passed','通过','预期拒绝通过','模拟预览']);
 for(const value of ['Custom Business（虚构）','PostgreSQL','REST API','string','$.fields.name','constructor','__proto__','future_state'])expect(resourceDisplay(value)).toBe(value);
 expect(resourceDisplay(null)).toBe('—');expect(resourceDisplay(0)).toBe('0');
 expect(values).toEqual(['Query','Action','Event','TEST','PROD','Candidate','Review','Passed','PASS','预期拒绝 PASS','Simulation / Mock']);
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
