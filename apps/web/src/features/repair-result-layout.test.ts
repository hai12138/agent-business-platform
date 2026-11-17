import { describe, expect, it } from 'vitest';
import { caseConversationError } from '../data/routing-evaluation';
import panel from './RoutingEvaluationPanel.tsx?raw';

describe('repair result layout', () => {
  it('puts the whole result block in the wrapping container', () => {
    expect(panel).toMatch(/<div className="repair-result">[\s\S]*修复后的说明[\s\S]*语料改写[\s\S]*应用并重跑[\s\S]*<\/div>\}/);
  });
});

describe('repair rollback and follow-up display', () => {
  it('offers the rollback, hints at it when the pass rate drops and shows follow-up rounds', () => {
    expect(panel).toContain('撤销本次修复');
    expect(panel).toContain('comparison.after.rate < comparison.before.rate');
    expect(panel).toContain('修复后通过率下降，可撤销本次修复');
    expect(panel).toContain("'；追问 '");
    expect(panel).toContain('以下修改未自动回退，请人工处理');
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
