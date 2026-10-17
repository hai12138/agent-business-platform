import { expect,it } from 'vitest';
import { modelDisplay,modelError } from './model-display';
import { modelCapabilities,modelTasks } from './system-admin';
import { catalogFor } from '../features/catalog-config';

it('localizes model labels while keeping the existing capability search words and raw values',()=>{
 expect(modelCapabilities.map(modelDisplay)).toEqual(['对话生成','推理','工具调用','结构化输出','流式输出','文本向量','视觉理解','检索重排']);
 expect(modelCapabilities).toEqual(['Chat','Reasoning','ToolCalling','StructuredOutput','Streaming','Embedding','Vision','Rerank']);
 expect(modelTasks.map(([key,,capability])=>[key,capability])).toEqual([
  ['business_modeling','Reasoning'],['structured_extraction','StructuredOutput'],['workflow_analysis','Reasoning'],
  ['document_vision','Vision'],['test_generation','Reasoning'],['background_evaluation','Reasoning'],
 ]);
 expect(['Reranker','TEST','PROD','local','cloud','passed','failed','Draft','Previewed'].map(modelDisplay)).toEqual(['检索重排','测试环境','生产环境','本地','云端','通过','失败','草稿','已预览']);
 expect(['agents','knowledge','policies','platform_ai','agent_runtime'].map(modelDisplay)).toEqual(['智能体','知识','策略','平台人工智能资源池','智能体运行资源池']);
});

it('uses own-property labels and leaves unknown identifiers, references and arbitrary names intact',()=>{
 for(const value of ['constructor','toString','__proto__','future_status','DeepSeek','credential://demo/model-local-test-key','Chat（虚构自定义名）'])expect(modelDisplay(value)).toBe(value);
 expect(modelDisplay(3)).toBe('3');expect(modelDisplay(false)).toBe('false');expect(modelDisplay(null)).toBe('—');expect(modelDisplay(undefined)).toBe('—');
});

it('localizes resource and action labels without changing authorization identifiers',()=>{
 const values=['model_credential','model_registry','read','provision','use','revoke','test_connection'];
 expect(values.map(modelDisplay)).toEqual(['模型凭据','模型注册表','读取','录入','使用','撤销','连接测试']);
 expect(values.join('/')).toBe('model_credential/model_registry/read/provision/use/revoke/test_connection');
 expect(modelDisplay('plugin_manifest')).toBe('plugin_manifest');expect(modelDisplay('future_action')).toBe('future_action');expect(modelDisplay('constructor')).toBe('constructor');
});

it('adds a Chinese explanation only to an opaque error code and retains existing explanations',()=>{
 expect(modelError('model.not_ready:current')).toBe('模型操作未完成，请核对后重新读取（错误码：model.not_ready:current）');
 expect(modelError('模型配置已变化，请重新复核')).toBe('模型配置已变化，请重新复核');
 expect(modelError('Error: 模型配置已变化')).toBe('Error: 模型配置已变化');
 expect(modelError('请求失败（错误码：invalid_response）')).toBe('请求失败（错误码：invalid_response）');
 expect(modelError('')).toBe('');
});

it('localizes the model catalog labels without translating persisted option values',()=>{
 const model=catalogFor('models'),policy=catalogFor('policies');
 expect(model.fields.find(field=>field.key==='model_id')?.label).toBe('模型 ID');
 expect(model.fields.find(field=>field.key==='endpoint')?.label).toBe('基础地址');
 expect(model.fields.find(field=>field.key==='credential_ref')?.label).toBe('凭据引用');
 expect(model.fields.find(field=>field.key==='type')?.options).toEqual(['Chat','Embedding','Vision','Reranker']);
 expect(model).toMatchObject({path:'/settings/models',initialStatus:'disabled'});
 expect(policy.description).toBe('从模型注册表选择模型，管理额度与超时。');
 expect(policy).toMatchObject({path:'/settings/model-policy',initialStatus:'enabled'});
});
