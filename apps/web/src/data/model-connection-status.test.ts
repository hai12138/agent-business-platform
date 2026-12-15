import {describe,expect,it} from 'vitest';
import type {ModelQualification} from './model-execution';
import {connectionStatus,failureDetailSuffix,failureLine} from './model-connection-status';

describe('failure reasons',()=>{
  it('gives one Chinese line per known code and keeps the generic text plus the code otherwise',()=>{
    expect(failureLine('provider_destination_denied','x')).toContain('云端模型只能解析到公网地址');
    expect(failureLine('provider_connect_failed','x')).toBe('无法连接到模型服务：地址不可达、内网穿透未运行或模型服务未启动，请检查后重试。');
    expect(failureLine('provider_invalid_key','x')).toBe('API 密钥无效。');
    expect(failureLine('provider_rejected','x')).toContain('额度、频率或参数');
    expect(failureLine('provider_timeout','x')).toBe('连接模型服务超时。');
    expect(failureLine('provider_sandbox_unavailable','x')).toContain('升级到最新补丁');
    expect(failureLine('provider_response_unproven','测试被阻止。')).toBe('测试被阻止。（provider_response_unproven）');
    expect(failureLine(undefined,'测试被阻止。')).toBe('测试被阻止。');
    expect(failureLine('constructor','g')).toBe('g（constructor）');
  });
  it('has Chinese lines for the gateway codes and shows the vendor text after them',()=>{
    expect(failureLine('provider_model_unsupported','x')).toBe('模型不存在，或该模型不支持此类型的调用（请检查模型 ID 和模型类型）。');
    expect(failureLine('provider_request_rejected','x')).toBe('请求参数被模型服务拒绝。');
    expect(failureLine('provider_rate_limited','x')).toBe('模型服务限流，请稍后再试。');
    expect(failureLine('provider_service_error','x')).toBe('模型服务内部错误。');
    expect(failureLine('provider_dimension_mismatch','x')).toContain('向量维度');
    expect(failureDetailSuffix('Unsupported model')).toBe(' 厂商返回：Unsupported model');
    expect(failureDetailSuffix(undefined)).toBe('');
  });
  it('puts the vendor text after the Chinese reason in the status message',()=>{
    const q={test:{status:'failed',completed_at:'2026-12-14T00:00:00Z',failure_code:'provider_model_unsupported',failure_detail:'Unsupported model text-embedding-v4'}} as unknown as ModelQualification;
    expect(connectionStatus(q).message).toBe('模型不存在，或该模型不支持此类型的调用（请检查模型 ID 和模型类型）。 厂商返回：Unsupported model text-embedding-v4');
  });
});

import { CONTEXT_HINT, callFailureText } from './model-connection-status';

describe('why an analyst call did not pass', () => {
  it('shows the vendor message and, for a too-short context, the Ollama fix', () => {
    const detail = 'OpenAIException - the prompt is longer than the context length currently available to the model; shorten the prompt';
    const text = callFailureText('provider_request_rejected', detail)!;
    expect(text).toContain('请求参数被模型服务拒绝。');
    expect(text).toContain('厂商返回：' + detail);
    expect(text).toContain(CONTEXT_HINT);
    expect(CONTEXT_HINT).toContain('OLLAMA_CONTEXT_LENGTH=32768');
  });
  it('has a plain line for other codes, keeps unknown codes visible, and says nothing without a code', () => {
    expect(callFailureText('provider_invalid_key', undefined)).toBe('API 密钥无效。');
    expect(callFailureText('provider_request_rejected', 'bad parameter')).not.toContain('OLLAMA');
    expect(callFailureText('odd_failure', undefined)).toBe('模型调用未完成。（odd_failure）');
    expect(callFailureText(undefined, 'orphan')).toBeNull();
  });
});

it('says an unreachable tunnel or stopped model server in plain words for the analyst turn too', () => {
  const text = callFailureText('provider_connect_failed', 'litellm.APIConnectionError: APIConnectionError: OpenAIException - Connection error.')!;
  expect(text).toContain('无法连接到模型服务：地址不可达、内网穿透未运行或模型服务未启动');
  expect(text).not.toContain('内部错误');
});
