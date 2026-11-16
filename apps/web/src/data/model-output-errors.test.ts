import { describe, expect, it } from 'vitest';
import { diagnosisErrorText } from './failure-repair';
import { repairErrorText } from './instruction-repair';
import { generationErrorText } from './routing-case-generation';
import { modelOutputErrorText } from './model-output-errors';

describe('model output error codes', () => {
  it.each([
    ['coverage', '缺少分类或修复方案'], ['class_fix_mismatch', '类别与修复方案不一致'], ['unknown_publication', '引用了不存在的能力'],
    ['too_long', '内容超出长度上限'], ['duplicate_utterance', '改写的话术与其他用例重复'], ['schema', '内容格式不符合要求'],
  ])('maps the rule %s in all three flows', (rule, text) => {
    expect(diagnosisErrorText('failure_diagnosis_output_invalid:' + rule)).toBe('模型返回的内容不完整或不符合要求（' + text + '），请重试');
    expect(repairErrorText('instruction_repair_output_invalid:' + rule)).toContain(text);
    expect(generationErrorText('routing_case_generation_output_invalid:' + rule)).toContain(text);
  });
  it('names truncated, non-JSON, schema and timeout failures instead of only the generic provider text', () => {
    expect(diagnosisErrorText('provider_output_truncated')).toContain('截断');
    expect(diagnosisErrorText('provider_output_truncated')).toContain('最大输出');
    expect(diagnosisErrorText('provider_output_not_json')).toContain('不是有效的结构化结果');
    expect(diagnosisErrorText('provider_output_schema_invalid')).toContain('结构不符合要求');
    expect(diagnosisErrorText('provider_timeout')).toContain('超时');
    expect(diagnosisErrorText('provider_call_unknown')).toContain('provider_call_unknown');
  });
  it('keeps the old code, maps provider codes and falls back for anything else', () => {
    expect(modelOutputErrorText('failure_diagnosis_output_invalid')).toBe('模型返回的内容不完整或不符合要求，请重试');
    expect(diagnosisErrorText('provider_response_unproven')).toContain('provider_response_unproven');
    expect(diagnosisErrorText('weird_code')).toBe('模型诊断失败，请稍后重试');
    expect(repairErrorText('weird')).toBe('模型修复失败，请稍后重试');
    expect(generationErrorText(null)).toBe('');
  });
});
