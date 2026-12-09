/** Display labels only; protocol values remain unchanged and unknown values stay visible. */
const modelLocations:Readonly<Record<string,string>>={local:'本地',cloud:'云端'};
const channels:Readonly<Record<string,string>>={web:'网页端',h5:'移动网页端',wechat:'微信'};
function label(value:string,labels:Readonly<Record<string,string>>):string {
 return Object.prototype.hasOwnProperty.call(labels,value)?labels[value]:value;
}
export const displayAgentModelLocation=(value:string)=>label(value,modelLocations);
export const displayAgentChannel=(value:string)=>label(value,channels);

const testStates: Readonly<Record<string, string>> = {
  requested: '测试已受理，等待后台执行器', accepted: '消息已受理', routing: '正在生成回复',
  failed: '本轮回复失败', cancelled: '本轮回复已取消', routing_completed: '回复已生成，尚无执行通过证据',
  outcome_unproven: '执行结果待核实', passed: '所选查询测试通过',
};
const modelEvidence: Readonly<Record<string, string>> = {
  test_adapter: '测试适配器；不代表真实模型质量。',
  real_provider: '真实模型策略绑定；不证明本轮已调用模型，也不代表模型质量评估。知识原文答复不调用模型。',
};
export const displayAgentTestState = (value: string) => label(value, testStates);
export const displayAgentModelEvidence = (value: string) => label(value, modelEvidence);

const testErrorSuffixes = [
  '；本次请求明确被拒绝，输入保留，可核对前置条件后重新提交。',
  '；本次请求被拒绝，但浏览器未能清理申请标识。输入和原标识保留，请恢复会话存储后核对。',
  '；请求标识已保留，重试必须使用同一输入与标识。',
  '；未发送测试申请，输入已保留。',
];
const publicEligibility: Record<string, string> = {
  agent_public_business: '对外开放的智能体不能装配业务能力（发起、办理、查询进度）。',
  agent_public_data_qa: '对外开放的智能体不能装配问数模型。',
  agent_public_capability: '对外开放的智能体的基础能力只能是“当前时间”和“知识检索”，不能含附件、流程分析、浏览器。',
  agent_public_knowledge: '对外开放的智能体只能装配标记为“公开”的知识库。',
  agent_public_unavailable: '当前无法开启对外开放（访客功能未配置）。',
  release_visitor_ineligible: '这个智能体当前不满足对外开放条件（需开启对外开放，且只装配公开知识库等），不能启用公开链接。',
};
/** Format only an opaque code (optionally followed by an existing TEST recovery message). */
export function displayAgentError(value: string): string {
  const suffix = testErrorSuffixes.find(item => value.endsWith(item)) ?? '';
  const code = suffix ? value.slice(0, -suffix.length) : value;
  if (Object.hasOwn(publicEligibility, code)) return publicEligibility[code] + suffix;
  return /^[A-Za-z_][A-Za-z0-9_.:-]*$/.test(code)
    ? '请求结果待核查，请核对后重新读取（错误码：' + code + '）' + suffix
    : value;
}
