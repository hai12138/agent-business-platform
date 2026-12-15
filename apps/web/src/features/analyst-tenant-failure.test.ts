import { expect, it } from 'vitest';
import { HttpResponseError } from '../data/contracts';
import { CROSS_TENANT_TEXT, TENANT_REQUIRED_TEXT } from '../data/http';
import { httpFailure } from './useAnalystInterview';

it('tells the person to pick an organization instead of the generic 409 text', () => {
  const required = new HttpResponseError(409, 'conflict', TENANT_REQUIRED_TEXT, 'tenant_selection_required');
  expect(httpFailure(required)).toBe('请先在右上角“租户”中选择一个具体组织，再执行此操作。');
  const cross = new HttpResponseError(409, 'conflict', CROSS_TENANT_TEXT, 'cross_tenant_reference');
  expect(httpFailure(cross)).toBe('引用的资源属于其他组织，请切换到对应组织后再操作。');
  expect(httpFailure(new HttpResponseError(409, 'conflict', 'x'))).toContain('（409）');
  expect(httpFailure(new HttpResponseError(409, 'conflict', 'x', 'connection_test_busy'))).toContain('已有测试');
});

it('explains an egress refusal of the model invocation instead of the generic access text', () => {
  const refused = new HttpResponseError(403, 'permission', 'x', 'provider_egress_denied');
  expect(httpFailure(refused)).toContain('外发策略不允许把本次内容发送到该模型地址');
  expect(httpFailure(new HttpResponseError(403, 'permission', 'x', 'access_denied'))).toContain('无权执行此操作');
});
