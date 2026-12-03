import { platformId } from './access';
import { DataError } from './contracts';
import { platform } from './service';

interface Port { request(path: string, method?: string, body?: unknown): Promise<unknown> }
export interface DataQaTestCase { model_id: string; model_name: string; published_version_id: string | null; question: string; outcome: 'passed' | 'failed'; rows: number; detail: string }
export interface DataQaTestEvidence { id: string; state: 'passed' | 'failed'; channel: string; created_at: string; configuration_revision: number; agent_version_id: string; cases: DataQaTestCase[]; integrity_hash: string }

const invalid = () => new DataError('validation', '问数测试响应不符合公开合同，请重新读取核实');
const isRecord = (value: unknown): value is Record<string, unknown> => !!value && typeof value === 'object' && !Array.isArray(value);
const lazy = (): Port => platform.http;

export function decodeEvidence(value: unknown): DataQaTestEvidence {
  if (!isRecord(value) || (value.state !== 'passed' && value.state !== 'failed') || !Array.isArray(value.cases)) throw invalid();
  return {
    id: platformId(value.id), state: value.state, channel: String(value.channel ?? ''), created_at: String(value.created_at ?? ''), configuration_revision: Number(value.configuration_revision),
    agent_version_id: platformId(value.agent_version_id), integrity_hash: String(value.integrity_hash ?? ''),
    cases: value.cases.filter(isRecord).map(c => ({ model_id: String(c.model_id), model_name: String(c.model_name ?? ''), published_version_id: typeof c.published_version_id === 'string' ? c.published_version_id : null, question: String(c.question ?? ''), outcome: c.outcome === 'passed' ? 'passed' as const : 'failed' as const, rows: Number(c.rows ?? 0), detail: String(c.detail ?? '') })),
  };
}
export const runDataQaTest = async (configurationId: string, revision: number, channel: 'web' | 'h5', port: Port = lazy()) =>
  decodeEvidence(await port.request('/agent-runtime-configurations/' + platformId(configurationId) + '/dataqa-tests', 'POST', { expected_configuration_revision: revision, channel }));
export const loadDataQaTests = async (configurationId: string, port: Port = lazy()): Promise<DataQaTestEvidence[]> => {
  const rows = await port.request('/agent-runtime-configurations/' + platformId(configurationId) + '/dataqa-tests?limit=1');
  if (!Array.isArray(rows)) throw invalid();
  return rows.map(decodeEvidence);
};
export const deployWithDataQa = async (configurationId: string, configurationRevision: number, availabilityRevision: number, evidenceId: string, resultId?: string, port: Port = lazy()) =>
  port.request('/agent-runtime-configurations/' + platformId(configurationId) + '/deploy', 'POST', {
    expected_configuration_revision: configurationRevision, expected_availability_revision: availabilityRevision, dataqa_evidence_id: platformId(evidenceId), ...(resultId ? { result_id: platformId(resultId) } : {}),
  });

export const caseOutcomeLabel = (c: Pick<DataQaTestCase, 'outcome' | 'rows' | 'detail'>): string =>
  c.outcome === 'passed' ? (c.rows > 0 ? '通过（' + c.rows + ' 行）' : '通过（行级规则排除了全部行）') : '未通过' + (c.detail ? '：' + c.detail : '');
export const evidenceSummary = (evidence: Pick<DataQaTestEvidence, 'state' | 'cases'>): string => {
  const passed = evidence.cases.filter(c => c.outcome === 'passed').length;
  return (evidence.state === 'passed' ? '通过' : '未通过') + ' · ' + passed + '/' + evidence.cases.length + ' 个用例';
};
/** The 问数 evidence supports deployment only when it passed this configuration revision and covers every assembled model. */
export function evidenceUsable(evidence: DataQaTestEvidence | undefined, configurationRevision: number, versionId: string, models: readonly string[]): boolean {
  if (!evidence || evidence.state !== 'passed' || evidence.configuration_revision !== configurationRevision || evidence.agent_version_id !== versionId) return false;
  const tested = new Set(evidence.cases.map(c => c.model_id));
  return models.length > 0 && models.every(model => tested.has(model));
}
export const loadAvailabilityRevision = async (configurationId: string, port: Port = lazy()): Promise<number> => {
  const value = await port.request('/agent-runtime-configurations/' + platformId(configurationId) + '/availability');
  return isRecord(value) && Number.isSafeInteger(value.revision) ? Number(value.revision) : 0;
};
