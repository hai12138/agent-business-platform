import { operations, type OperationsSummary } from './operations-observation';
import { access, accessToken, platformId, type AccessSession } from './access';
import { AgentAssemblyClient, type AgentDraft } from './agent-assembly';
import { realBlueprint } from './business-api';
import { DataError, HttpResponseError, type RecordModel } from './contracts';
import { HttpRepository } from './http';
import { RuntimeRepository } from './workflow-runtime';
import type { RuntimeDeployment, RuntimePage, RuntimeSummary, RuntimeTask } from './workflow-runtime-contract';

export type DashboardRead<T> = { status: 'ok'; value: T } | { status: 'denied' | 'error'; message: string };
export interface DashboardPorts {
  session(): Promise<AccessSession>;
  generation(): number;
  operations?(): Promise<OperationsSummary>;
  businesses(): Promise<RecordModel[]>;
  agents(): Promise<AgentDraft[]>;
  tasks(): Promise<RuntimePage<RuntimeTask>>;
  instances(): Promise<RuntimePage<RuntimeSummary>>;
  deployments(): Promise<RuntimePage<RuntimeDeployment>>;
}
export interface DashboardBusiness {
  id: string; name: string; description: string; revision: number; updatedAt: string;
  needs: { id: string; description: string; kind: string; confirmed: boolean; mandatory: boolean }[];
}
export interface RealDashboardData {
  subjectId: string;
  operations?: DashboardRead<OperationsSummary>;
  businesses: DashboardRead<DashboardBusiness[]>;
  agents: DashboardRead<AgentDraft[]>;
  tasks: DashboardRead<RuntimePage<RuntimeTask>>;
  instances: DashboardRead<RuntimePage<RuntimeSummary>>;
  deployments: DashboardRead<RuntimePage<RuntimeDeployment>>;
}
async function read<T>(operation: () => Promise<T>): Promise<DashboardRead<T>> {
  try { return { status: 'ok', value: await operation() }; }
  catch (error) {
    if (error instanceof HttpResponseError && error.status === 403) return { status: 'denied', message: '当前账号没有此区域的读取权限（403）。请联系管理员按所需范围授权。' };
    if (error instanceof DataError && error.code === 'permission') return { status: 'denied', message: '身份或权限校验未通过，请重新验证当前会话。' };
    return { status: 'error', message: '暂无法加载此区域的数据，请重试。' };
  }
}
function business(record: RecordModel): DashboardBusiness {
  if (record.source !== 'api' || record.module !== 'businesses') throw new DataError('validation', '需要真实业务记录');
  const blueprint = realBlueprint(record);
  return { id: platformId(record.id), name: record.name, description: record.description, revision: record.revision, updatedAt: record.updatedAt,
    needs: blueprint.requirements.map(need => ({ id: platformId(need.id), description: need.description, kind: need.kind, confirmed: need.confirmed, mandatory: need.mandatory })) };
}
/** One authorized window per source. Sparse pages never imply a complete directory or zero total. */
export class RealDashboardService {
  constructor(private readonly ports: DashboardPorts) {}
  async load(): Promise<RealDashboardData> {
    const generation = this.ports.generation();
    const current = () => { if (this.ports.generation() !== generation) throw new DataError('permission', '会话或权限已变化，请重新读取工作台。'); };
    const session = await this.ports.session();
    current();
    if (session.subject_type !== 'human') throw new DataError('permission', '工作台需要已验证的人员会话。');
    const subjectId = platformId(session.subject_id);
    const [businesses, agents, tasks, instances, deployments] = await Promise.all([
      read(async () => (await this.ports.businesses()).map(business)), read(() => this.ports.agents()),
      read(() => this.ports.tasks()), read(() => this.ports.instances()), read(() => this.ports.deployments()),
    ]);
    current();
    const operations = this.ports.operations ? await read(() => this.ports.operations!()) : undefined;
    current();
    return { subjectId, businesses, agents, tasks, instances, deployments, operations };
  }
}
const http = new HttpRepository(import.meta.env.VITE_API_BASE_URL ?? '/api');
const agents = new AgentAssemblyClient(http), runtime = new RuntimeRepository(http);
export const realDashboard = new RealDashboardService({
  operations: () => operations.summary(),
  session: () => access.session(), generation: accessToken.snapshot,
  businesses: () => http.businesses.list(), agents: () => agents.list(100, 0),
  tasks: () => runtime.tasks(), instances: () => runtime.instances(), deployments: () => runtime.deployments(),
});
