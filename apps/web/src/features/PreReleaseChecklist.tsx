import { useCallback, useEffect, useRef, useState } from 'react';
import { access } from '../data/access';
import type { FrozenAgentVersion } from '../data/agent-assembly';
import { deployWithDataQa, evidenceUsable, loadAvailabilityRevision, loadDataQaTests, runDataQaTest, type DataQaTestEvidence } from '../data/agent-dataqa-test';
import { AgentAvailabilityJournal } from '../data/agent-availability-pending';
import { testChannels, AgentRuntimeTestClient, agentDeploymentReference, agentWriteUncertain, type AgentTestAvailability, type AgentTestConfiguration, type AgentTestReadback } from '../data/agent-runtime-test';
import { AgentTestPendingStore } from '../data/agent-test-pending';
import type { CapabilityResultRow } from '../data/business-testing';
import { AgentAssemblyClient } from '../data/agent-assembly';
import { checklist, evidenceInput, routingChanges, type NotCarried, type CheckRow, type RowState } from '../data/pre-release-check';
import { RoutingEvaluationClient, countsForRelease, type EvaluationListItem, type RoutingGateView } from '../data/routing-evaluation';
import { agentTestSignal } from '../data/agent-test-signal';
import { platform } from '../data/service';
import { Alert, Badge, Button, Card, Skeleton } from '../ui/components';
import { navigate } from '../ui/router';

const BADGE: Record<RowState, { text: string; tone: 'green' | 'amber' | 'blue' | 'red' }> = {
  ok: { text: '已完成', tone: 'green' }, bad: { text: '未通过', tone: 'red' }, none: { text: '待完成', tone: 'amber' }, running: { text: '进行中', tone: 'blue' },
};
const errorText = (reason: unknown) => reason instanceof Error ? reason.message : '操作未完成';

interface Facts { notCarried?: NotCarried; dataQa?: DataQaTestEvidence; configuration: AgentTestConfiguration | null; ownerId: string; run: EvaluationListItem | null; carried?: { state: 'completed'; gate: RoutingGateView; carriedFromRevision: number }; test: AgentTestReadback | null; availability: AgentTestAvailability | null }

/** Why an earlier version's automatic test is not carried over: the nearest earlier version that was tested, and what changed since. Never fails the checklist. */
async function explainNotCarried(version: FrozenAgentVersion): Promise<NotCarried | undefined> {
  try {
    const routing = new RoutingEvaluationClient(platform.http), client = new AgentRuntimeTestClient(platform.http);
    const earlier = (await new AgentAssemblyClient(platform.http).versions(version.agent_id)).filter(item => item.revision < version.revision).sort((a, b) => b.revision - a.revision).slice(0, 10);
    for (const candidate of earlier) {
      const other = await client.configuration(candidate).catch(() => null);
      if (!other) continue;
      const gate = await routing.releaseGate(other).catch(() => undefined);
      if (gate) return { revision: gate.revision, changes: routingChanges(earlier.find(item => item.id === gate.versionId) ?? candidate, version) };
    }
  } catch { /* The checklist renders without the explanation. */ }
  return undefined;
}

export type PendingSettlement = 'none' | 'cleared' | 'retained' | 'kept';

/** Before an evidence request: an envelope the server already acknowledged is settled (cleared); an in-doubt one of an
 * older configuration revision is kept aside; an in-doubt one of this configuration stays and must be retried as it was. */
export function settlePendingBeforeEvidence(store: AgentTestPendingStore, configuration: AgentTestConfiguration, ownerId: string): PendingSettlement {
  const existing = store.load(ownerId, configuration.version.id);
  if (!existing) return 'none';
  if (existing.claimId) { store.clear(ownerId, configuration.version.id); return 'cleared'; }
  if (existing.configurationId === configuration.id && (existing.revision !== configuration.revision || existing.digest !== configuration.digest)) {
    store.retainForNewConfiguration(configuration, ownerId);
    return 'retained';
  }
  return 'kept';
}

export const firstQueryName = (version: FrozenAgentVersion, rows: readonly CapabilityResultRow[]) => {
  for (const capability of version.capabilities) {
    const row = rows.find(item => item.capabilityId === capability.capability_id);
    if (row?.kind === 'Query') return row.name;
  }
  return undefined;
};

export function PreReleaseChecklist({ version, rows, onOpenAutomaticTest }: { version: FrozenAgentVersion; rows: readonly CapabilityResultRow[]; onOpenAutomaticTest: () => void }) {
  const [facts, setFacts] = useState<Facts>();
  const [error, setError] = useState(''), [notice, setNotice] = useState(''), [busy, setBusy] = useState('');
  const [tick, setTick] = useState(0);
  const mounted = useRef(true), inFlight = useRef(false);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);
  const refresh = useCallback(() => setTick(value => value + 1), []);
  useEffect(() => agentTestSignal.subscribe(version.id, refresh), [version.id, refresh]);

  useEffect(() => {
    let live = true;
    (async () => {
      const client = new AgentRuntimeTestClient(platform.http);
      const ownerId = (await access.session()).subject_id;
      const configuration = await client.configuration(version);
      if (!configuration) { if (live) setFacts({ configuration, ownerId, run: null, test: null, availability: null }); return; }
      const dataQaModels = configuration.version.configuration.data_qa_models ?? [];
      const dataQa = dataQaModels.length ? await loadDataQaTests(configuration.id).then(rows => rows[0]).catch(() => undefined) : undefined;
      const [runs, test, availability] = await Promise.all([new RoutingEvaluationClient(platform.http).list(configuration, 5), client.latest(configuration, ownerId), client.availability(configuration)]);
      const run = [...runs].filter(item => countsForRelease(item.run)).sort((a, b) => b.run.createdAt.localeCompare(a.run.createdAt))[0] ?? null;
      // No own test: the server may carry over an earlier version's that differs only by channels.
      const found = run ? undefined : await new RoutingEvaluationClient(platform.http).releaseGate(configuration).catch(() => undefined);
      const notCarried = run || found ? undefined : await explainNotCarried(version);
      const carried = found?.carried ? { state: 'completed' as const, gate: found.gate, carriedFromRevision: found.revision } : undefined;
      if (live && mounted.current) { setFacts({ configuration, ownerId, run, carried, test, availability, dataQa, notCarried }); setError(''); }
    })().catch(reason => { if (live && mounted.current) setError(errorText(reason)); });
    return () => { live = false; };
  }, [version, tick]);

  const waiting = facts?.test && ['requested', 'accepted', 'routing'].includes(facts.test.state) || facts?.run?.state === 'running';
  useEffect(() => {
    if (!waiting) return;
    const timer = setTimeout(refresh, 4000);
    return () => clearTimeout(timer);
  }, [waiting, tick, refresh]);

  if (error && !facts) return <Card title="发布前检查"><Alert tone="red">{error}</Alert><Button variant="secondary" onClick={refresh}>重新读取</Button></Card>;
  if (!facts) return <Card title="发布前检查"><Skeleton /></Card>;
  if (!facts.configuration) return <Card title="发布前检查"><Alert tone="amber">这个智能体版本还没有测试入口配置，请先在下方“手动调试与高级操作”中配置。</Alert></Card>;
  const { configuration, ownerId } = facts;
  const queryName = firstQueryName(version, rows);
  const dataQaModels = configuration.version.configuration.data_qa_models ?? [];
  const availability = facts.availability;
  const capabilityName = (publicationId: string) => {
    const capability = version.capabilities.find(item => item.publication_id === publicationId);
    return rows.find(item => item.capabilityId === capability?.capability_id)?.name ?? publicationId.slice(0, 8);
  };
  const view = checklist({
    run: facts.run ?? facts.carried ?? null, test: facts.test, queryName, capabilityName, notCarried: facts.notCarried,
    dataQa: dataQaModels.length ? { evidence: facts.dataQa ? { state: facts.dataQa.state, passed: facts.dataQa.cases.filter(c => c.outcome === 'passed').length, total: facts.dataQa.cases.length } : null, usable: evidenceUsable(facts.dataQa, configuration.revision, version.id, dataQaModels) } : undefined,
    availabilityEnabled: !!availability?.enabled,
    availabilityMatches: !!availability && availability.matches && availability.configurationRevision === configuration.revision && availability.configurationDigest === configuration.digest,
  });

  async function generateDataQa() {
    if (inFlight.current) return;
    inFlight.current = true; setBusy('generate'); setError(''); setNotice('');
    try { await runDataQaTest(configuration.id, configuration.revision, testChannels(configuration.channels)[0] ?? 'web'); setNotice('问数测试已运行'); agentTestSignal.notify(version.id); }
    catch (reason) { setError(errorText(reason)); }
    finally { inFlight.current = false; if (mounted.current) { setBusy(''); refresh(); } }
  }

  async function generate() {
    if (view.generateKind === 'dataqa') return generateDataQa();
    if (inFlight.current || !queryName) return;
    inFlight.current = true; setBusy('generate'); setError(''); setNotice('');
    const input = evidenceInput(queryName);
    let store: AgentTestPendingStore | undefined, hadPending = false;
    try {
      store = new AgentTestPendingStore(sessionStorage);
      hadPending = settlePendingBeforeEvidence(store, configuration, ownerId) === 'kept';
      const pending = await store.prepare(configuration, ownerId, testChannels(configuration.channels)[0] ?? 'web', input);
      const saved = await new AgentRuntimeTestClient(platform.http).request(configuration, ownerId, pending.channel, input, pending.key);
      store.accepted(pending, saved.id);
      setNotice('已提交发布测试，正在生成证据…');
      agentTestSignal.notify(version.id);
    } catch (reason) {
      if (!hadPending && !agentWriteUncertain(reason)) { try { store?.clear(ownerId, version.id); } catch { /* The retained key is then reused on the next attempt. */ } }
      const inDoubt = (() => { try { return !!store?.load(ownerId, version.id); } catch { return false; } })();
      setError(errorText(reason) + (agentWriteUncertain(reason) && inDoubt ? '；请求标识已保留，再次点击会使用同一标识核对。' : ''));
    } finally { inFlight.current = false; if (mounted.current) { setBusy(''); refresh(); } }
  }

  async function enableWithDataQa(evidenceId: string, resultId?: string) {
    inFlight.current = true; setBusy('enable'); setError(''); setNotice('');
    try { await deployWithDataQa(configuration.id, configuration.revision, await loadAvailabilityRevision(configuration.id), evidenceId, resultId); setNotice('测试入口已启用'); }
    catch (reason) { setError(errorText(reason)); }
    finally { inFlight.current = false; if (mounted.current) { setBusy(''); refresh(); } }
  }

  async function enable() {
    const test = facts?.test;
    if (inFlight.current || !view.canEnable) return;
    // With assembled 问数 models the server requires the 问数 evidence (and the business result when there are capabilities).
    if (dataQaModels.length && facts?.dataQa) return enableWithDataQa(facts.dataQa.id, queryName ? test?.resultId : undefined);
    if (!test) return;
    inFlight.current = true; setBusy('enable'); setError(''); setNotice('');
    const journal = new AgentAvailabilityJournal();
    let action: ReturnType<AgentAvailabilityJournal['begin']> | undefined;
    try {
      if (journal.read(ownerId, configuration)) throw new Error('有未完成的启停请求，请在“手动调试与高级操作”中核对后再试。');
      action = journal.begin(ownerId, configuration, 'deploy', availability ?? null, agentDeploymentReference(configuration, test));
      const value = await new AgentRuntimeTestClient(platform.http).deploy(configuration, action.previous, test);
      if (value.actorId !== ownerId) throw new Error('可用性回执的操作者不匹配；原请求继续待核实。');
      journal.clear(action, configuration);
      setNotice('测试入口已启用');
      agentTestSignal.notify(version.id);
    } catch (reason) {
      if (action && !agentWriteUncertain(reason)) { try { journal.clear(action, configuration); } catch { /* A retained record keeps the lock. */ } }
      setError(errorText(reason));
    } finally { inFlight.current = false; if (mounted.current) { setBusy(''); refresh(); } }
  }

  const [automatic, evidence, availabilityRow, release] = view.rows;
  const line = (index: string, title: string, row: CheckRow, action: React.ReactNode) => (
    <li key={title} className="pre-release-row"><span className="pre-release-title">{index} {title}</span><span className="pre-release-badge"><Badge tone={BADGE[row.state].tone}>{row.state === 'running' && <span className="spinner" />}{BADGE[row.state].text}</Badge></span><span className="pre-release-text">{row.text}</span><span className="pre-release-action">{action}</span></li>
  );
  return <Card title="发布前检查">
    <ul className="pre-release-list">
      {line('①', '自动测试', automatic, <Button variant="secondary" onClick={onOpenAutomaticTest}>去自动测试</Button>)}
      {line('②', '发布测试证据', evidence, <Button disabled={!view.canGenerate || !!busy} busy={busy === 'generate'} onClick={() => void generate()}>一键生成</Button>)}
      {line('③', '启用测试入口', availabilityRow, <Button disabled={!view.canEnable || !!busy} busy={busy === 'enable'} onClick={() => void enable()}>启用测试入口</Button>)}
      {line('④', '发布', release, view.canRelease ? <Button onClick={() => navigate((configuration.version.agent_id ? '/agents/' + configuration.version.agent_id + '/releases' : '/releases') + '?configuration=' + configuration.id)}>去发布</Button> : <Button disabled>去发布</Button>)}
    </ul>
    {notice && <Alert>{notice}</Alert>}{error && <Alert tone="red">{error}</Alert>}
    <p className="muted">每次操作后会重新读取最新状态；这里只做测试检查，不会自动发布。</p>
  </Card>;
}
