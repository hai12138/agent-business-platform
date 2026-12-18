import type { AgentTestReadback } from './agent-runtime-test';
import type { EvaluationListItem } from './routing-evaluation';

/** `carriedFromRevision`: the test is an earlier version's, valid here because the two differ only by channels. */
type EvaluationReadback = Pick<EvaluationListItem, 'state' | 'gate'> & { carriedFromRevision?: number };

export const evidenceInput = (queryName: string) => '请查询「' + queryName + '」的最新进度';

export type RowState = 'ok' | 'bad' | 'none' | 'running';
export interface CheckRow { state: RowState; text: string }

export const ROUTING_PASS_THRESHOLD_TEXT = 90;

/** Row 1 is exactly the server's `routing_gate`; the client never recomputes the rule. */
export function automaticTestRow(run: EvaluationReadback | null | undefined, capabilityName: (publicationId: string) => string = id => id): CheckRow {
  if (!run) return { state: 'none', text: '未运行' };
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

export interface ChecklistInput { run: EvaluationReadback | null; test: AgentTestReadback | null; availabilityEnabled: boolean; availabilityMatches: boolean; capabilityName?: (publicationId: string) => string; queryName?: string }
export interface Checklist { rows: [CheckRow, CheckRow, CheckRow, CheckRow]; canGenerate: boolean; canEnable: boolean; canRelease: boolean; missing: string[] }

export function checklist(input: ChecklistInput): Checklist {
  const first = automaticTestRow(input.run, input.capabilityName);
  const second = evidenceRow(input.test, !!input.queryName);
  const third: CheckRow = input.availabilityEnabled && input.availabilityMatches ? { state: 'ok', text: '测试入口已启用' } : { state: 'none', text: input.availabilityEnabled ? '已启用但与当前配置不一致' : '测试入口未启用' };
  const missing = [first.state === 'ok' ? '' : '自动测试通过', second.state === 'ok' ? '' : '发布测试证据', third.state === 'ok' ? '' : '启用测试入口'].filter(Boolean);
  const fourth: CheckRow = missing.length ? { state: 'none', text: '还需完成：' + missing.join('、') } : { state: 'ok', text: '可以发布' };
  return {
    rows: [first, second, third, fourth], missing,
    canGenerate: !!input.queryName && second.state !== 'running' && second.state !== 'ok',
    canEnable: second.state === 'ok' && third.state !== 'ok',
    canRelease: missing.length === 0,
  };
}
