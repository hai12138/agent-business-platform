import type { FrozenAgentVersion } from './agent-assembly';
import type { AgentTestReadback } from './agent-runtime-test';
import type { EvaluationListItem } from './routing-evaluation';

/** `carriedFromRevision`: the test is an earlier version's, valid here because the two differ only by channels. */
type EvaluationReadback = Pick<EvaluationListItem, 'state' | 'gate'> & { carriedFromRevision?: number };

export const evidenceInput = (queryName: string) => '请查询「' + queryName + '」的最新进度';

export type RowState = 'ok' | 'bad' | 'none' | 'running';
export interface CheckRow { state: RowState; text: string }

export const ROUTING_PASS_THRESHOLD_TEXT = 90;

/** Row 1 is exactly the server's `routing_gate`; the client never recomputes the rule. */
export interface NotCarried { revision: number; changes: readonly string[] }

const OPTIONAL_LISTS = ['data_qa_models', 'data_spaces'];
const GROUPS: [string, string[]][] = [
  ['名称或简介', ['name', 'description']], ['说明', ['instruction']], ['模型', ['model_policy', 'model']], ['业务能力', ['publication_ids']],
  ['知识库', ['extra_knowledge']], ['基础能力', ['base_capabilities']], ['问数模型', ['data_qa_models']], ['资料库', ['data_spaces']], ['路由设置', ['router']],
];
const normal = (key: string, value: unknown) => (OPTIONAL_LISTS.includes(key) && Array.isArray(value) && !value.length ? undefined : value);

/** What differs between the version whose automatic test ran and this one, ignoring channels (the only change the server carries a test over). */
export function routingChanges(from: FrozenAgentVersion, to: FrozenAgentVersion): string[] {
  const a = from.configuration as unknown as Record<string, unknown>, b = to.configuration as unknown as Record<string, unknown>;
  const differs = (key: string) => JSON.stringify(normal(key, a[key])) !== JSON.stringify(normal(key, b[key]));
  const known = new Set(['channel_intent', ...GROUPS.flatMap(([, keys]) => keys)]);
  const labels: string[] = [];
  for (const [label, keys] of GROUPS) {
    if (keys.some(differs) || (label === '业务能力' && JSON.stringify(from.capabilities) !== JSON.stringify(to.capabilities))) labels.push(label);
  }
  if (Object.keys({ ...a, ...b }).some(key => !known.has(key) && differs(key))) labels.push('其他配置');
  return labels;
}

export function automaticTestRow(run: EvaluationReadback | null | undefined, capabilityName: (publicationId: string) => string = id => id, notCarried?: NotCarried): CheckRow {
  if (!run) {
    if (!notCarried) return { state: 'none', text: '未运行' };
    return { state: 'none', text: '未运行：修订 ' + notCarried.revision + ' 的自动测试不能沿用（本版本' + (notCarried.changes.length ? '改了' + notCarried.changes.join('、') : '配置有变化') + '；只有渠道变化时才能沿用），用例已带到自动测试，重新运行即可' };
  }
  if (run.state !== 'completed') return { state: 'running', text: '自动测试进行中' };
  const gate = run.gate;
  if (!gate) return { state: 'bad', text: '未读取到服务端的发布门槛结果' };
  if (gate.passed) return { state: 'ok', text: run.carriedFromRevision === undefined ? '已通过（通过率 ' + gate.ratePercent + '%）' : '已通过（沿用修订 ' + run.carriedFromRevision + ' 的自动测试，两版只差渠道）' };
  const reasons = [
    gate.ratePercent < ROUTING_PASS_THRESHOLD_TEXT ? '通过率 ' + gate.ratePercent + '%（需 ≥ ' + ROUTING_PASS_THRESHOLD_TEXT + '%）' : '',
    gate.uncoveredPublicationIds.length ? '有能力缺少正例：' + gate.uncoveredPublicationIds.map(capabilityName).join('、') : '',
    gate.hasNegative ? '' : '缺少反例',
  ].filter(Boolean);
  return { state: 'bad', text: '未通过：' + reasons.join('；') };
}

export function evidenceRow(test: AgentTestReadback | null | undefined, hasQuery: boolean): CheckRow {
  if (!hasQuery) return { state: 'none', text: '该智能体没有查询能力，无法生成发布证据' };
  if (!test) return { state: 'none', text: '尚无发布测试证据' };
  if (test.state === 'passed' && test.matches && test.resultId) return { state: 'ok', text: '已生成并与当前配置一致' };
  if (test.state === 'passed') return { state: 'bad', text: '配置已变化，原证据不能证明当前配置通过' };
  if (['failed', 'cancelled', 'outcome_unproven'].includes(test.state) || (test.state === 'routing_completed' && !test.resultId)) {
    return { state: 'bad', text: '证据未生成：' + (test.session?.reply ? test.session.reply.slice(0, 120) : test.session?.reason === 'no_query_call' ? '智能体没有调用查询能力' : test.session?.reason === 'query_error' ? '查询调用没有成功' : test.state) };
  }
  return { state: 'running', text: '正在生成证据…' };
}

export interface ChecklistInput { run: EvaluationReadback | null; test: AgentTestReadback | null; availabilityEnabled: boolean; availabilityMatches: boolean; capabilityName?: (publicationId: string) => string; queryName?: string; dataQa?: DataQaFacts; notCarried?: NotCarried }
/** What the 问数测试 of an agent with assembled 问数 models shows: its latest evidence and whether it fits this configuration. */
export interface DataQaFacts { evidence: { state: 'passed' | 'failed'; passed: number; total: number } | null; usable: boolean }
export type GenerateKind = 'business' | 'dataqa' | null;

export function dataQaRow(facts: DataQaFacts): CheckRow {
  const e = facts.evidence;
  if (!e) return { state: 'none', text: '尚未运行问数测试' };
  if (facts.usable) return { state: 'ok', text: '问数测试已通过（' + e.passed + '/' + e.total + ' 个用例）并与当前配置一致' };
  if (e.state === 'failed') return { state: 'bad', text: '问数测试未通过（' + e.passed + '/' + e.total + ' 个用例），请修正示例或数据后重新运行' };
  return { state: 'bad', text: '问数测试的证据与当前配置不一致或未覆盖全部问数模型，请重新运行' };
}

export interface Checklist { rows: [CheckRow, CheckRow, CheckRow, CheckRow]; generateKind: GenerateKind; canGenerate: boolean; canEnable: boolean; canRelease: boolean; missing: string[] }

export function checklist(input: ChecklistInput): Checklist {
  const first = automaticTestRow(input.run, input.capabilityName, input.notCarried);
  const business = evidenceRow(input.test, !!input.queryName);
  const dataQa = input.dataQa ? dataQaRow(input.dataQa) : undefined;
  const second: CheckRow = !dataQa ? business : !input.queryName ? dataQa
    : business.state === 'ok' && dataQa.state === 'ok' ? { state: 'ok', text: '业务能力的测试证据与问数测试都已通过' }
    : { state: business.state === 'bad' || dataQa.state === 'bad' ? 'bad' : business.state === 'running' ? 'running' : 'none', text: '业务能力：' + business.text + '；问数：' + dataQa.text };
  const generateKind: GenerateKind = second.state === 'ok' || second.state === 'running' ? null
    : input.queryName && business.state !== 'ok' && business.state !== 'running' ? 'business'
    : dataQa && dataQa.state !== 'ok' && business.state !== 'running' && (!input.queryName || business.state === 'ok') ? 'dataqa' : null;
  const third: CheckRow = input.availabilityEnabled && input.availabilityMatches ? { state: 'ok', text: '测试入口已启用' } : { state: 'none', text: input.availabilityEnabled ? '已启用但与当前配置不一致' : '测试入口未启用' };
  const missing = [first.state === 'ok' ? '' : '自动测试通过', second.state === 'ok' ? '' : '发布测试证据', third.state === 'ok' ? '' : '启用测试入口'].filter(Boolean);
  const fourth: CheckRow = missing.length ? { state: 'none', text: '还需完成：' + missing.join('、') } : { state: 'ok', text: '可以发布' };
  return {
    rows: [first, second, third, fourth], missing,
    generateKind, canGenerate: generateKind !== null,
    canEnable: second.state === 'ok' && third.state !== 'ok',
    canRelease: missing.length === 0,
  };
}
