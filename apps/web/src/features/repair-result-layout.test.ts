import { describe, expect, it } from 'vitest';
import { caseConversationError } from '../data/routing-evaluation';
import panel from './RoutingEvaluationPanel.tsx?raw';

describe('repair result layout', () => {
  it('puts the whole result block in the wrapping container', () => {
    expect(panel).toMatch(/<div className="repair-result">[\s\S]*修复后的说明[\s\S]*语料改写[\s\S]*应用并重跑[\s\S]*<\/div>\}/);
  });
});

describe('repair rollback and follow-up display', () => {
  it('undoes a repair that makes things worse at once, offers the undo for any repaired run and shows follow-up rounds', () => {
    expect(panel).toContain('regression(watch.baseline, active)');
    expect(panel).toContain('修复后通过的用例由');
    expect(panel).toContain('撤销这次修复');
    expect(panel).toContain('client.repairSource(active.run.id)');
    expect(panel).toContain("'；追问 '");
    expect(panel).toContain('修复期间新发布的');
    expect(panel).not.toContain('未自动回退');
    expect(panel).toContain('业务草稿已恢复为修复前的内容');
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
