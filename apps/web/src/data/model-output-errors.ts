const RULE_TEXT: Record<string, string> = {
  schema: '内容格式不符合要求',
  coverage: '缺少分类或修复方案',
  class_fix_mismatch: '类别与修复方案不一致',
  unknown_publication: '引用了不存在的能力',
  too_long: '内容超出长度上限',
  duplicate_utterance: '改写的话术与其他用例重复',
};

/** Chinese text for a stored finite model-output code: `<kind>_output_invalid:<rule>` or `provider_*`. */
export function modelOutputErrorText(code: string): string | undefined {
  const invalid = /_output_invalid(?::([a-z_]+))?$/.exec(code);
  if (invalid) {
    const rule = invalid[1];
    return '模型返回的内容不完整或不符合要求' + (rule && RULE_TEXT[rule] ? '（' + RULE_TEXT[rule] + '）' : '') + '，请重试';
  }
  if (/^provider_[a-z0-9_]+$/.test(code)) return '模型服务没有返回可用结果（' + code + '），请稍后重试';
  return undefined;
}
