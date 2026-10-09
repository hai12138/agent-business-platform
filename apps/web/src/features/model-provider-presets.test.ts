import {describe,expect,it} from 'vitest';
import type {ModelConfiguration} from '../data/model-governance';
import {customModelProvider,modelConnectionIssues,modelProviderChoice,modelProviderHelp} from './model-provider-presets';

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
  it.each(['http://127.1:8080','http://2130706433','http://0x7f000001','http://localhost.example.com','http://10.0.0.1','http://localhost:65536'])('keeps local URL aliases and non-loopback addresses denied %s',endpoint=>{
    expect(modelConnectionIssues({...config,location:'local',endpoint})).toHaveLength(1);
  });
  it('preserves custom metadata provider names rather than inventing protocol support',()=>{
    expect(modelProviderChoice('Existing enterprise gateway')).toBe(customModelProvider);
    expect(modelConnectionIssues({...config,provider:'Existing enterprise gateway'})).toEqual([]);
    expect(modelProviderHelp('Existing enterprise gateway').hint).toContain('不代表平台已支持其协议');
    expect(modelProviderChoice('DeepSeek')).toBe('DeepSeek');
  });
});
