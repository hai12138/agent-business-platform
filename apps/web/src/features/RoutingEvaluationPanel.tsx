import { formatDateTime } from '../ui/datetime';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import type { FrozenAgentVersion } from '../data/agent-assembly';
import { DATA_QA_PREFIX, caseConversationError, dataQaLabel, hasPositive, loadAutoCases, mergeAutoCases, selectedTargetText, sourceLabel, targetPatch, targetValue } from '../data/routing-evaluation';
import { loadModel } from '../data/data-qa';
import { AgentRuntimeTestClient, testChannels, type AgentTestConfiguration } from '../data/agent-runtime-test';
import type { CapabilityResultRow } from '../data/business-testing';
import {
  MAX_EVALUATION_CASES, RoutingEvaluationClient, evaluationErrorText, evaluationRequestError, passRate, effectiveVerdict, seedCapabilities, seedCases,
  CATEGORY_TEXT, type RepairRollbackResult, type RepairLineage, type EvaluationCase, type EvaluationListItem, type EvaluationOutcome, type EvaluationReadback,
} from '../data/routing-evaluation';
import {
  MAX_CASES_PER_CALL, NEGATIVES_RANGE, POSITIVES_RANGE, RoutingCaseGenerationClient, casesFromGeneration, fittingPositives, generateInCalls, generationCountValid, generationRequestError, generationTotal, planGenerationCalls,
} from '../data/routing-case-generation';
import { platform } from '../data/service';
import { access } from '../data/access';
import { ProgressBlock, type ProgressInfo } from '../ui/Progress';
import { EvaluationCaseConversation } from './EvaluationCaseConversation';
import { agentTestSignal } from '../data/agent-test-signal';
import { Link } from '../ui/router';
import { DataError } from '../data/contracts';
import { BACKGROUND_TIMEOUT_MS } from '../data/http';
import { addLeftover, removeLeftovers } from '../data/prep-leftovers';
import { PreparationLeftovers } from './PreparationLeftovers';
import { dataRecord, generateTestData, type TestDatum } from '../data/publish-all';
import type { RuntimeValue } from '../data/workflow-runtime-contract';
import type { BusinessVersion } from '../data/business-modeling-contract';
import { buildCoverage } from '../data/publish-coverage';
import { planPreparation, planSummaryText, planTaskContexts, runPreparation, type ExistingTask, type PreparationResult } from '../data/routing-preparation';
import { terminateAll, type BatchResult } from '../data/runtime-terminate';
import { runtimeClient } from '../data/runtime-client';
import { compareRuns } from '../data/instruction-repair';
import { ALL_UNSTABLE_TEXT, RETEST_COST, UNSTABLE_NOTE, buildRetestCases, classifyRetests, failedIndexes, repairEffect } from '../data/retest';
import { CLASS_ORDER, CLASS_TEXT, DISCLOSURE, FailureDiagnosisClient, REPAIR_STEPS, StopError, applyFailureRepair, diagnosisErrorText, diagnosisRequestError, environmentOnly, groupFailures, hasFailure, loadEntries, preparationEntries, saveEntries, type DiagnosisReadback, type PreparationEntry, type RepairProgress, type RepairReport } from '../data/failure-repair';
import { buildRepairDeps, restoreBusinessDraft } from '../data/failure-repair-deps';
import { AgentAssemblyClient } from '../data/agent-assembly';
import { loadRoutingContext, planForScope, type RoutingContext } from '../data/routing-context';
import { regression, undoRepair as undoRepairRun, type RepairSourceView } from '../data/repair-undo';
import { historicalCaseSources, historicalLabel, latestCases, remapCases, type HistoricalSource } from '../data/routing-cases-memory';
import { buildTestRuntimeDriver, listExistingTasks } from '../data/test-runtime-driver';
import { Alert, Button, Checkbox, Field, Input, Pagination, Select, Skeleton, Status, Table } from '../ui/components';
import { randomId } from '../data/webcrypto';

const POLL_MS = 2000;
const CASE_PAGE = 50;
const VERDICT_TEXT = { passed: '通过', passed_after_follow_up: '补充后通过', manual_passed: '人工通过', failed: '未通过', error: '出错' } as const;
const BACKGROUND = { timeoutMs: BACKGROUND_TIMEOUT_MS };
const STALL_MS = 300000;
const NONE = '';
const OUTCOME_TEXT: Record<EvaluationOutcome, string> = {
  single_match: '选中了能力', ambiguous: '识别为多个能力', no_match: '没有匹配任何能力', clarification_required: '要求补充信息',
};
const formatTime = formatDateTime;

/** A run that checks a one-click repair: what it is compared with and how it is undone when it is worse. */
interface RepairWatch { baseline: EvaluationReadback; agentId: string; repairedVersionId: string; lineage: RepairLineage }
/** Test values for a business version, keeping the values already entered for the same fields. */
const testDataFor = (target: BusinessVersion, current: readonly TestDatum[]): TestDatum[] => {
  const kept = new Map(current.map(item => [item.fieldId, item]));
  return generateTestData(target, target.blueprint.fields.map(field => field.id)).map(item => kept.get(item.fieldId) ?? item);
};
const followRounds = (readback: EvaluationReadback, caseIndex: number) => (readback.followUps ?? []).filter(item => item.caseIndex === caseIndex).sort((a, b) => a.round - b.round);

export function RoutingEvaluationPanel({ businessName, version: initialVersion, rows: initialRows, businessVersion: initialBusinessVersion }: { businessName: string; version: FrozenAgentVersion; rows: readonly CapabilityResultRow[]; businessVersion?: BusinessVersion }) {
  // The test context moves with a repair: the repaired agent version, its capabilities and the business version
  // its todos must be prepared in. Every preparation, label and run below reads it, never the original props.
  const [context, setContext] = useState<RoutingContext>(() => ({ version: initialVersion, rows: [...initialRows], businessVersion: initialBusinessVersion }));
  const { version, rows, businessVersion } = context;
  const tests = useMemo(() => new AgentRuntimeTestClient(platform.http), []);
  const client = useMemo(() => new RoutingEvaluationClient(platform.http), []);
  const capabilities = useMemo(() => seedCapabilities(version, rows), [version, rows]);
  const seenNames = useRef(new Map<string, string>());
  const names = useMemo(() => {
    for (const item of capabilities) seenNames.current.set(item.publicationId, item.name);
    return new Map(seenNames.current);
  }, [capabilities]);
  const dataQaIds = useMemo(() => version.configuration.data_qa_models ?? [], [version]);
  const [dataQaNames, setDataQaNames] = useState<ReadonlyMap<string, string>>(new Map());
  const [autoNote, setAutoNote] = useState('');
  useEffect(() => {
    let live = true;
    void Promise.all(dataQaIds.map(id => loadModel(id).then(model => [id, model.name] as const, () => [id, '未知问数模型'] as const))).then(found => { if (live) setDataQaNames(new Map(found)); });
    return () => { live = false; };
  }, [dataQaIds]);
  const [configuration, setConfiguration] = useState<AgentTestConfiguration | null | undefined>();
  const seeded = useRef<EvaluationCase[] | undefined>(undefined);
  const [cases, setCases] = useState<EvaluationCase[]>(() => (seeded.current = seedCases(businessName, capabilities)));
  const [memoryNote, setMemoryNote] = useState('');
  const [historyOpen, setHistoryOpen] = useState(false), [historyAsk, setHistoryAsk] = useState(false);
  const [historySources, setHistorySources] = useState<HistoricalSource[] | undefined>(undefined), [historyChoice, setHistoryChoice] = useState('');
  const casesNow = useRef(cases);
  casesNow.current = cases;
  const [confirmed, setConfirmed] = useState(false);
  const generator = useMemo(() => new RoutingCaseGenerationClient(platform.http), []);
  const [perCapability, setPerCapability] = useState(() => Math.min(fittingPositives(capabilities.length, NEGATIVES_RANGE.initial), fittingPositives(capabilities.length + dataQaIds.length, NEGATIVES_RANGE.initial)));
  const [negativeCount, setNegativeCount] = useState(NEGATIVES_RANGE.initial);
  const [generationConfirmed, setGenerationConfirmed] = useState(false);
  const [regenerateAsk, setRegenerateAsk] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [generationCalls, setGenerationCalls] = useState<{ done: number; total: number }>();
  const [casePage, setCasePage] = useState(1), [resultPage, setResultPage] = useState(1);
  const [generationNotice, setGenerationNotice] = useState<{ tone: 'green' | 'red'; text: string } | undefined>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [active, setActive] = useState<EvaluationReadback>();
  const [previous, setPrevious] = useState<EvaluationListItem[]>([]);
  const [ownerId, setOwnerId] = useState('');
  const [existing, setExisting] = useState<ExistingTask[]>();
  const [preparation, setPreparation] = useState<PreparationResult>();
  const [phase, setPhase] = useState('');
  const [progress, setProgress] = useState<ProgressInfo>();
  const [repairStage, setRepairStage] = useState<ProgressInfo>();
  const [prepFailed, setPrepFailed] = useState<PreparationResult>();
  const [slowReply, setSlowReply] = useState(false);
  const [viewing, setViewing] = useState<number>();
  const [stalledRun, setStalledRun] = useState<string>();
  const progressMark = useRef<{ count: number; at: number }>({ count: -1, at: 0 });
  const [data, setData] = useState<TestDatum[]>(() => businessVersion?.blueprint.fields ? generateTestData(businessVersion, businessVersion.blueprint.fields.map(field => field.id)) : []);
  useEffect(() => {
    if (!businessVersion) return;
    setData(current => testDataFor(businessVersion, current));
  }, [businessVersion]);
  const pendingRun = useRef<{ target: AgentTestConfiguration; runCases: EvaluationCase[]; watch?: RepairWatch } | undefined>(undefined);
  const repairWatch = useRef<(RepairWatch & { runId: string }) | undefined>(undefined);
  const [source, setSource] = useState<RepairSourceView>();
  const [autoUndo, setAutoUndo] = useState<{ state: 'running' | 'done' | 'failed'; before: number; after: number; restored?: number; message?: string }>();
  const [undone, setUndone] = useState<{ restored: number }>();
  const [cleanup, setCleanup] = useState<BatchResult[]>([]);
  const created = useRef<string[]>([]);
  const repairClient = useMemo(() => new FailureDiagnosisClient(platform.http), []);
  const entriesRef = useRef<PreparationEntry[]>([]);
  const [stop, setStop] = useState<{ message: string; link?: { href: string; label: string } }>();
  const [repair, setRepair] = useState<DiagnosisReadback>();
  const [repairConfirmed, setRepairConfirmed] = useState(false);
  const [stable, setStable] = useState<number[]>([]);
  const [unstable, setUnstable] = useState<number[]>([]);
  const [retestNote, setRetestNote] = useState('');
  const [repairBusy, setRepairBusy] = useState(false);
  const [repairError, setRepairError] = useState('');
  const [applying, setApplying] = useState(false);
  const [applyResults, setApplyResults] = useState<RepairReport[]>([]);
  const [baseline, setBaseline] = useState<EvaluationReadback>();
  const [rollback, setRollback] = useState<RepairRollbackResult>();
  const [rollingBack, setRollingBack] = useState(false);
  const [rollbackError, setRollbackError] = useState('');
  const applyProgress = useRef<RepairProgress>({});
  const repairPolling = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const mounted = useRef(true);
  const resultsRef = useRef<HTMLDivElement>(null);
  const [viewTick, setViewTick] = useState(0);
  const polling = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const generationPolling = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; clearTimeout(polling.current); clearTimeout(generationPolling.current); clearTimeout(repairPolling.current); }; }, []);

  useEffect(() => {
    if (viewTick > 0) resultsRef.current?.scrollIntoView?.({ behavior: 'smooth', block: 'start' });
  }, [viewTick]);

  const nodeIdOf = useCallback((stepName: string) => businessVersion?.blueprint.workflow?.nodes.find(node => node.name === stepName)?.id ?? null, [businessVersion]);
  const needsPlan = useMemo(() => businessVersion ? planTaskContexts(cases, capabilities, nodeIdOf) : { needs: [], unresolved: [] }, [businessVersion, cases, capabilities, nodeIdOf]);
  const needKey = needsPlan.needs.map(need => need.key).join(',');
  const driver = useMemo(() => businessVersion && ownerId ? buildTestRuntimeDriver({ version: businessVersion, ownerId, values: dataRecord(data), comment: '自动测试待办准备', keyPrefix: 'routing-prep' }) : undefined, [businessVersion, ownerId, data]);
  useEffect(() => {
    if (!businessVersion || !needsPlan.needs.length) return;
    let live = true;
    (async () => {
      const session = await access.session();
      const owner = session.subject_id;
      const nodes = needsPlan.needs.map(need => need.nodeId);
      const probe = buildTestRuntimeDriver({ version: businessVersion, ownerId: owner, comment: '自动测试待办准备', keyPrefix: 'routing-prep' });
      const tasks = await listExistingTasks(probe, businessVersion, owner, nodes).catch(() => []);
      if (live && mounted.current) { setOwnerId(owner); setExisting(tasks); }
    })().catch(reason => { if (live && mounted.current) setError(reason instanceof Error ? reason.message : '待办准备信息读取失败'); });
    return () => { live = false; };
  }, [businessVersion, needKey]);
  const preparationPlan = useMemo(() => existing ? planPreparation(needsPlan.needs, existing) : undefined, [existing, needsPlan]);

  /** Undo a repair completely (agent and business draft) and continue on the restored agent version. */
  const revertRepair = async (runId: string, repairedVersionId: string, agentId: string, baseAgentVersionId: string) => {
    const assembly = new AgentAssemblyClient(platform.http);
    const outcome = await undoRepairRun({ versions: id => assembly.versions(id), rollback: (run, base, key) => client.rollbackRepair(run, base, key), restoreDraft: restoreBusinessDraft },
      { id: runId, agentVersionId: repairedVersionId }, agentId, baseAgentVersionId);
    const all = await assembly.versions(agentId);
    const restored = all.find(item => item.id === outcome.rollback.agentVersionId), repairedVersion = all.find(item => item.id === repairedVersionId);
    // the restored cases still name the repaired version's publications: carry them back to the restored version
    if (mounted.current) { setRollback(outcome.rollback); setCases(restored && repairedVersion ? remapCases(outcome.rollback.cases, repairedVersion, restored).cases : outcome.rollback.cases); }
    if (restored && mounted.current) {
      const scope = await loadRoutingContext(restored);
      if (mounted.current) setContext(scope);
    }
    return outcome;
  };
  // Acceptance gate: a repair that makes fewer cases pass is undone at once, agent and business draft alike.
  useEffect(() => {
    const watch = repairWatch.current;
    if (!watch || !active || active.run.id !== watch.runId || active.state !== 'completed') return;
    repairWatch.current = undefined;
    const worse = regression(watch.baseline, active);
    if (!worse) return;
    setAutoUndo({ state: 'running', before: worse.before, after: worse.after });
    void revertRepair(active.run.id, watch.repairedVersionId, watch.agentId, watch.lineage.baseAgentVersionId).then(
      outcome => { if (mounted.current) setAutoUndo({ state: 'done', before: worse.before, after: worse.after, restored: outcome.restoredBusinesses }); },
      reason => { if (mounted.current) setAutoUndo({ state: 'failed', before: worse.before, after: worse.after, message: caseConversationError(reason, '自动撤销失败') }); },
    );
  }, [active]);
  // The repair a completed run checks, recorded or inferred: it can be undone later too, after a reload.
  useEffect(() => {
    setSource(undefined);
    if (!active || active.state !== 'completed' || active.run.purpose === 'retest' || !active.run.agentVersionId) return;
    let live = true;
    client.repairSource(active.run.id).then(found => { if (live && mounted.current) setSource(found); }, () => undefined);
    return () => { live = false; };
  }, [active?.run.id, active?.state, client]);

  // The case table opens with the cases of the latest ordinary run of this agent (carried to this version), not the
  // default seed; it never replaces cases the tester has already changed.
  useEffect(() => {
    let live = true;
    const assembly = new AgentAssemblyClient(platform.http);
    latestCases({ versions: id => assembly.versions(id), configuration: target => tests.configuration(target), runs: target => client.list(target, 10), repairSource: runId => client.repairSource(runId), readRun: runId => client.read(runId).then(readback => readback.run) }, version).then(found => {
      if (!live || !mounted.current || !found) return;
      if (casesNow.current !== seeded.current) return;
      seeded.current = found.cases;
      setCases(found.cases);
      setMemoryNote('已载入最近一次自动测试的 ' + found.cases.length + ' 条用例（' + formatTime(found.createdAt) + (found.fromRepairBase ? '，来自修复前的测试，修订 ' + found.fromRevision : found.fromRevision !== version.revision ? '，来自修订 ' + found.fromRevision : '') + '）' + (found.dropped ? '；其中 ' + found.dropped + ' 条的预期能力在当前版本已不存在，已移除' : '') + '。');
    }, () => undefined);
    return () => { live = false; };
  }, [version, tests, client]);

  const openHistory = async () => {
    setHistoryOpen(true); setHistoryAsk(false); setHistorySources(undefined);
    const assembly = new AgentAssemblyClient(platform.http);
    const found = await historicalCaseSources({ versions: id => assembly.versions(id), configuration: target => tests.configuration(target), runs: target => client.list(target, 10) }, version).catch(() => []);
    if (!mounted.current) return;
    setHistorySources(found); setHistoryChoice(found[0]?.runId ?? '');
  };
  const applyHistory = () => {
    const source = historySources?.find(item => item.runId === historyChoice);
    if (!source) return;
    const carried = remapCases(source.run.cases, source.version, version);
    seeded.current = carried.cases;
    setCases(carried.cases); setConfirmed(false); setCasePage(1); setHistoryOpen(false); setHistoryAsk(false);
    setMemoryNote('已载入所选自动测试的 ' + carried.cases.length + ' 条用例（' + formatTime(source.createdAt) + (source.revision !== version.revision ? '，来自修订 ' + source.revision : '') + '）' + (carried.dropped ? '；其中 ' + carried.dropped + ' 条的预期能力在当前版本已不存在，已移除' : '') + '。');
  };

  const refreshList = useCallback(async (value: AgentTestConfiguration) => {
    const items = await client.list(value, 10, BACKGROUND).catch(() => undefined);
    if (items && mounted.current) setPrevious([...items].sort((a, b) => b.run.createdAt.localeCompare(a.run.createdAt)));
  }, [client]);

  useEffect(() => {
    setConfiguration(undefined);
    tests.configuration(version).then(async value => {
      if (!mounted.current) return;
      setConfiguration(value);
      if (value) await refreshList(value);
    }).catch(reason => { if (mounted.current) { setConfiguration(null); setError(reason instanceof Error ? reason.message : '测试入口读取失败'); } });
  }, [tests, version, refreshList]);

  useEffect(() => {
    if (!configuration || !previous.some(item => item.state !== 'completed')) return;
    const timer = setTimeout(() => void refreshList(configuration), POLL_MS * 2);
    return () => clearTimeout(timer);
  }, [previous, configuration, refreshList]);

  const finish = useCallback(async () => {
    const ids = created.current;
    created.current = [];
    if (!ids.length) return;
    setPhase('正在清理自动创建的测试流程…');
    setProgress({ stage: '清理自动创建的测试流程', done: 0, total: ids.length });
    const summaries = await Promise.all(ids.map(id => runtimeClient.detail(id).then(detail => detail.summary).catch(() => undefined)));
    const open = summaries.filter((item): item is NonNullable<typeof item> => !!item && item.workflow_state !== 'completed' && item.workflow_state !== 'cancelled');
    let done = ids.length - open.length;
    if (mounted.current) setProgress({ stage: '清理自动创建的测试流程', done, total: ids.length });
    try {
      const results = await terminateAll(open, '自动测试结束后自动清理', () => { done += 1; if (mounted.current) setProgress({ stage: '清理自动创建的测试流程', done, total: ids.length }); });
      if (businessVersion) removeLeftovers(ownerId, businessVersion.business_id, ids.filter(id => !results.some(item => item.id === id && !item.ok)));
      if (mounted.current) setCleanup(results);
    } finally {
      if (mounted.current) { setPhase(''); setProgress(undefined); }
    }
  }, [ownerId, businessVersion]);

  const follow = useCallback((id: string, value: AgentTestConfiguration) => {
    clearTimeout(polling.current);
    progressMark.current = { count: -1, at: Date.now() };
    setStalledRun(undefined);
    const tick = async () => {
      try {
        const readback = await client.read(id, { ...BACKGROUND, onSlow: () => { if (mounted.current) setSlowReply(true); } });
        if (!mounted.current) return;
        setSlowReply(false);
        setActive(readback);
        const finished = readback.summary.total - readback.summary.pending;
        if (finished !== progressMark.current.count) { progressMark.current = { count: finished, at: Date.now() }; setStalledRun(undefined); }
        else if (readback.state !== 'completed' && Date.now() - progressMark.current.at > STALL_MS) setStalledRun(id);
        if (readback.state === 'completed') { setBusy(false); agentTestSignal.notify(value.version.id); await refreshList(value); await finish(); return; }
      } catch (reason) {
        if (!mounted.current) return;
        // A slow or dropped poll is not a failure: keep waiting; stalling progress is judged separately.
        if (reason instanceof DataError && reason.code === 'network') setSlowReply(true);
        else setError(reason instanceof Error ? reason.message : '读取测试进度失败');
      }
      polling.current = setTimeout(() => void tick(), POLL_MS);
    };
    void tick();
  }, [client, refreshList, finish]);

  if (configuration === undefined) return <Skeleton />;
  if (!configuration) return <Alert tone="blue">这个智能体版本还没有配置测试入口。请先在本页上方「对话测试」中点击「配置测试入口」，保存后刷新本页即可运行自动测试。{error && ' ' + error}</Alert>;

  const trimmed = cases.map(item => item.utterance.trim());
  const valid = cases.length > 0 && cases.length <= MAX_EVALUATION_CASES && trimmed.every(text => text && text.length <= 2000) &&
    new Set(trimmed).size === trimmed.length && hasPositive(cases);
  const addAuto = async (target: AgentTestConfiguration) => {
    try {
      const merged = mergeAutoCases(cases, await loadAutoCases(target.id, platform.http));
      setCases(merged.cases);
      setAutoNote(merged.added ? '已加入 ' + merged.added + ' 条来自已发布示例的用例（不调用模型）' + (merged.skipped ? '，跳过 ' + merged.skipped + ' 条重复或超出上限的' : '') + '。' : '没有可加入的新示例用例：问数模型需要已发布，且有正例示例；重复的问题已跳过。');
    } catch (reason) { setAutoNote(reason instanceof Error ? reason.message : '读取示例用例失败'); }
  };
  const update = (index: number, patch: Partial<EvaluationCase>) => setCases(list => list.map((item, position) => position === index ? { ...item, ...patch } : item));
  /** Runs `runCases` in `scope`: the todos are planned from these very cases and prepared in the scope's business
   * version, so a run after a repair prepares in the repaired business version, not the one the page opened with. */
  const execute = async (target: AgentTestConfiguration, runCases: EvaluationCase[], scope: RoutingContext = context, watch?: RepairWatch) => {
    setBusy(true); setError(''); setActive(undefined); setCleanup([]); setPreparation(undefined);
    try {
      const scopeVersion = scope.businessVersion;
      const plan = planForScope(scope, runCases);
      if (plan.needs.length && scopeVersion) {
        setPhase('正在准备待办…');
        const owner = ownerId || (await access.session()).subject_id;
        const values = scopeVersion.id === businessVersion?.id ? data : testDataFor(scopeVersion, data);
        const runDriver = buildTestRuntimeDriver({ version: scopeVersion, ownerId: owner, values: dataRecord(values), comment: '自动测试待办准备', keyPrefix: 'routing-prep' });
        const runCoverage = buildCoverage(scopeVersion.blueprint);
        // Tasks may have been ended since the page read them (e.g. cleaned up from the 未结束 card): plan again from now.
        const fresh = await listExistingTasks(runDriver, scopeVersion, owner, plan.needs.map(need => need.nodeId)).catch(() => []);
        const livePlan = planPreparation(plan.needs, fresh);
        if (mounted.current && scopeVersion.id === businessVersion?.id) setExisting(fresh);
        setProgress({ stage: '准备待办', done: 0, total: livePlan.reuse.length + livePlan.create.length });
        const format = (reason: unknown) => reason instanceof Error ? reason.message : '操作失败';
        const outcome = await runPreparation({
          ensureDeployment: () => runDriver.ensureDeployment(), start: async (deploymentId, key) => { const started = await runDriver.plainStart(deploymentId, key); addLeftover(owner, scopeVersion.business_id, started.instanceId); return started; }, openTask: instanceId => runDriver.openTask(instanceId), explainStuck: current => runDriver.explainStuck(current), pathTo: runCoverage.initial ? nodeId => runCoverage.pathTo(nodeId) : undefined,
          act: (view, action, key) => runDriver.plainTask(view, action, key), interaction: taskId => runDriver.view(taskId), newKey: () => 'routing-prep-' + randomId(),
        }, livePlan, format, (done, total) => { if (mounted.current) setProgress({ stage: '准备待办', done, total }); });
        created.current = outcome.createdInstanceIds;
        entriesRef.current = preparationEntries(runCases, outcome.unavailable);
        if (mounted.current) { setPreparation(outcome); setPhase(''); setProgress(undefined); }
        if (outcome.unavailable.length) {
          pendingRun.current = { target, runCases, watch };
          if (mounted.current) { setPrepFailed(outcome); setBusy(false); }
          return;
        }
      }
      else entriesRef.current = preparationEntries(runCases, []);
      await startEvaluation(target, runCases, watch);
    } catch (reason) { if (mounted.current) { setError(evaluationRequestError(reason)); setBusy(false); setPhase(''); setProgress(undefined); } await finish(); }
  };
  const startEvaluation = async (target: AgentTestConfiguration, runCases: EvaluationCase[], watch?: RepairWatch) => {
    const fieldValues = Object.fromEntries(Object.entries(dataRecord(data)).filter(([, value]) => value !== null && value !== '').map(([id, value]) => [id, String(value)]));
    const run = await client.request(target, testChannels(target.channels)[0] ?? 'web', runCases, 'routing-eval:' + randomId(), fieldValues, undefined, watch?.lineage);
    saveEntries(run.id, entriesRef.current.length ? entriesRef.current : preparationEntries(runCases, []));
    agentTestSignal.notify(target.version.id);
    repairWatch.current = watch ? { ...watch, runId: run.id } : undefined;
    follow(run.id, target);
  };
  const stopAfterPreparationFailure = async () => {
    pendingRun.current = undefined; setPrepFailed(undefined);
    await finish();
  };
  const runAnyway = async () => {
    const pending = pendingRun.current;
    if (!pending) return;
    pendingRun.current = undefined; setPrepFailed(undefined); setBusy(true); setError('');
    try { await startEvaluation(pending.target, pending.runCases, pending.watch); }
    catch (reason) { if (mounted.current) { setError(evaluationRequestError(reason)); setBusy(false); } await finish(); }
  };
  const setValue = (datum: TestDatum, raw: string) => setData(current => current.map(item => {
    if (item.fieldId !== datum.fieldId) return item;
    const field = businessVersion?.blueprint.fields.find(entry => entry.id === item.fieldId);
    const value: RuntimeValue = field && (field.field_type === 'integer' || field.field_type === 'decimal') ? (raw === '' ? null : Number(raw)) : field?.field_type === 'boolean' ? raw === 'true' : raw;
    return { ...item, value };
  }));
  const anyRunning = busy || generating || repairBusy || applying || !!phase || !!prepFailed;
  const shownProgress: ProgressInfo | undefined = progress
    ?? (busy && active && active.state !== 'completed' ? { stage: '运行评估', done: active.summary.total - active.summary.pending, total: active.summary.total }
      : busy ? { stage: phase || '提交自动测试' }
      : generating ? { stage: generationCalls && generationCalls.total > 1 ? '正在由模型生成用例（第 ' + Math.min(generationCalls.done + 1, generationCalls.total) + ' / ' + generationCalls.total + ' 次调用）' : '正在由模型生成用例', ...(generationCalls && generationCalls.total > 1 ? { done: generationCalls.done, total: generationCalls.total } : {}) }
      : repairBusy ? (repairStage ?? { stage: '正在生成修复方案' })
      : applying ? { stage: '应用修复', done: applyResults.filter(item => item.ok).length, total: REPAIR_STEPS.length }
      : phase ? { stage: phase } : undefined);
  const submit = () => execute(configuration, cases);
  const entries = active ? loadEntries(active.run.id, active.run.cases.length) : [];
  const requestRepair = async () => {
    if (!active) return;
    setRepair(undefined); setRepairError(''); setApplyResults([]); setStop(undefined); applyProgress.current = {};
    setStable([]); setUnstable([]); setRetestNote(''); setRepairStage({ stage: '第 1 / 2 步：提交复测' });
    if (environmentOnly(active, entries)) { setBaseline(active); await execute(configuration, active.run.cases); return; }
    setRepairBusy(true);
    const runId = active.run.id;
    try {
      const fieldValues = Object.fromEntries(Object.entries(dataRecord(data)).filter(([, value]) => value !== null && value !== '').map(([id, value]) => [id, String(value)]));
      const retestRun = await client.request(configuration, active.run.channel, buildRetestCases(active.run.cases, failedIndexes(active)), 'retest:' + randomId(), fieldValues, runId);
      const retestStage = (readback: EvaluationReadback) => setRepairStage({ stage: '第 1 / 2 步：复测失败用例', done: readback.summary.total - readback.summary.pending, total: readback.summary.total });
      let retest = await client.read(retestRun.id);
      retestStage(retest);
      while (retest.state !== 'completed') {
        await new Promise(resolve => setTimeout(resolve, POLL_MS));
        if (!mounted.current) return;
        retest = await client.read(retestRun.id);
        if (mounted.current) retestStage(retest);
      }
      setRepairStage({ stage: '第 2 / 2 步：模型诊断失败原因并生成修复方案' });
      const verdict = classifyRetests(active, retest);
      setStable(verdict.stable); setUnstable(verdict.unstable);
      if (!verdict.stable.length) { setRetestNote(ALL_UNSTABLE_TEXT); setRepairBusy(false); return; }
      const stableEntries = entries.filter(item => verdict.stable.includes(item.case_index));
      const run = verdict.unstable.length ? await repairClient.request(runId, 'failure-diagnosis:' + randomId(), stableEntries, verdict.stable) : await repairClient.request(runId, 'failure-diagnosis:' + randomId(), stableEntries);
      const tick = async () => {
        try {
          const readback = await repairClient.read(run.id, runId);
          if (!mounted.current) return;
          if (readback.state !== 'pending') { setRepair(readback); setRepairBusy(false); return; }
        } catch (reason) {
          if (!mounted.current) return;
          setRepairError(diagnosisRequestError(reason)); setRepairBusy(false); return;
        }
        repairPolling.current = setTimeout(() => void tick(), POLL_MS);
      };
      await tick();
    } catch (reason) { if (mounted.current) { setRepairError(diagnosisRequestError(reason)); setRepairBusy(false); } }
  };
  const applyAndRerun = async () => {
    // a 问数-only agent has no business version: only instruction / corpus fixes can be applied
    if (!repair || repair.state !== 'completed' || !active || applying || (!businessVersion && (repair.flowRequest || repair.capabilityFixes.length))) return;
    setApplying(true); setStop(undefined);
    const before = baseline ?? active;
    try {
      const deps = buildRepairDeps({ businessId: businessVersion?.business_id ?? '', ownerId, version, configuration, wizardLink: businessVersion ? '/businesses/' + businessVersion.business_id : '/' });
      const progress = await applyFailureRepair(deps, { diagnosis: repair, cases: before.run.cases, currentCapabilities: new Set(version.capabilities.map(item => item.publication_id)) }, applyProgress.current,
        item => setApplyResults(list => [...list.filter(entry => entry.step !== item.step), item]), reason => reason instanceof Error ? reason.message : '操作失败');
      if (!mounted.current) return;
      setBaseline(before);
      let scope = context;
      let watch: RepairWatch | undefined;
      if (progress.version && progress.version.id !== version.id) {
        scope = await loadRoutingContext(progress.version);
        if (!mounted.current) return;
        setContext(scope);
        if (before.run.agentVersionId) watch = { baseline: before, agentId: version.agent_id, repairedVersionId: progress.version.id, lineage: { diagnosisId: repair.id, baseRunId: before.run.id, baseAgentVersionId: before.run.agentVersionId } };
      }
      await execute(progress.configuration ?? configuration, progress.cases ?? before.run.cases, scope, watch);
    } catch (reason) {
      if (mounted.current) setStop(reason instanceof StopError ? { message: reason.message, link: reason.link } : { message: reason instanceof Error ? reason.message : '应用修复失败' });
    } finally { if (mounted.current) setApplying(false); }
  };
  const effect = baseline && active && active.state === 'completed' && active.run.id !== baseline.run.id && stable.length ? repairEffect(baseline, active, stable, !!repair && (repair.instruction !== null || repair.capabilityFixes.length > 0)) : undefined;
  const comparison = baseline && active && active.state === 'completed' && active.run.id !== baseline.run.id ? compareRuns(baseline, active) : undefined;
  const undoRepair = async () => {
    if (!active?.run.agentVersionId || !source || rollingBack) return;
    setRollingBack(true); setRollbackError('');
    try {
      const outcome = await revertRepair(active.run.id, active.run.agentVersionId, version.agent_id, source.baseAgentVersionId);
      if (!mounted.current) return;
      setUndone({ restored: outcome.restoredBusinesses });
    } catch (reason) { if (mounted.current) setRollbackError(caseConversationError(reason, '撤销失败，请稍后重试')); }
    finally { if (mounted.current) setRollingBack(false); }
  };
  const targetCount = capabilities.length + dataQaIds.length;
  const generationValid = generationCountValid(targetCount, perCapability, negativeCount);
  const generationPlan = planGenerationCalls(targetCount, perCapability, negativeCount);
  const callsText = generationPlan.length > 1 ? ' ' + generationPlan.length + ' 次' : '一次';
  const generate = async () => {
    setGenerating(true); setGenerationNotice(undefined); setRegenerateAsk(false); setGenerationCalls(undefined);
    const channel = testChannels(configuration.channels)[0] ?? 'web';
    try {
      const outcome = await generateInCalls({
        request: (positives, negatives, key) => generator.request(configuration, channel, positives, negatives, key),
        read: id => generator.read(id, configuration),
        wait: () => new Promise(resolve => { generationPolling.current = setTimeout(resolve, POLL_MS); }),
        progress: (done, total) => { if (mounted.current) setGenerationCalls({ done, total }); },
        cancelled: () => !mounted.current,
      }, targetCount, perCapability, negativeCount, 'routing-cases:' + randomId());
      if (!mounted.current) return;
      const generated = casesFromGeneration(outcome.cases);
      if (generated.length) { setCases(generated); setConfirmed(false); setCasePage(1); }
      setGenerationNotice(outcome.failure
        ? { tone: 'red', text: (generated.length ? '已生成 ' + generated.length + ' 条用例并保留；' : '') + '第 ' + outcome.failure.call + ' / ' + outcome.calls + ' 次调用失败，已停止，不会自动重试：' + outcome.failure.text }
        : { tone: 'green', text: '已生成 ' + generated.length + ' 条用例，可以修改后再运行自动测试' });
    } catch (reason) {
      if (mounted.current) setGenerationNotice({ tone: 'red', text: generationRequestError(reason) });
    } finally { if (mounted.current) { setGenerating(false); setGenerationConfirmed(false); setGenerationCalls(undefined); } }
  };
  const open = async (id: string) => {
    setError('');
    try { const readback = await client.read(id); if (mounted.current) { setActive(readback); setViewTick(value => value + 1); if (readback.state !== 'completed') follow(id, configuration); } }
    catch (reason) { if (mounted.current) setError(reason instanceof Error ? reason.message : '读取测试失败'); }
  };
  const label = (id: string | null) => id === null ? '不应匹配任何能力' : (names.get(id) ?? '未知能力');
  const caseLabel = (item: EvaluationCase) => item.expectedDataQaModelId ? dataQaLabel(dataQaNames.get(item.expectedDataQaModelId) ?? '未知问数模型') : label(item.expectedPublicationId);
  const resultRows = active ? [...active.results].sort((a, b) => a.caseIndex - b.caseIndex) : [];

  return <div className="stack">
    <Alert tone="amber">每条用例会在测试对话中运行智能体（产生模型费用）：查询会真实执行，办理操作只记录、不生成待确认操作。</Alert>
    <div className="stack">
      <h4>由模型生成用例</h4>
      <div className="actions">
        <Field label={'每个能力的正例数（1–' + POSITIVES_RANGE.max + '）'}><Input type="number" aria-label="每个能力的正例数" min={POSITIVES_RANGE.min} max={POSITIVES_RANGE.max} value={perCapability} onChange={event => setPerCapability(Number(event.target.value))} /></Field>
        <Field label={'反例数（0–' + NEGATIVES_RANGE.max + '）'}><Input type="number" aria-label="反例数" min={NEGATIVES_RANGE.min} max={NEGATIVES_RANGE.max} value={negativeCount} onChange={event => setNegativeCount(Number(event.target.value))} /></Field>
      </div>
      <p>将生成 {generationTotal(targetCount, perCapability, negativeCount)} 条用例{generationValid ? '' : '（需不超过 ' + MAX_EVALUATION_CASES + ' 条，且数量在允许范围内）'}。将调用{callsText}业务分析模型{generationPlan.length > 1 ? '（每次最多 ' + MAX_CASES_PER_CALL + ' 条，依次进行，失败即停止，已生成的用例会保留）' : ''}（产生费用），生成结果会替换下面的用例表，仍可修改。</p>
      <Checkbox label={'我确认调用' + callsText + '业务分析模型并接受产生的费用'} checked={generationConfirmed} onChange={event => setGenerationConfirmed(event.target.checked)} />
      {!generationValid && <Alert tone="amber">当前设置共 {generationTotal(targetCount, perCapability, negativeCount)} 条，超过 {MAX_EVALUATION_CASES} 条上限（共 {targetCount} 个能力）。请调低每个能力的正例数或反例数。</Alert>}
      <Button variant="secondary" busy={generating} disabled={!generationConfirmed || !generationValid || anyRunning || regenerateAsk} onClick={() => setRegenerateAsk(true)}>{generating ? '生成中…' : cases.length ? '重新生成用例' : '由模型生成用例'}</Button>
      {regenerateAsk && !generating && <Alert tone="amber" title="确认重新生成">
        <p>将用新生成的用例替换当前用例表（当前的修改会丢失），并调用{callsText}业务分析模型。</p>
        <div className="actions"><Button disabled={anyRunning} onClick={() => void generate()}>确认替换并生成</Button><Button variant="secondary" onClick={() => setRegenerateAsk(false)}>取消</Button></div>
      </Alert>}
      {generationNotice && <Alert tone={generationNotice.tone === 'green' ? 'green' : 'red'}>{generationNotice.text}</Alert>}
    </div>
    <Table caption="自动测试用例" rows={cases.map((item, index) => ({ ...item, index })).slice((Math.min(casePage, Math.max(1, Math.ceil(cases.length / CASE_PAGE))) - 1) * CASE_PAGE, Math.min(casePage, Math.max(1, Math.ceil(cases.length / CASE_PAGE))) * CASE_PAGE)} rowKey={row => String(row.index)} columns={[
      { key: 'utterance', title: '用户话术', render: row => <Input aria-label={'话术 ' + (row.index + 1)} value={row.utterance} maxLength={2000} onChange={event => update(row.index, { utterance: event.target.value })} /> },
      { key: 'followUp', title: '补充（追问时发送）', render: row => <Input aria-label={'补充 ' + (row.index + 1)} value={row.followUp ?? ''} maxLength={2000} disabled={row.expectedPublicationId === null} onChange={event => update(row.index, { followUp: event.target.value || undefined })} /> },
      { key: 'source', title: '来源', render: row => sourceLabel(row) || '手写或生成' },
      { key: 'expected', title: '预期能力', render: row => <Select aria-label={'预期能力 ' + (row.index + 1)} value={targetValue(row)} onChange={event => update(row.index, targetPatch(event.target.value))}>
        {capabilities.map(item => <option key={item.publicationId} value={item.publicationId}>{item.name}</option>)}{dataQaIds.map(id => <option key={id} value={DATA_QA_PREFIX + id}>{dataQaLabel(dataQaNames.get(id) ?? '问数模型')}</option>)}<option value={NONE}>不应匹配任何能力</option></Select> },
      { key: 'remove', title: '操作', render: row => <Button variant="secondary" onClick={() => setCases(list => list.filter((_, position) => position !== row.index))}>删除</Button> },
    ]} />
    {cases.length > CASE_PAGE && <Pagination page={Math.min(casePage, Math.ceil(cases.length / CASE_PAGE))} count={cases.length} pageSize={CASE_PAGE} onChange={setCasePage} />}
    <div className="actions">
      <Button variant="secondary" disabled={cases.length >= MAX_EVALUATION_CASES} onClick={() => setCases(list => [...list, { utterance: '', expectedPublicationId: capabilities[0]?.publicationId ?? null }])}>添加用例</Button>
      <Button variant="secondary" onClick={() => setCases(seedCases(businessName, capabilities))}>恢复模板用例</Button>
      <Button variant="secondary" disabled={anyRunning} onClick={() => void openHistory()}>载入历史用例</Button>
      {dataQaIds.length > 0 && configuration && <Button variant="secondary" onClick={() => void addAuto(configuration)}>加入问数示例用例</Button>}
    </div>
    {historyOpen && <div className="stack">
      {historySources === undefined ? <p className="muted">正在读取历史测试…</p> : historySources.length === 0 ? <p className="muted">本智能体最近的版本上没有历史测试。</p> : <>
        <Field label="历史测试"><Select aria-label="历史测试" value={historyChoice} onChange={event => { setHistoryChoice(event.target.value); setHistoryAsk(false); }}>
          {historySources.map(item => <option key={item.runId} value={item.runId}>{historicalLabel(item, formatTime(item.createdAt))}</option>)}
        </Select></Field>
        <div className="actions">
          <Button variant="secondary" disabled={!historyChoice || anyRunning} onClick={() => casesNow.current !== seeded.current ? setHistoryAsk(true) : applyHistory()}>载入所选用例</Button>
          <Button variant="secondary" onClick={() => { setHistoryOpen(false); setHistoryAsk(false); }}>取消</Button>
        </div>
        {historyAsk && <Alert tone="amber" title="确认载入历史用例">
          <p>将用所选测试的用例替换当前用例表（当前的修改会丢失）。</p>
          <div className="actions"><Button disabled={anyRunning} onClick={applyHistory}>确认替换</Button><Button variant="secondary" onClick={() => setHistoryAsk(false)}>取消</Button></div>
        </Alert>}</>}
    </div>}
    {memoryNote && <Alert tone="blue">{memoryNote}</Alert>}
    {autoNote && <Alert tone="blue">{autoNote}</Alert>}
    {!valid && <p className="muted">用例需非空且不重复（最多 {MAX_EVALUATION_CASES} 条），并且至少一条应匹配某个能力。</p>}
    {needsPlan.needs.length > 0 && <div className="stack">
      <h4>办理类用例的待办准备</h4>
      {!preparationPlan ? <p className="muted">正在读取现有待办…</p> : <p>{planSummaryText(preparationPlan)}</p>}
      {data.length > 0 && <><p className="muted">以下均为测试数据，将写入平台；可修改。</p>
        <Table caption="准备待办的测试数据" rows={data} rowKey={item => item.fieldId} columns={[
          { key: 'label', title: '字段', render: item => item.label },
          { key: 'value', title: '测试数据', render: item => item.skipped ? <span className="muted">{item.skipped}</span> : <Input aria-label={item.label + '测试数据'} value={String(item.value ?? '')} disabled={anyRunning} onChange={event => setValue(item, event.target.value)} /> },
        ]} /></>}
      {needsPlan.unresolved.map(item => <Alert key={item.publicationId} tone="amber">{names.get(item.publicationId) ?? '能力'}：{item.reason}</Alert>)}
    </div>}
    {businessVersion && <PreparationLeftovers businessId={businessVersion.business_id} disabled={busy || !!phase} />}
    {shownProgress && <ProgressBlock {...shownProgress} />}
    {slowReply && <p className="muted">服务器响应较慢，仍在等待…</p>}
    {stalledRun && <Alert tone="amber" title="评估长时间没有进展">运行 {stalledRun} 超过 5 分钟没有新的结果。可以继续等待，或稍后到历史自动测试中查看。</Alert>}
    {prepFailed && <Alert tone="red" title="部分待办未能准备">
      <p>未准备好的能力在评估里会被判为“能力不可用”。尚未调用任何模型。</p>
      <div className="actions"><Button onClick={() => void stopAfterPreparationFailure()}>终止已新建的流程并停止</Button><Button variant="secondary" onClick={() => void runAnyway()}>仍然运行（这些用例将判为能力不可用）</Button></div>
    </Alert>}
    {preparation && preparation.unavailable.length > 0 && <Alert tone="amber" title="部分待办未能准备">{preparation.unavailable.map(item => <p key={item.publicationId}>{names.get(item.publicationId) ?? '能力'}：{item.reason}</p>)}</Alert>}
    {cleanup.length > 0 && <Alert tone={cleanup.every(item => item.ok) ? 'green' : 'amber'} title="自动清理结果">{cleanup.map(item => <p key={item.id}>{item.id.slice(0, 8)}：{item.message}</p>)}{cleanup.some(item => !item.ok) && <p>失败的流程可在页面下方「未结束的测试流程」中处理。</p>}</Alert>}
    <p>将进行 {cases.length} 次模型调用（产生费用）</p>
    <Checkbox label={'我确认运行 ' + cases.length + ' 次模型调用并接受产生的费用'} checked={confirmed} onChange={event => setConfirmed(event.target.checked)} />
    <Button disabled={!confirmed || !valid || anyRunning || (needsPlan.needs.length > 0 && (!preparationPlan || !driver))} onClick={() => void submit()}>{busy ? '测试进行中…' : '开始自动测试'}</Button>
    {error && <Alert tone="red">{error}</Alert>}
    {(applying || applyResults.length > 0) && <div className="stack"><h4>应用修复进度</h4><ul>{REPAIR_STEPS.map(item => { const result = applyResults.find(entry => entry.step === item.step); return <li key={item.step}>{item.label}：{result ? (result.ok ? '完成' + (result.skipped?.length ? '（跳过 ' + result.skipped.length + ' 项已不存在的能力）' : '') : '失败：' + result.message) : '等待'}</li>; })}</ul>{stop && <Alert tone="red">{stop.message}{stop.link && <> <Link href={stop.link.href}>{stop.link.label}</Link></>}</Alert>}</div>}
    {effect && <Alert tone="blue" title="修复效果"><p>修复目标用例：修复前 失败 {effect.total} → 修复后 通过 {effect.fixed} / {effect.total}</p><ul>{effect.targets.map(row => <li key={row.caseIndex}>{row.utterance}：{row.after === 'passed' ? '通过' : row.after === 'failed' ? '仍失败' : '未运行'}</li>)}</ul><p>其余用例的变化：{effect.otherChanged} 条。{effect.note}</p></Alert>}
    {comparison && <Alert tone="blue" title="修复前后对比">
      <p>通过率：{comparison.before.rate}% → {comparison.after.rate}%</p>
      {Object.keys({ ...comparison.before.byCategory, ...comparison.after.byCategory }).filter(key => key !== 'passed').map(key => <p key={key}>{CATEGORY_TEXT[key as keyof typeof CATEGORY_TEXT].reason}：{comparison.before.byCategory[key] ?? 0} → {comparison.after.byCategory[key] ?? 0}</p>)}
      <p>新版本已冻结，尚未发布；发布前请刷新页面并选择新版本。</p>
    </Alert>}
    {autoUndo && <Alert tone={autoUndo.state === 'failed' ? 'red' : 'amber'} title="修复使结果变差">
      <p>修复后通过的用例由 {autoUndo.before} 条降到 {autoUndo.after} 条，{autoUndo.state === 'running' ? '正在自动撤销本次修复…' : autoUndo.state === 'done' ? '已自动撤销本次修复。' : '自动撤销没有完成：' + (autoUndo.message ?? '') + '，请点下方“撤销这次修复”。'}</p>
    </Alert>}
    {source && !rollback && autoUndo?.state !== 'running' && <Alert tone="blue" title="这次测试的智能体来自一键修复">
      <p>撤销会把智能体恢复为修复前的说明与能力，并把被修复改动过的业务草稿恢复为修复前的内容。{source.inferred ? '（修复来源按诊断记录推断。）' : ''}</p>
      <Button variant="secondary" disabled={rollingBack || anyRunning} onClick={() => void undoRepair()}>{rollingBack ? '撤销中…' : '撤销这次修复'}</Button>
      {rollbackError && <Alert tone="red">{rollbackError}</Alert>}
    </Alert>}
    {rollback && <Alert tone="green" title="已撤销本次修复">
      <p>已以修复前的说明与能力生成新的智能体版本（第 {rollback.agentRevision} 版）和测试入口{rollback.reused ? '（沿用已有版本）' : ''}；{rollback.restoredCaseIndexes.length} 条被改写的用例已恢复为原话（改写记录保留）。</p>
      {(undone?.restored ?? autoUndo?.restored ?? 0) > 0 && <p>业务草稿已恢复为修复前的内容；修复期间冻结和发布的新业务版本仍保留，但智能体已不再使用。</p>}
      {rollback.leftUnreverted.some(item => item.kind === 'capability_added') && <p>智能体已改回使用修复前的 {rollback.leftUnreverted.filter(item => item.kind === 'capability_removed').length} 个能力；修复期间新发布的 {rollback.leftUnreverted.filter(item => item.kind === 'capability_added').length} 个能力仍保持发布，但智能体不再使用。</p>}
      <p>本页已切换到恢复后的版本，可以直接重新运行自动测试。</p>
    </Alert>}
    {active && viewing !== undefined && active.results.some(item => item.caseIndex === viewing) && <EvaluationCaseConversation client={client} runId={active.run.id} caseIndex={viewing} utterance={active.run.cases[viewing].utterance} result={active.results.find(item => item.caseIndex === viewing)!} onClose={() => setViewing(undefined)} onChanged={() => { agentTestSignal.notify(version.id); void open(active.run.id); }} />}
    {active && <div ref={resultsRef}>
      <p><strong>正在查看：{formatTime(active.run.createdAt)}</strong></p>
      <h4>{active.state === 'completed' ? '测试结果' : '测试进行中：已完成 ' + (active.summary.total - active.summary.pending) + ' / ' + active.summary.total}</h4>
      <p>总体通过率 {passRate(active.summary)}%（通过 {active.summary.passed}{(active.summary.passedAfterFollowUp ?? 0) > 0 && '，其中补充后通过 ' + active.summary.passedAfterFollowUp}{(active.summary.manualPassed ?? 0) > 0 && '，人工通过 ' + active.summary.manualPassed}，未通过 {active.summary.failed}，出错 {active.summary.error}，等待 {active.summary.pending}）</p>
      <Table caption="按能力通过率" rows={[...active.summary.byCapability.map(item => ({ key: item.publicationId, name: item.dataQa ? dataQaLabel(dataQaNames.get(item.publicationId) ?? '未知问数模型') : label(item.publicationId), total: item.total, passed: item.passed })), ...(active.summary.negatives.total ? [{ key: 'negatives', name: '反例（不应匹配）', total: active.summary.negatives.total, passed: active.summary.negatives.passed }] : [])]} rowKey={row => row.key} columns={[
        { key: 'name', title: '能力', render: row => row.name },
        { key: 'passed', title: '通过', render: row => row.passed + ' / ' + row.total },
      ]} />
      {hasFailure(active) && <div className="stack">
        <h4>失败归类与一键修复</h4>
        {CLASS_ORDER.map(klass => { const rows = groupFailures(active, repair, entries)[klass]; return rows.length ? <div key={klass}><h5>{CLASS_TEXT[klass]}（{rows.length}）</h5><ul>{rows.map(row => <li key={row.caseIndex}>{active.run.cases[row.caseIndex].utterance}：{repair?.cases.find(item => item.caseIndex === row.caseIndex)?.reason || (row.category === 'passed' ? '' : CATEGORY_TEXT[row.category].reason)}</li>)}</ul></div> : null; })}
        {!environmentOnly(active, entries) && <p>{DISCLOSURE}</p>}
        <Checkbox label={environmentOnly(active, entries) ? '我确认重新准备待办并重跑（每条用例一次调用，产生费用）' : '我确认运行 ' + RETEST_COST(failedIndexes(active).length) + ' 次复测调用、1 次诊断调用和 ' + active.run.cases.length + ' 次整体重跑调用，并接受产生的费用'} checked={repairConfirmed} onChange={event => setRepairConfirmed(event.target.checked)} />
        <Button variant="secondary" disabled={!repairConfirmed || anyRunning} onClick={() => void requestRepair()}>{environmentOnly(active, entries) ? '重新准备并重跑' : repairBusy ? '诊断中…' : '一键修复'}</Button>
        {repairError && <Alert tone="red">{repairError}</Alert>}
        {retestNote && <Alert tone="blue">{retestNote}</Alert>}
        {unstable.length > 0 && <div><h5>{UNSTABLE_NOTE}（{unstable.length}）</h5><ul>{unstable.map(index => <li key={index}>{active.run.cases[index]?.utterance}：{UNSTABLE_NOTE}</li>)}</ul></div>}
        {repair?.state === 'failed' && <Alert tone="red">{diagnosisErrorText(repair.errorCode)}</Alert>}
        {repair?.state === 'completed' && <div className="repair-result">
          {repair.instruction !== null && <div className="grid-2"><div><h5>当前说明</h5><pre aria-label="当前说明">{version.configuration.instruction || '（空）'}</pre></div><div><h5>修复后的说明</h5><pre aria-label="修复后的说明">{repair.instruction}</pre></div></div>}
          {repair.corpusFixes.length > 0 && <ul aria-label="语料改写">{repair.corpusFixes.map(fix => <li key={fix.caseIndex}>{active.run.cases[fix.caseIndex].utterance} → {fix.utterance}（{fix.reason}）</li>)}</ul>}
          {repair.capabilityFixes.length > 0 && <p>将修改 {repair.capabilityFixes.length} 个能力描述。</p>}
          {repair.flowRequest && <p>流程修改请求：{repair.flowRequest}</p>}
          <Button disabled={anyRunning} onClick={() => void applyAndRerun()}>{applying ? '应用中…' : applyResults.some(item => !item.ok) ? '重试应用并重跑' : '应用并重跑'}</Button>
        </div>}
      </div>}
      {resultRows.length > 0 && <Table caption="全部用例结果" rows={resultRows.slice((Math.min(resultPage, Math.ceil(resultRows.length / CASE_PAGE)) - 1) * CASE_PAGE, Math.min(resultPage, Math.ceil(resultRows.length / CASE_PAGE)) * CASE_PAGE)} rowKey={row => String(row.caseIndex)} columns={[
        { key: 'utterance', title: '用户话术', className: 'case-cell case-wide', render: row => active.run.cases[row.caseIndex].utterance },
        { key: 'verdict', title: '判定', className: 'case-cell case-verdict', render: row => <Status value={VERDICT_TEXT[effectiveVerdict(row)]} /> },
        { key: 'expected', title: '预期', className: 'case-cell', render: row => caseLabel(active.run.cases[row.caseIndex]) },
        { key: 'actual', title: '实际', className: 'case-cell case-wide', render: row => row.verdict === 'error' ? evaluationErrorText(row.errorCode) : (row.outcome ? OUTCOME_TEXT[row.outcome] : '—') + (row.preparatoryPublicationIds?.length ? '（先查询进度，再办理）' : '') + ((row.selectedPublicationIds.length || row.selectedDataQaModelIds?.length) ? '：' + selectedTargetText(row, names, dataQaNames) : '') + (followRounds(active, row.caseIndex).length ? '；追问 ' + followRounds(active, row.caseIndex).length + ' 轮：' + followRounds(active, row.caseIndex).map(item => item.text).join(' / ') + ' → ' + (row.followUpSelectedPublicationIds?.length ? '选中 ' + row.followUpSelectedPublicationIds.map(label).join('、') : '仍未调用能力') : row.followUpOutcome ? '；补充后：' + OUTCOME_TEXT[row.followUpOutcome] + (row.followUpSelectedPublicationIds?.length ? '：' + row.followUpSelectedPublicationIds.map(label).join('、') : '') : '') },
        { key: 'reason', title: '原因与建议', className: 'case-cell case-wide', render: row => {
          const failing = ['failed', 'error'].includes(effectiveVerdict(row)) && row.category !== 'passed';
          return failing ? <><div>{CATEGORY_TEXT[row.category as Exclude<typeof row.category, 'passed'>].reason}</div><div className="muted">{CATEGORY_TEXT[row.category as Exclude<typeof row.category, 'passed'>].suggestion}</div></> : '—';
        } },
        { key: 'chat', title: '操作', className: 'case-cell case-sticky', render: row => <Button variant="secondary" onClick={() => setViewing(row.caseIndex)}>查看对话</Button> },
      ]} />}
      {resultRows.length > CASE_PAGE && <Pagination page={Math.min(resultPage, Math.ceil(resultRows.length / CASE_PAGE))} count={resultRows.length} pageSize={CASE_PAGE} onChange={setResultPage} />}
    </div>}
    {previous.length > 0 && <Table caption="历史自动测试" rows={previous} rowKey={row => row.run.id} columns={[
      { key: 'time', title: '时间', render: row => formatTime(row.run.createdAt) },
      { key: 'rate', title: '通过率', render: row => row.state === 'completed' ? passRate(row.summary) + '%' : '进行中 ' + (row.summary.total - row.summary.pending) + ' / ' + row.summary.total },
      { key: 'count', title: '用例数', render: row => row.summary.total },
      { key: 'open', title: '操作', render: row => <Button variant="secondary" onClick={() => void open(row.run.id)}>查看</Button> },
    ]} />}
  </div>;
}
