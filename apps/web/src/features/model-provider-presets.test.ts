import {describe,expect,it} from 'vitest';
import type {ModelConfiguration} from '../data/model-governance';
import {applyModelProviderPreset,customModelProvider,modelConnectionIssues,modelProviderChoice,modelProviderHelp,modelProviderPresets,presetReasoning} from './model-provider-presets';

const config:ModelConfiguration={name:'Example model',provider:'OpenAI-compatible',model_id:'my-chat-model',endpoint:'https://api.example.com/v1',type:'Chat',location:'cloud',environment:'TEST',credential_reference:null};
describe('model connection form validation',()=>{
  it.each(['name','provider','model_id'] as const)('rejects missing %s before save',field=>{
    expect(modelConnectionIssues({...config,[field]:'   '})).toHaveLength(1);
  });
  it.each([['name',161],['provider',81],['model_id',201]] as const)('enforces the existing %s limit', (field,length)=>{
    expect(modelConnectionIssues({...config,[field]:'x'.repeat(length)})).toHaveLength(1);
  });
  it.each(['https://api.example.com','https://api.example.com/v1','https://api.deepseek.com/chat/completions'])('accepts metadata HTTPS example %s without contacting it',endpoint=>{
    expect(modelConnectionIssues({...config,endpoint})).toEqual([]);
  });
  it.each(['','api.example.com/v1','https:api.example.com','ftp://api.example.com','http://api.example.com','https://@api.example.com','https://user:secret@api.example.com','https://api.example.com?key=secret','https://api.example.com?','https://api.example.com#secret','https://api.example.com#','https://api.example.com/has space','https://api.example.com\\private','https://api.example.com:65536','http://localhost:8080'])('rejects invalid or secret-bearing cloud URL %s',endpoint=>{
    const issues=modelConnectionIssues({...config,endpoint});expect(issues).toHaveLength(1);expect(issues[0]).not.toContain('secret');
  });
  it.each(['http://localhost:8080/v1','http://127.0.0.1:8080/v1','http://[::1]:8080/v1'])('accepts exact local draft URL %s',endpoint=>{
    expect(modelConnectionIssues({...config,location:'local',endpoint})).toEqual([]);
  });
  it.each(['http://127.1:8080','http://2130706433','http://0x7f000001','http://169.254.169.254','http://8.8.8.8','http://localhost:65536'])('keeps numeric aliases, link-local and public addresses denied %s',endpoint=>{
    expect(modelConnectionIssues({...config,location:'local',endpoint})).toHaveLength(1);
  });
  it.each(['http://localhost.example.com','http://10.0.0.1'])('accepts an intranet http address %s for a local model',endpoint=>{
    expect(modelConnectionIssues({...config,location:'local',endpoint})).toEqual([]);
  });
  it('preserves custom metadata provider names rather than inventing protocol support',()=>{
    expect(modelProviderChoice('Existing enterprise gateway')).toBe(customModelProvider);
    expect(modelConnectionIssues({...config,provider:'Existing enterprise gateway'})).toEqual([]);
    expect(modelProviderHelp('Existing enterprise gateway').hint).toContain('不代表平台已支持其协议');
    expect(modelProviderChoice('DeepSeek')).toBe('DeepSeek');
    expect(modelProviderChoice('阿里百炼')).toBe('阿里百炼');
  });
  it('fills the Bailian embedding preset without storing a key or claiming a live call',()=>{
    const next=applyModelProviderPreset(config,'阿里百炼');
    expect(next).toMatchObject({provider:'阿里百炼',model_id:'text-embedding-v4',endpoint:'https://dashscope.aliyuncs.com/compatible-mode/v1',type:'Chat',credential_reference:null});
    expect(modelProviderHelp('阿里百炼').hint).toContain('对话、向量、视觉和重排模型都可以');
    expect(modelConnectionIssues(next)).toEqual([]);
  });
  it('fills the generic OpenAI-compatible preset with a root endpoint and approval hint',()=>{
    const next=applyModelProviderPreset({...config,provider:'DeepSeek',endpoint:'https://api.deepseek.com/chat/completions',model_id:'deepseek-flash'},'OpenAI-compatible');
    expect(next).toMatchObject({provider:'OpenAI-compatible',endpoint:'https://api.example.com/v1',model_id:'my-chat-model',location:'cloud'});
    const help=modelProviderHelp('OpenAI-compatible');
    expect(modelProviderPresets.find(item=>item.value==='OpenAI-compatible')?.label).toBe('OpenAI 兼容（通用）');
    expect(help.hint).toContain('/chat/completions');
    expect(help.hint).toContain('管理员批准');
    expect(help.hint).not.toContain('仅配置');
    expect(modelConnectionIssues(next)).toEqual([]);
  });
  it('fills the local model preset with a loopback HTTP endpoint and local location',()=>{
    const next=applyModelProviderPreset(config,'OpenAI-compatible-local');
    expect(next).toMatchObject({provider:'OpenAI-compatible-local',endpoint:'http://localhost:11434/v1',model_id:'llama3.1',location:'local'});
    expect(modelConnectionIssues(next)).toEqual([]);
    expect(modelProviderChoice('OpenAI-compatible-local')).toBe('OpenAI-compatible-local');
  });
  it('localizes provider and address feedback without changing validation or exposing supplied secrets',()=>{
    expect(modelConnectionIssues({...config,provider:''})).toEqual(['供应商 / 兼容协议须填写 1–80 个字符']);
    expect(modelConnectionIssues({...config,model_id:''})).toEqual(['模型 ID须填写 1–200 个字符']);
    expect(modelConnectionIssues({...config,endpoint:'https://user:secret@api.example.com'})).toEqual(['API 地址须为有效 HTTPS 地址，不能含账号、密码、查询参数或片段；HTTP 地址仅限位置为“本地”的模型，且须是回环或内网地址']);
    for(const endpoint of ['http://host.docker.internal:18099/v1','http://192.168.1.20:8000/v1','http://10.0.0.5/v1'])expect(modelConnectionIssues({...config,provider:'OpenAI-compatible-local',location:'local',endpoint})).toEqual([]);
    for(const endpoint of ['http://169.254.169.254/v1','http://8.8.8.8/v1','http://127.1:8000/v1'])expect(modelConnectionIssues({...config,provider:'OpenAI-compatible-local',location:'local',endpoint})).toHaveLength(1);
    expect(modelConnectionIssues({...config,location:'cloud',endpoint:'http://192.168.1.20:8000/v1'})).toHaveLength(1);
    expect(modelProviderHelp('Custom Provider').hint).toBe('填写该供应商的非秘密配置；未知供应商可保存草稿，但不代表平台已支持其协议。');
  });
});

describe('reasoning presets (analyst highest reasoning)',()=>{
  it('fills the vendor switch for Chat presets and leaves DeepSeek official to its fixed route',()=>{
    expect(presetReasoning('阿里百炼')).toBe('qwen');
    expect(presetReasoning('OpenAI-compatible')).toBe('openai_effort');
    expect(presetReasoning('OpenAI-compatible-local')).toBe('vllm_template');
    expect(presetReasoning('DeepSeek')).toBeUndefined();
    expect(applyModelProviderPreset({...config,provider:'DeepSeek',type:'Chat'},'阿里百炼').reasoning).toBe('qwen');
    expect(applyModelProviderPreset({...config,type:'Chat',reasoning:'qwen'},'DeepSeek').reasoning).toBeUndefined();
  });
  it('keeps an explicit choice and does not touch non-Chat models',()=>{
    expect(applyModelProviderPreset({...config,type:'Chat',reasoning:'glm'},'阿里百炼').reasoning).toBe('glm');
    expect(applyModelProviderPreset({...config,type:'Embedding'},'阿里百炼').reasoning).toBeUndefined();
  });
});
