import {describe,expect,it} from 'vitest';
import {failureLine} from './model-connection-status';

describe('failure reasons',()=>{
  it('gives one Chinese line per known code and keeps the generic text plus the code otherwise',()=>{
    expect(failureLine('provider_destination_denied','x')).toContain('云端模型只能解析到公网地址');
    expect(failureLine('provider_connect_failed','x')).toBe('无法连接到模型服务，请检查服务器网络。');
    expect(failureLine('provider_invalid_key','x')).toBe('API 密钥无效。');
    expect(failureLine('provider_rejected','x')).toContain('额度、频率或参数');
    expect(failureLine('provider_timeout','x')).toBe('连接模型服务超时。');
    expect(failureLine('provider_sandbox_unavailable','x')).toContain('升级到最新补丁');
    expect(failureLine('provider_response_unproven','测试被阻止。')).toBe('测试被阻止。（provider_response_unproven）');
    expect(failureLine(undefined,'测试被阻止。')).toBe('测试被阻止。');
    expect(failureLine('constructor','g')).toBe('g（constructor）');
  });
});
