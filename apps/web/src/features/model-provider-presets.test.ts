import {describe,expect,it} from 'vitest';
import type {ModelConfiguration} from '../data/model-governance';
import {modelEndpointWarnings,applyModelProviderPreset,applyModelType,autoModelName,detectModelType,reasoningConfigurable,followAutoName,initialModelConfiguration,modelProtocolLabel,presetPrefill,customModelProvider,modelConnectionIssues,modelProviderChoice,modelProviderHelp,modelProviderPresets,presetReasoning,plaintextPublicHttpIssue,plaintextRiskApplicable,withGuessedLocation} from './model-provider-presets';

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
  it.each(['','api.example.com/v1','https:api.example.com','ftp://api.example.com','https://@api.example.com','https://user:secret@api.example.com','https://api.example.com?key=secret','https://api.example.com?','https://api.example.com#secret','https://api.example.com#','https://api.example.com/has space','https://api.example.com\\private','https://api.example.com:65536'])('rejects invalid or secret-bearing cloud URL %s',endpoint=>{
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
    expect(modelProviderHelp('Existing enterprise gateway').hint).toContain('只能保存配置');
    expect(modelProviderChoice('DeepSeek')).toBe('DeepSeek');
    expect(modelProviderChoice('阿里百炼')).toBe('阿里百炼');
  });
  it('fills the Bailian preset with the root endpoint and a Chat model, without storing a key',()=>{
    const next=applyModelProviderPreset({...config,model_id:'',endpoint:''},'阿里百炼');
    expect(next).toMatchObject({provider:'阿里百炼',model_id:'qwen3.8-max',endpoint:'https://dashscope.aliyuncs.com/compatible-mode/v1',type:'Chat',credential_reference:null});
    expect(modelProviderHelp('阿里百炼').hint).toContain('以百炼控制台中当前账号可用的为准');
    expect(modelConnectionIssues(next)).toEqual([]);
  });
  it('prefills a Bailian model ID only for Chat and swaps it with the type while it is still the preset value',()=>{
    const bailian=applyModelProviderPreset({...config,model_id:'',endpoint:''},'阿里百炼');
    const embedding=applyModelType(bailian,'Embedding');
    expect(embedding).toMatchObject({type:'Embedding',model_id:''});
    expect(modelProviderHelp('阿里百炼','Embedding').modelExample).toBe('qwen3.7-text-embedding');
    expect(modelProviderHelp('阿里百炼','Vision').modelExample).toBe('qwen3-vl-plus');
    expect(modelProviderHelp('阿里百炼','Reranker').modelExample).toBe('qwen3.7-text-rerank');
    expect(applyModelType(embedding,'Chat').model_id).toBe('qwen3.8-max');
    expect(applyModelType({...bailian,model_id:'qwen-plus'},'Embedding').model_id).toBe('qwen-plus');
  });
  it('does not prefill the generic OpenAI-compatible preset; it only shows placeholders',()=>{
    const next=applyModelProviderPreset({...config,provider:'DeepSeek',endpoint:'https://api.deepseek.com/chat/completions',model_id:'deepseek-flash'},'OpenAI-compatible');
    expect(next).toMatchObject({provider:'OpenAI-compatible',endpoint:'',model_id:'',location:'cloud'});
    expect(modelProviderHelp('OpenAI-compatible')).toMatchObject({endpointExample:'https://api.example.com/v1',modelExample:'模型 ID，按服务商文档填写'});
    const help=modelProviderHelp('OpenAI-compatible');
    expect(modelProviderPresets.find(item=>item.value==='OpenAI-compatible')?.label).toBe('OpenAI 兼容（通用）');
    expect(help.hint).toContain('/chat/completions');
    expect(help.hint).not.toContain('批准');
    expect(help.hint).not.toContain('仅配置');
    expect(modelConnectionIssues(next)).toHaveLength(2);
  });
  it('fills the local model preset with a loopback HTTP endpoint and local location',()=>{
    const next=applyModelProviderPreset({...config,model_id:'qwen3:8b',endpoint:'http://192.168.1.20:11434/v1'},'OpenAI-compatible-local');
    expect(next).toMatchObject({provider:'OpenAI-compatible-local',endpoint:'http://192.168.1.20:11434/v1',model_id:'qwen3:8b',location:'local'});
    expect(applyModelProviderPreset({...config,provider:'DeepSeek',endpoint:'https://api.deepseek.com/chat/completions',model_id:'deepseek-flash'},'OpenAI-compatible-local')).toMatchObject({endpoint:'',model_id:'',location:'cloud'});
    expect(modelProviderHelp('OpenAI-compatible-local')).toMatchObject({endpointExample:'http://host.docker.internal:11434/v1',modelExample:'qwen3:8b'});
    expect(modelProviderHelp('OpenAI-compatible-local').hint).not.toContain('批准');
    expect(modelConnectionIssues(next)).toEqual([]);
    expect(modelProviderChoice('OpenAI-compatible-local')).toBe('OpenAI-compatible-local');
  });
  it('localizes provider and address feedback without changing validation or exposing supplied secrets',()=>{
    expect(modelConnectionIssues({...config,provider:''})).toEqual(['供应商 / 兼容协议须填写 1–80 个字符']);
    expect(modelConnectionIssues({...config,model_id:''})).toEqual(['模型 ID须填写 1–200 个字符']);
    expect(modelConnectionIssues({...config,endpoint:'https://user:secret@api.example.com'})).toEqual(['API 地址须为有效的 http:// 或 https:// 地址，不能含账号、密码、查询参数或片段']);
    for(const endpoint of ['http://host.docker.internal:18099/v1','http://192.168.1.20:8000/v1','http://10.0.0.5/v1'])expect(modelConnectionIssues({...config,provider:'OpenAI-compatible-local',location:'local',endpoint})).toEqual([]);
    for(const endpoint of ['http://169.254.169.254/v1','http://8.8.8.8/v1','http://127.1:8000/v1'])expect(modelConnectionIssues({...config,provider:'OpenAI-compatible-local',location:'local',endpoint})).toHaveLength(1);
    // where an address resolves is the server's call: the page only judges its shape
    expect(modelConnectionIssues({...config,location:'cloud',endpoint:'http://192.168.1.20:8000/v1'})).toEqual([]);
    expect(modelConnectionIssues({...config,endpoint:'http://api.example.com'})).toEqual([]);
    expect(modelConnectionIssues({...config,endpoint:'https://8.8.8.8/v1'})).toEqual([]);
    expect(modelConnectionIssues({...config,endpoint:'http://8.8.8.8/v1'})).toHaveLength(1);
    expect(modelProviderHelp('Custom Provider').hint).toBe('填写该供应商的接口地址和模型 ID；平台未内置的协议只能保存配置，不能测试连接。');
  });
});

describe('reasoning presets (analyst highest reasoning)',()=>{
  it('fills the vendor switch for Chat presets and leaves DeepSeek official to its fixed route',()=>{
    expect(presetReasoning('阿里百炼')).toBeUndefined();
    expect(presetReasoning('OpenAI-compatible')).toBe('openai_effort');
    expect(presetReasoning('OpenAI-compatible-local')).toBe('vllm_template');
    expect(presetReasoning('DeepSeek')).toBeUndefined();
    expect(applyModelProviderPreset({...config,provider:'DeepSeek',type:'Chat'},'阿里百炼').reasoning).toBeUndefined();
    expect(applyModelProviderPreset({...config,type:'Chat',reasoning:'qwen'},'DeepSeek').reasoning).toBeUndefined();
  });
  it('keeps an explicit choice and does not touch non-Chat models',()=>{
    expect(applyModelProviderPreset({...config,type:'Chat',reasoning:'glm'},'阿里百炼').reasoning).toBe('glm');
    expect(applyModelProviderPreset({...config,type:'Embedding'},'阿里百炼').reasoning).toBeUndefined();
  });
});


describe('display name and protocol line',()=>{
  it('starts with a production display name and derives provider · model',()=>{
    expect(initialModelConfiguration().name).toBe('DeepSeek · deepseek-flash');
    expect(autoModelName({provider:'阿里百炼',model_id:'qwen3.8-max'})).toBe('阿里百炼 · qwen3.8-max');
    expect(autoModelName({provider:'OpenAI-compatible',model_id:'gpt-x'})).toBe('OpenAI 兼容 · gpt-x');
    expect(autoModelName({provider:'OpenAI-compatible-local',model_id:'qwen3:8b'})).toBe('本地模型 · qwen3:8b');
    expect(autoModelName({provider:'My Gateway',model_id:'m1'})).toBe('My Gateway · m1');
    expect(autoModelName({provider:'DeepSeek',model_id:'  '})).toBe('');
  });
  it('follows provider and model ID changes until the name is edited by hand',()=>{
    const start=initialModelConfiguration();
    const switched=followAutoName(start,applyModelProviderPreset(start,'阿里百炼'));
    expect(switched).toMatchObject({provider:'阿里百炼',model_id:'qwen3.8-max',name:'阿里百炼 · qwen3.8-max'});
    const typed=followAutoName(switched,{...switched,model_id:'qwen-plus'});
    expect(typed.name).toBe('阿里百炼 · qwen-plus');
    const manual=followAutoName(typed,{...typed,name:'财务助手'});
    expect(manual.name).toBe('财务助手');
    expect(followAutoName(manual,{...manual,model_id:'qwen4-max'}).name).toBe('财务助手');
    expect(followAutoName({...start,name:'',model_id:''},{...start,name:'',model_id:'deepseek-v4-pro'}).name).toBe('DeepSeek · deepseek-v4-pro');
    expect(followAutoName(start,{...start,model_id:''}).name).toBe('');
  });
  it('prefills only what can be used as is',()=>{
    expect(presetPrefill('DeepSeek')).toEqual({endpoint:'https://api.deepseek.com/chat/completions',model:'deepseek-flash'});
    expect(presetPrefill('阿里百炼','Chat').model).toBe('qwen3.8-max');
    expect(presetPrefill('阿里百炼','Vision').model).toBe('');
    expect(presetPrefill('OpenAI-compatible')).toEqual({endpoint:'',model:''});
    expect(presetPrefill('OpenAI-compatible-local')).toEqual({endpoint:'',model:''});
    expect(modelProviderHelp('DeepSeek').hint).toContain('deepseek-v4-pro');
  });
  it('names the protocol the server will use per provider and type',()=>{
    const bailian={...config,provider:'阿里百炼',endpoint:'https://dashscope.aliyuncs.com/compatible-mode/v1',location:'cloud' as const};
    expect(modelProtocolLabel({...bailian,type:'Chat'})).toBe('OpenAI 兼容');
    for(const type of ['Embedding','Reranker'] as const)expect(modelProtocolLabel({...bailian,type})).toBe('百炼兼容模式');
    expect(modelProtocolLabel({...bailian,type:'Vision'})).toBe('OpenAI 兼容');
    expect(modelProtocolLabel(initialModelConfiguration())).toBe('DeepSeek 官方');
    expect(modelProtocolLabel({...initialModelConfiguration(),type:'Embedding'})).toBe('平台未内置（仅保存配置）');
    expect(modelProtocolLabel({...config,provider:'OpenAI-compatible',endpoint:'https://api.example.com/v1',type:'Chat'})).toBe('OpenAI 兼容');
    expect(modelProtocolLabel({...config,type:'Vision'})).toBe('OpenAI 兼容');
    expect(modelProtocolLabel({...config,provider:'OpenAI-compatible-local',location:'local',endpoint:'http://192.168.1.20:11434/v1'})).toBe('OpenAI 兼容');
  });
});

describe('model type detection and reasoning visibility',()=>{
  it('detects the type from the model ID',()=>{
    for(const [id,type] of [['qwen3.7-text-rerank','Reranker'],['gte-rerank-v2','Reranker'],['text-embedding-v4','Embedding'],['qwen3.7-text-embedding','Embedding'],['bge-m3-embed','Embedding'],['qwen3-vl-plus','Vision'],['vl-max','Vision'],['gpt-4-vision','Vision'],['paddle-ocr','Vision'],['qwen3.8-max','Chat'],['deepseek-flash','Chat'],['','Chat']] as const)expect(detectModelType(id),id).toBe(type);
  });
  it('shows the reasoning setting only for backends the gateway cannot infer',()=>{
    expect(reasoningConfigurable({type:'Chat',provider:'OpenAI-compatible'})).toBe(true);
    expect(reasoningConfigurable({type:'Chat',provider:'OpenAI-compatible-local'})).toBe(true);
    expect(reasoningConfigurable({type:'Chat',provider:'My gateway'})).toBe(true);
    expect(reasoningConfigurable({type:'Chat',provider:'DeepSeek'})).toBe(false);
    expect(reasoningConfigurable({type:'Chat',provider:'阿里百炼'})).toBe(false);
    expect(reasoningConfigurable({type:'Embedding',provider:'OpenAI-compatible'})).toBe(false);
  });
});

describe('local model address hints',()=>{
  const local={...config,provider:'OpenAI-compatible-local',location:'local' as const};
  it('says what 127.0.0.1 means inside the platform container and points to host.docker.internal',()=>{
    const warnings=modelEndpointWarnings({...local,endpoint:'http://127.0.0.1:11434'});
    expect(warnings.some(text=>text.includes('平台容器自身')&&text.includes('host.docker.internal'))).toBe(true);
    expect(modelEndpointWarnings({...local,endpoint:'http://localhost:11434/v1'})).toHaveLength(1);
  });
  it('warns, without blocking, when the path does not end in /v1',()=>{
    const warnings=modelEndpointWarnings({...local,endpoint:'http://192.168.1.20:11434'});
    expect(warnings).toEqual([expect.stringContaining('/v1')]);
    expect(modelConnectionIssues({...local,endpoint:'http://192.168.1.20:11434'})).toEqual([]);
  });
  it('is silent for a good local address, a full operation path and every cloud model',()=>{
    expect(modelEndpointWarnings({...local,endpoint:'http://host.docker.internal:11434/v1'})).toEqual([]);
    expect(modelEndpointWarnings({...local,endpoint:'http://192.168.1.20:11434/v1/chat/completions'})).toEqual([]);
    expect(modelEndpointWarnings({...config,endpoint:'https://api.example.com'})).toEqual([]);
  });
  it('offers the host address as the preset example',()=>{
    expect(modelProviderHelp('OpenAI-compatible-local').hint).toContain('OLLAMA_HOST=0.0.0.0');
  });
});
describe('plain http to a public address (CR-MODEL-PUBLIC-HTTP-20261216)',()=>{
  const local:ModelConfiguration={...config,provider:'OpenAI-compatible-local',location:'local',endpoint:'http://203.0.114.98:20090/v1'};
  it('names the clear-text risk instead of a removed location choice, and saves once acknowledged',()=>{
    expect(modelConnectionIssues(local)).toEqual([plaintextPublicHttpIssue]);
    expect(plaintextPublicHttpIssue).not.toContain('位置');
    expect(modelConnectionIssues({...local,allow_plaintext_public_http:true})).toEqual([]);
    expect(modelConnectionIssues({...local,endpoint:'http://169.254.169.254/v1',allow_plaintext_public_http:true})).toHaveLength(1);
  });
  it('offers the acknowledgement only for generic providers over http to a public IP or a name',()=>{
    expect(plaintextRiskApplicable(local)).toBe(true);
    expect(plaintextRiskApplicable({...local,endpoint:'http://models.example.test/v1'})).toBe(true);
    for(const endpoint of ['http://192.168.1.20:8000/v1','http://host.docker.internal:11434/v1'.replace('host.docker.internal','10.0.0.5'),'https://203.0.114.98/v1'])expect(plaintextRiskApplicable({...local,endpoint})).toBe(false);
    expect(plaintextRiskApplicable({...local,provider:'DeepSeek'})).toBe(false);
  });
  it('records a public http literal as cloud and drops the acknowledgement when it no longer applies',()=>{
    expect(withGuessedLocation({...local,allow_plaintext_public_http:true})).toEqual({...local,location:'cloud',allow_plaintext_public_http:true});
    expect(withGuessedLocation({...local,endpoint:'http://models.example.test/v1'}).location).toBe('local');
    const switched=withGuessedLocation({...local,endpoint:'https://203.0.114.98/v1',allow_plaintext_public_http:true});
    expect('allow_plaintext_public_http' in switched).toBe(false);
    expect('allow_plaintext_public_http' in withGuessedLocation({...local,allow_plaintext_public_http:false})).toBe(false);
  });
});
