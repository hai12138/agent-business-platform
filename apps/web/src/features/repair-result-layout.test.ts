import { describe, expect, it } from 'vitest';
import { caseConversationError } from '../data/routing-evaluation';
import panel from './RoutingEvaluationPanel.tsx?raw';

describe('repair result layout', () => {
  it('puts the whole result block in the wrapping container', () => {
    expect(panel).toMatch(/<div className="repair-result">[\s\S]*修复后的说明[\s\S]*语料改写[\s\S]*应用并重跑[\s\S]*<\/div>\}/);
  });
});

describe('case conversation errors', () => {
  it('maps the known rejection codes and any bare 409 to Chinese text', () => {
    expect(caseConversationError({ reasonCode: 'routing_evaluation_run_incomplete' }, 'x')).toContain('还在进行');
    expect(caseConversationError({ reasonCode: 'routing_evaluation_chat_pending' }, 'x')).toContain('还在处理');
    expect(caseConversationError(new Error('服务请求失败（409）'), 'x')).toContain('暂时无法读取或发送');
    expect(caseConversationError(new Error('其他错误'), 'x')).toBe('其他错误');
    expect(caseConversationError('boom', '读取对话失败')).toBe('读取对话失败');
  });
});
