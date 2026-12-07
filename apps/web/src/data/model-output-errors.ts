const RULE_TEXT: Record<string, string> = {
  schema: '内容格式不符合要求',
  coverage: '缺少分类或修复方案',
  class_fix_mismatch: '类别与修复方案不一致',
  unknown_publication: '引用了不存在的能力',
  too_long: '内容超出长度上限',
  duplicate_utterance: '改写的话术与其他用例重复',
  data_qa_class: '问数用例只能归为话术或指令问题',
  unknown_data_qa_model: '引用了不存在的问数模型',
};

const PROVIDER_TEXT: Record<string, string> = {
  provider_output_truncated: '模型输出超过长度上限被截断（provider_output_truncated）；请减少失败用例数量，或在系统设置中调高该模型的最大输出后重试',
  provider_output_not_json: '模型返回的内容不是有效的结构化结果（provider_output_not_json），请重试',
  provider_output_schema_invalid: '模型返回的结构不符合要求（provider_output_schema_invalid），请重试',
  provider_timeout: '模型响应超时（provider_timeout），请稍后重试',
  provider_connect_failed: '连接模型服务失败，请求未发出（provider_connect_failed），请稍后重试',
};

/** Chinese text for a stored finite model-output code: `<kind>_output_invalid:<rule>` or `provider_*`. */
export function modelOutputErrorText(code: string): string | undefined {
  const invalid = /_output_invalid(?::([a-z_]+))?$/.exec(code);
  if (invalid) {
    const rule = invalid[1];
    return '模型返回的内容不完整或不符合要求' + (rule && RULE_TEXT[rule] ? '（' + RULE_TEXT[rule] + '）' : '') + '，请重试';
  }
  const known = PROVIDER_TEXT[code];
  if (known) return known;
  if (/^provider_[a-z0-9_]+$/.test(code)) return '模型服务没有返回可用结果（' + code + '），请稍后重试';
  return undefined;
}
