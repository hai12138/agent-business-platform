import { processTimeLimitLine, stepTimeLimitLine } from '../data/time-limit-authoring';
import { useEffect, useMemo, useRef, useState, useSyncExternalStore } from 'react';
import type { AnalystResolution, AnalystResource } from '../data/analyst-contract';
import { adaptBusiness, proposalDefinition, realBlueprint } from '../data/business-api';
import type { BusinessBlueprint, CapabilityDeclaration, CapabilityDeclarationV4, Readiness, ResourceKind } from '../data/business-modeling-contract';
import { platform } from '../data/service';
import { access } from '../data/access';
import { adminError } from '../data/admin-display';
import { HttpResponseError, type RecordModel } from '../data/contracts';
import { Alert, Button, Card, Empty, Field, Input, Modal, Select, Skeleton, Status, Table, Textarea } from '../ui/components';
import { Link } from '../ui/router';
import { BlueprintProjection, ExpandableDiagram, useLaneNames } from './BusinessAgentShared';
import { nodeHandlerLabel } from '../data/business-lanes';
import { RuntimeRoleEditor } from './RuntimeRoleEditor';
import { CapabilityAuthoringController } from './business-capability-authoring-controller';
import { canonicalCapabilityValue } from '../data/business-capability-authoring';
import { readinessDetail } from '../data/readiness-text';
import { EGRESS_SECTION_ID } from '../data/business-wizard-egress';
import { EgressSection } from './BusinessWizardEgress';
import { PublishAllCapabilities } from './PublishAllCapabilities';
import { GenerateAgentFromBusiness } from './GenerateAgentFromBusiness';
import { deriveCapabilitySuggestions, capabilityRowSummary } from './business-wizard-capabilities';
import {
  REQUIREMENT_CREATE_LINKS, adoptAllPlan, completionGroups, completionTarget, pendingBlockerText,
  displayResourceVersion, requirementRows, runAdoptAll, summarizeBlueprintChange, type ChangeSection, type RequirementRow,
} from '../data/business-wizard';
import type { WizardStepId } from '../data/business-wizard';
import type { useAnalystInterview } from './useAnalystInterview';
import type { useInterviewActions } from './BusinessWorkspace';
import type { Blueprint } from '../data/business-workspace';

export interface WizardContext {
  interview: ReturnType<typeof useAnalystInterview>;
  draft: RecordModel;
  definition: BusinessBlueprint;
  blueprint: Blueprint | undefined;
  roles: RecordModel[];
  capabilities: RecordModel[];
  readOnly: boolean;
  ui: ReturnType<typeof useInterviewActions>;
  readiness: Readiness | undefined;
  readinessError: string;
  refreshReadiness: () => void;
  goStep: (step: WizardStepId) => void;
  /** A frozen test version of exactly this draft revision, if one already exists. */
  frozenVersion?: import('../data/business-modeling-contract').BusinessVersion;
  input: string;
  setInput: (value: string) => void;
}

const STATE_LABELS: Record<string, string> = {
  Confirmed: '已确认', Ready: '已就绪', NeedsConfirmation: '待确认',
  MissingDependency: '缺少依赖', Conflict: '冲突', NotApplicable: '不适用',
};
const stateLabel = (state: string) => STATE_LABELS[state] ?? state;

function errorText(reason: unknown) { return adminError(reason instanceof Error ? reason.message : String(reason)); }

/** Readable label for a readiness fact key, resolved against the current blueprint. */
/** What a step asks the handler to fill: the task's editable fields; before a runtime definition exists, the fields named for the step. */
export function stepFillNames(definition: BusinessBlueprint, nodeId: string, fieldName: (id: string) => string): string[] {
  const task = definition.runtime_definition?.human_tasks.find(item => item.node_id === nodeId);
  if (task?.editable_field_ids?.length) return task.editable_field_ids.map(fieldName);
  return definition.ui_fields.filter(uiField => !uiField.restricted && uiField.node_ids?.includes(nodeId)).map(uiField => fieldName(uiField.field_id));
}

export function completionFactLabel(key: string, definition: BusinessBlueprint, ready = false): string {
  const requirement = key.match(/^requirement\/(.+)$/);
  if (requirement) {
    const need = definition.requirements.find(item => item.id === requirement[1]);
    return '资源需求 · ' + (need ? need.description.slice(0, 60) : requirement[1].slice(0, 8));
  }
  const nodeRole = key.match(/^node\/(.+)\/role$/);
  if (nodeRole) {
    const node = definition.workflow?.nodes.find(item => item.id === nodeRole[1]);
    return '节点「' + (node?.name ?? nodeRole[1].slice(0, 8)) + '」处理角色';
  }
  const nodeKnowledge = key.match(/^node\/(.+)\/knowledge\/(.+)$/);
  if (nodeKnowledge) {
    const node = definition.workflow?.nodes.find(item => item.id === nodeKnowledge[1]);
    return '节点「' + (node?.name ?? nodeKnowledge[1].slice(0, 8)) + '」资料';
  }
  const nodeCapability = key.match(/^node\/(.+)\/capability$/);
  if (nodeCapability) {
    const node = definition.workflow?.nodes.find(item => item.id === nodeCapability[1]);
    return '节点「' + (node?.name ?? nodeCapability[1].slice(0, 8)) + '」企业能力';
  }
  const field = key.match(/^field\/(.+)\/(.+)$/);
  if (field) {
    const item = definition.fields.find(entry => entry.id === field[1]);
    return '字段「' + (item?.name ?? field[1].slice(0, 8)) + '」' + (field[2] === 'egress' ? (ready ? '外发规则已指定' : '外发规则未指定') : field[2]);
  }
  const known: Record<string, string> = {
    workflow: '流程完整性', 'workflow/executable': '流程可执行', data_schema: '数据字段',
    status_model: '业务状态', production_evidence: '运行证据',
  };
  return known[key] ?? key;
}

const CHANGE_KIND_LABEL: Record<ChangeSection['items'][number]['kind'], string> = { added: '新增', changed: '调整', removed: '移除' };

/* ---------------------------------- step 2 · 确认流程 ---------------------------------- */

export function ProcessStep({ ctx }: { ctx: WizardContext }) {
  const { interview, draft, definition, blueprint, roles, capabilities, readOnly, ui, goStep, setInput } = ctx;
  const proposal = interview.proposal?.status === 'pending' ? interview.proposal : undefined;
  const [rejectOpen, setRejectOpen] = useState(false);
  const [rejectReason, setRejectReason] = useState('');
  const laneNames = useLaneNames(blueprint);

  const before = useMemo(() => { try { return realBlueprint(draft); } catch { return undefined; } }, [draft]);
  const sections = useMemo<ChangeSection[]>(() => {
    if (!before || !proposal?.proposed) return [];
    try { return summarizeBlueprintChange(before, proposal.proposed); } catch { return []; }
  }, [before, proposal]);
  const staleBase = !!proposal && proposal.base_revision !== draft.revision;
  const stepRows = (definition.workflow?.nodes ?? []).filter(node => node.kind !== 'start' && node.kind !== 'end');
  const processLimit = processTimeLimitLine(definition);
  const fieldName = (id: string) => definition.fields.find(field => field.id === id)?.name ?? id.slice(0, 8);
  const roleNameOf = (resourceId: string) => interview.roles.find(role => role.id === resourceId)?.name
    ?? roles.find(role => role.id === resourceId)?.name ?? resourceId.slice(0, 8);

  const accept = () => void ui.run(() => interview.decide(true));
  const reject = () => {
    const reason = rejectReason.trim();
    void ui.run(async () => {
      const ok = await interview.decide(false);
      if (ok && reason) setInput(reason);
      return ok;
    }).then(ok => { if (ok) { setRejectOpen(false); setRejectReason(''); goStep('describe'); } });
  };

  return <div className="business-wizard-process">
    <div className="business-wizard-grid">
      <Card title="流程图" className="business-wizard-graph">
        {blueprint && blueprint.nodes.length
          ? <ExpandableDiagram title="流程图"><BlueprintProjection blueprint={blueprint} roles={roles} capabilities={capabilities} xml={typeof draft.fields.bpmn_xml === 'string' ? draft.fields.bpmn_xml : undefined} view="roles" names={laneNames} /></ExpandableDiagram>
          : <Empty title="尚无流程" description="先在第 1 步描述业务并确认变更。" />}
      </Card>
      <Card title="流程步骤" className="business-wizard-steps-card">
        {processLimit && <p className="muted">{processLimit}</p>}
        {stepRows.length
          ? <ol className="business-wizard-step-list">
            {stepRows.map(node => {
              const roleNeed = definition.requirements.find(item => item.kind === 'business_role' && item.source_node_id === node.id);
              const binding = roleNeed && definition.bindings.find(item => item.requirement_id === roleNeed.id);
              const fills = stepFillNames(definition, node.id, fieldName);
              const confined = definition.ui_fields.filter(uiField => uiField.restricted && uiField.node_ids?.includes(node.id)).map(uiField => fieldName(uiField.field_id));
              return <li key={node.id}>
                <strong>{node.name}</strong>
                <span className="muted">处理人：{(blueprint && (() => { const item = blueprint.nodes.find(value => value.id === node.id); return item ? nodeHandlerLabel(item, roleNameOf, laneNames) : undefined; })()) ?? (binding ? roleNameOf(binding.reference.resource_id) : node.role_need?.trim() || '待确认')}</span>
                <span className="muted">需要填写：{fills.length ? fills.join('、') : '—'}</span>
                <span className="muted">可查看：前面步骤填写的内容（自动）{confined.length ? '；仅限本步骤：' + confined.join('、') : ''}</span>
                {stepTimeLimitLine(definition, node.id) && <span className="muted">{stepTimeLimitLine(definition, node.id)}</span>}
                {!!node.knowledge_needs?.length && <span className="muted">参考资料：{node.knowledge_needs.join('、')}</span>}
              </li>;
            })}
          </ol>
          : <Empty title="尚无流程步骤" description="接受变更建议后这里会列出处理步骤。" />}
      </Card>
    </div>
    <Card title="本次变更">
      {!proposal && <p className="muted">当前没有待确认的变更。流程已是最新草稿，可前往下一步。</p>}
      {proposal && <>
        {proposal.interview.statement && <p className="business-wizard-statement">{proposal.interview.statement}</p>}
        {staleBase && <Alert tone="amber">草稿在本次变更生成后已有更新（当前修订 {draft.revision}，变更基于修订 {proposal.base_revision}）；确认前请先回到第 1 步重新读取最新状态。</Alert>}
        {sections.length
          ? sections.map(section => <div className="business-wizard-change" key={section.section}>
            <h4>{section.title}</h4>
            <ul>{section.items.map((item, index) => <li key={index}><Status value={CHANGE_KIND_LABEL[item.kind]} /> {item.text}</li>)}</ul>
          </div>)
          : <p className="muted">未检测到结构化差异；变更内容见上方说明。</p>}
        {!readOnly && <div className="actions spaced">
          <Button disabled={staleBase || !!interview.busy} busy={interview.busy} onClick={accept}>接受本次变更</Button>
          <Button variant="secondary" disabled={!!interview.busy} onClick={() => { if (ui.current()) setRejectOpen(true); }}>退回修改</Button>
        </div>}
        {readOnly && <p className="muted">此分析由其他人员创建，仅可查看。</p>}
      </>}
    </Card>
    {rejectOpen && <Modal open={rejectOpen} title="退回本次变更" onClose={() => { if (ui.current()) setRejectOpen(false); }} footer={<><Button variant="secondary" onClick={() => setRejectOpen(false)}>取消</Button><Button variant="secondary" busy={interview.busy} onClick={reject}>确认退回</Button></>}>
      <p>变更不会写入草稿。退回原因会填入第 1 步的补充说明框，你可以修改后重新发送。</p>
      <Field label="退回原因（可选）"><Textarea value={rejectReason} onChange={event => setRejectReason(event.target.value)} placeholder="例如：步骤 3 不应由财务审批，请调整流程…" /></Field>
      {interview.error && <Alert tone="red">{interview.error}</Alert>}
    </Modal>}
  </div>;
}

/* ---------------------------------- step 3 · 处理人和资源 ---------------------------------- */

interface ResolutionState { resolution?: AnalystResolution; error: string; loading: boolean }

/** Handlers are people, departments or department leaders (Stage B5); edited with the node handler editor. */
function HandlersSection({ ctx }: { ctx: WizardContext }) {
  const { interview, draft, blueprint, roles, readOnly, refreshReadiness } = ctx;
  const [editing, setEditing] = useState('');
  const names = useLaneNames(blueprint);
  const humans = (blueprint?.nodes ?? []).filter(node => node.kind === 'human');
  if (!humans.length || draft.source !== 'api') return null;
  const roleName = (id: string) => roles.find(role => role.id === id)?.name;
  const saved = async () => { setEditing(''); try { interview.setDraft(await platform.http.businesses.get(draft.id)); } catch { /* the next read shows the change */ } refreshReadiness(); };
  return <Card title="处理人">
    <p className="muted">每个人工步骤由具体人员、部门（可含下级）或部门负责人处理。</p>
    <Table caption="处理人清单" rows={humans} rowKey={node => node.id} columns={[
      { key: 'step', title: '步骤', render: node => node.name },
      { key: 'handler', title: '处理人', render: node => nodeHandlerLabel(node, roleName, names) ?? '待确认' },
      { key: 'action', title: '操作', render: node => <Button variant="secondary" disabled={readOnly} onClick={() => setEditing(node.id)}>修改处理人</Button> },
    ]} />
    {editing && <RuntimeRoleEditor business={draft} nodeId={editing} onClose={() => setEditing('')} onSaved={() => void saved()} />}
  </Card>;
}

export function ResourcesStep({ ctx }: { ctx: WizardContext }) {
  const { interview, draft, definition, readOnly, readiness, refreshReadiness } = ctx;
  const conversation = interview.conversation;
  const rows = requirementRows(definition, readiness?.facts);
  const kinds = useMemo(() => [...new Set(rows.map(row => row.kind))], [rows]);
  const [resolutions, setResolutions] = useState<Record<string, ResolutionState>>({});
  const [selected, setSelected] = useState<Record<string, string>>({});
  const [results, setResults] = useState<Record<string, { ok?: string; error?: string }>>({});
  const [busyId, setBusyId] = useState('');
  const [adopting, setAdopting] = useState(false);
  const mounted = useRef(true);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);

  const loadKind = async (kind: ResourceKind) => {
    if (!conversation) return;
    setResolutions(prev => ({ ...prev, [kind]: { ...prev[kind], loading: true, error: '' } }));
    try {
      const resolution = await interview.analyst.resources(conversation, kind);
      if (mounted.current) setResolutions(prev => ({ ...prev, [kind]: { resolution, error: '', loading: false } }));
    } catch (reason) {
      if (mounted.current) setResolutions(prev => ({ ...prev, [kind]: { error: errorText(reason), loading: false } }));
    }
  };
  const kindsKey = kinds.join(',');
  useEffect(() => { kinds.forEach(kind => void loadKind(kind)); }, [kindsKey, conversation?.id, draft.revision]);

  const nameOf = (row: RequirementRow): string => {
    if (row.boundResourceId) {
      const role = interview.roles.find(item => item.id === row.boundResourceId);
      if (role) return role.name;
      const resolution = resolutions[row.kind]?.resolution;
      const hit = resolution?.candidates.find(item => item.id === row.boundResourceId) ?? (resolution?.resource?.id === row.boundResourceId ? resolution.resource : undefined);
      return hit?.name ?? row.boundResourceId.slice(0, 8) + '…';
    }
    return '';
  };

  const adoptResource = (row: RequirementRow): AnalystResource | undefined => {
    const state = resolutions[row.kind];
    if (!state?.resolution || row.bound || !row.confirmed) return undefined;
    if (state.resolution.state === 'candidate' || state.resolution.state === 'existing_resource' || state.resolution.state === 'binding_proposal' || state.resolution.state === 'confirmed_binding') {
      return state.resolution.resource ?? state.resolution.candidates[0];
    }
    if (state.resolution.state === 'ambiguous_candidate') {
      const pick = selected[row.id];
      return state.resolution.candidates.find(item => item.id === pick);
    }
    return undefined;
  };

  const doBind = async (row: RequirementRow, resource: AnalystResource): Promise<boolean> => {
    if (!conversation || readOnly) return false;
    setBusyId(row.id); setResults(prev => ({ ...prev, [row.id]: {} }));
    try {
      const saved = adaptBusiness(await interview.analyst.bind(conversation, draft.revision, row.id, resource));
      interview.setDraft(saved);
      if (mounted.current) setResults(prev => ({ ...prev, [row.id]: { ok: resource.name } }));
      refreshReadiness();
      return true;
    } catch (reason) {
      const message = errorText(reason);
      if (mounted.current) setResults(prev => ({ ...prev, [row.id]: { error: message } }));
      if (/409|conflict|revision/i.test(message)) {
        try { const fresh = await platform.get('businesses', draft.id); interview.setDraft(fresh); refreshReadiness(); } catch { /* draft reload is best-effort */ }
      }
      return false;
    } finally { if (mounted.current) setBusyId(''); }
  };

  const adoptAll = async () => {
    if (!conversation || readOnly || adopting) return;
    setAdopting(true);
    try {
      const plan = adoptAllPlan(rows, resolutions);
      await runAdoptAll(plan, {
        bind: async (item, revision) => {
          const saved = adaptBusiness(await interview.analyst.bind(conversation, revision, item.row.id, item.resource as AnalystResource));
          interview.setDraft(saved);
          if (mounted.current) setResults(prev => ({ ...prev, [item.row.id]: { ok: item.resource.name ?? item.resource.id } }));
          return saved;
        },
        revisionOf: saved => saved.revision,
        initialRevision: draft.revision,
        resourceName: resource => resource.name ?? resource.id,
        formatError: errorText,
        onResult: (id, result) => { if (mounted.current) setResults(prev => ({ ...prev, [id]: result })); },
        reloadDraft: async () => { const fresh = await platform.get('businesses', draft.id); interview.setDraft(fresh); },
      });
      refreshReadiness();
    } finally { if (mounted.current) setAdopting(false); }
  };

  const adoptableCount = adoptAllPlan(rows, resolutions).length;

  if (!rows.length) return <div className="stack"><HandlersSection ctx={ctx} /><Card title="资源"><Empty title="暂无资源需求" description="流程确认后，资料与能力需求会列在这里。" /></Card><EgressSection ctx={ctx} /></div>;

  return <div className="stack">
    <HandlersSection ctx={ctx} />
    <Card title="资源" actions={<Button variant="secondary" disabled={readOnly || adopting || !conversation || adoptableCount === 0} busy={adopting} onClick={() => void adoptAll()}>全部采用推荐（{adoptableCount}）</Button>}>
      <p className="muted">逐项核对需求并采用推荐资源；缺少的资源可前往对应页面创建，创建后点「重新检查」。</p>
      <Table caption="资源需求清单" rows={rows} rowKey={row => row.id} columns={[
        { key: 'need', title: '需求', render: row => <div><strong>{row.description}</strong><br /><small className="muted">{row.kindLabel}{row.stepName ? ' · ' + row.stepName : ''}{row.mandatory ? ' · 必需' : ' · 可选'}</small></div> },
        { key: 'state', title: '状态', render: row => {
          if (row.bound) return <Status value="已采用" />;
          if (!row.confirmed) return <Status value="待确认" />;
          const state = resolutions[row.kind];
          if (!state || state.loading) return <Status value="检查中" />;
          if (state.error) return <Status value="读取失败" />;
          const resolution = state.resolution!;
          if (resolution.state === 'missing_dependency') return <Status value="缺少" />;
          if (resolution.state === 'ambiguous_candidate') return <Status value="多个候选" />;
          return <Status value="有推荐" />;
        } },
        { key: 'result', title: '采用结果', render: row => {
          const result = results[row.id];
          if (result?.ok) return <span className="muted">已采用 {result.ok}</span>;
          if (result?.error) return <span className="business-wizard-error">{result.error}</span>;
          if (row.bound) return <span className="muted">{nameOf(row)}{row.boundVersion ? ' · ' + displayResourceVersion(row.boundVersion) : ''}</span>;
          return null;
        } },
        { key: 'action', title: '操作', render: row => {
          if (row.bound) return null;
          if (!row.confirmed) return <span className="muted">随变更确认</span>;
          const state = resolutions[row.kind];
          if (!state?.resolution) return state?.error ? <Button variant="secondary" onClick={() => void loadKind(row.kind)}>重新检查</Button> : null;
          const resolution = state.resolution;
          if (resolution.state === 'missing_dependency') {
            const link = REQUIREMENT_CREATE_LINKS[row.kind];
            return <span className="actions">{link && <a className="business-wizard-create" href={link.href} target="_blank" rel="noreferrer">去创建{link.label}</a>}<Button variant="secondary" onClick={() => void loadKind(row.kind)}>重新检查</Button></span>;
          }
          if (resolution.state === 'ambiguous_candidate') {
            return <span className="actions">
              <Select aria-label={row.description + '候选资源'} value={selected[row.id] ?? ''} onChange={event => setSelected(prev => ({ ...prev, [row.id]: event.target.value }))}>
                <option value="">选择资源</option>
                {resolution.candidates.map(item => <option key={item.id} value={item.id}>{item.name} · {displayResourceVersion(item.version)}</option>)}
              </Select>
              <Button variant="secondary" disabled={readOnly || !selected[row.id] || busyId === row.id} busy={busyId === row.id} onClick={() => { const resource = adoptResource(row); if (resource) void doBind(row, resource); }}>采用</Button>
            </span>;
          }
          const resource = adoptResource(row);
          return <Button variant="secondary" disabled={readOnly || !resource || busyId === row.id} busy={busyId === row.id} onClick={() => resource && void doBind(row, resource)}>采用推荐</Button>;
        } },
      ]} />
      {resolutions[kinds[0] ?? '']?.error && <Alert tone="amber">部分资源目录读取失败，可逐项「重新检查」。</Alert>}
    </Card>
    <EgressSection ctx={ctx} />
  </div>;
}

/* ---------------------------------- step 4 · 能力列表 ---------------------------------- */

interface CapabilityRow { key: string; declaration: CapabilityDeclaration | CapabilityDeclarationV4; name: string; version: string; isNew: boolean; removed: boolean }

export function CapabilitiesStep({ ctx }: { ctx: WizardContext }) {
  const { interview, draft, definition, readOnly } = ctx;
  const controller = useMemo(() => draft ? new CapabilityAuthoringController(draft, platform.http.businesses, access) : undefined, [draft]);
  useEffect(() => () => controller?.dispose(), [controller]);
  useEffect(() => { controller?.activate(); void controller?.read(); }, [controller]);
  const state = useSyncExternalStore(controller?.subscribe ?? (() => () => {}), controller?.snapshot ?? (() => undefined), controller?.snapshot ?? (() => undefined)) as ReturnType<CapabilityAuthoringController['snapshot']> | undefined;

  const business = state?.business ?? draft;
  const blueprint = useMemo(() => { try { return realBlueprint(business); } catch { return definition; } }, [business, definition]);
  const savedRevision = state?.saved?.revision;
  useEffect(() => {
    if (state?.saved) interview.setDraft(state.saved);
  }, [savedRevision, business.id]);
  const [rows, setRows] = useState<CapabilityRow[] | undefined>(undefined);
  const [derivation, setDerivation] = useState<ReturnType<typeof deriveCapabilitySuggestions>>();
  const [saveError, setSaveError] = useState('');
  const revision = business.revision;
  useEffect(() => {
    setRows(undefined); setDerivation(undefined); setSaveError('');
  }, [revision, business.id]);
  const currentRows: CapabilityRow[] = rows ?? blueprint.capabilities.map((declaration, index) => ({
    key: declaration.id + ':' + index, declaration, name: declaration.name, version: declaration.version, isNew: false, removed: false,
  }));
  const visibleRows = currentRows.filter(row => !row.removed);
  const pendingProposal = state?.proposal?.status === 'Needs Confirmation' ? state.proposal : undefined;
  const pendingCapabilityProposals = (state?.proposals ?? []).filter(item => item.status === 'Needs Confirmation' && item.id !== pendingProposal?.id);

  const patch = (key: string, update: Partial<CapabilityRow>) => setRows(currentRows.map(row => row.key === key ? { ...row, ...update } : row));
  const applySuggestions = () => {
    if (!derivation?.suggestions.length) return;
    const added = derivation.suggestions.map(item => ({
      key: 'new:' + item.key + ':' + item.declaration.id, declaration: item.declaration,
      name: item.declaration.name, version: item.declaration.version, isNew: true, removed: false,
    }));
    setRows([...currentRows.filter(row => !row.removed), ...added]);
    setDerivation({ ...derivation, suggestions: [] });
  };
  const generate = () => setDerivation(deriveCapabilitySuggestions(blueprint, state?.roles ?? []));

  const validate = (): string => {
    const names = new Set<string>();
    for (const row of visibleRows) {
      const name = row.name.trim(), version = row.version.trim();
      if (!name || name.length > 160) return '「' + (row.name || '未命名') + '」名称不能为空且不超过 160 字';
      if (!version || version.length > 80) return '「' + name + '」版本不能为空且不超过 80 字';
      if (names.has(name)) return '能力名称不能重复：' + name;
      names.add(name);
      const original = blueprint.capabilities.find(item => item.id === row.declaration.id);
      if (original && !row.isNew && original.name !== name && original.version === version) return '「' + name + '」修改名称后须填写新的版本号';
      if ((row.declaration as CapabilityDeclarationV4).authorization_requirement === undefined && (row.declaration as CapabilityDeclaration).authorization === undefined) return '「' + name + '」缺少授权声明';
    }
    return '';
  };

  const save = () => {
    const problem = validate();
    if (problem) { setSaveError(problem); return; }
    setSaveError('');
    const value = visibleRows.map(row => {
      const declaration = { ...row.declaration, name: row.name.trim(), version: row.version.trim() } as CapabilityDeclaration | CapabilityDeclarationV4;
      return declaration;
    });
    const before = new Set(blueprint.capabilities.map(item => item.id));
    const added = visibleRows.filter(row => !before.has(row.declaration.id) || row.isNew).length;
    const removed = blueprint.capabilities.length - visibleRows.filter(row => before.has(row.declaration.id)).length;
    const statement = '调整业务能力声明：共 ' + value.length + ' 项' + (added ? '，新增 ' + added + ' 项' : '') + (removed ? '，移除 ' + removed + ' 项' : '') + '。';
    void controller?.proposeCapabilities(value, statement);
  };

  if (!state) return <Skeleton />;
  return <div className="stack">
    <Card title="能力列表" actions={!readOnly && <Button disabled={!state.rights?.propose || !!state.pending || state.busy} busy={state.busy} onClick={generate}>按流程生成建议</Button>}>
      <p className="muted">业务对外提供的查询与操作。保存后生成变更，确认后才会写入草稿；声明能力不等于授予执行权限。</p>
      {state.message && <Alert tone={state.conflict ? 'red' : 'blue'}>{state.message}</Alert>}
      {saveError && <Alert tone="red">{saveError}</Alert>}
      {!visibleRows.length && <Empty title="尚无能力声明" description="可按流程生成建议，或前往业务设计器手工声明。" action={<Link href={'/businesses/' + draft.id + '/designer'}>打开业务设计器</Link>} />}
      {!!visibleRows.length && <Table caption="业务能力" rows={visibleRows} rowKey={row => row.key} columns={[
        { key: 'name', title: '名称', render: row => <Input aria-label="能力名称" value={row.name} disabled={readOnly || !!state.pending} onChange={event => patch(row.key, { name: event.target.value })} /> },
        { key: 'version', title: '版本', render: row => <Input aria-label="能力版本" value={row.version} disabled={readOnly || !!state.pending} onChange={event => patch(row.key, { version: event.target.value })} /> },
        { key: 'summary', title: '说明', render: row => <span className="muted">{capabilityRowSummary(row.declaration)}</span> },
        { key: 'action', title: '操作', render: row => !readOnly && <Button variant="secondary" disabled={!!state.pending} onClick={() => patch(row.key, { removed: true, name: row.name, version: row.version })}>移除</Button> },
      ]} />}
      {!readOnly && !!visibleRows.length && <div className="actions spaced"><Button disabled={!state.rights?.propose || !!state.pending || !!pendingProposal || state.busy} busy={state.busy} onClick={save}>保存能力变更</Button></div>}
    </Card>

    {derivation && <Card title="按流程生成的建议">
      {derivation.suggestions.length
        ? <><p className="muted">以下建议尚未写入；可逐项移除不需要的建议后再保存。</p><ul className="business-wizard-suggestions">{derivation.suggestions.map(item => <li key={item.key}><strong>{item.declaration.name}</strong><span className="muted">{item.summary} · v{item.declaration.version}</span></li>)}</ul>
          <div className="actions"><Button onClick={applySuggestions}>采用全部建议</Button><Button variant="secondary" onClick={() => setDerivation(undefined)}>放弃</Button></div></>
        : <p className="muted">{derivation.skipped.join('；') || '没有可生成的建议。'}</p>}
      {!!derivation.skipped.length && !!derivation.suggestions.length && <p className="muted">{derivation.skipped.join('；')}</p>}
    </Card>}

    {!!pendingCapabilityProposals.length && <Card title="待确认的能力变更">
      <p className="muted">能力变更与业务流程变更相互独立；确认后才会写入草稿。</p>
      {pendingCapabilityProposals.map(proposal => <div className="business-wizard-proposal" key={proposal.id}>
        <p>{proposal.name} · {proposal.status === 'Needs Confirmation' ? '待确认' : proposal.status}</p>
        <div className="actions">
          <Button variant="secondary" onClick={() => controller?.select(proposal)}>审阅</Button>
        </div>
      </div>)}
    </Card>}

    {pendingProposal && <Card title="审阅能力变更">
      <CapabilityProposalReview record={business} proposal={pendingProposal} controller={controller} state={state} />
    </Card>}
  </div>;
}

function CapabilityProposalReview({ record, proposal, controller, state }: { record: RecordModel; proposal: RecordModel; controller: CapabilityAuthoringController | undefined; state: ReturnType<CapabilityAuthoringController['snapshot']> }) {
  const current = useMemo(() => { try { return realBlueprint(record).capabilities; } catch { return []; } }, [record]);
  const proposed = useMemo(() => {
    try { return proposalDefinition(proposal).proposed.capabilities; } catch { return []; }
  }, [proposal]);
  const currentNames = new Map(current.map(item => [item.id, item.name]));
  const proposedNames = new Map(proposed.map(item => [item.id, item.name]));
  const added = proposed.filter(item => !currentNames.has(item.id));
  const removed = current.filter(item => !proposedNames.has(item.id));
  const renamed = proposed.filter(item => currentNames.has(item.id) && currentNames.get(item.id) !== item.name);
  const changed = proposed.filter(item => currentNames.has(item.id) && currentNames.get(item.id) === item.name && canonicalCapabilityValue(current.find(c => c.id === item.id)) !== canonicalCapabilityValue(item));
  return <div className="stack">
    <p className="muted">{proposal.description || '能力声明变更'}</p>
    {!!added.length && <div><h4>新增</h4><ul>{added.map(item => <li key={item.id}>{item.name}（{capabilityRowSummary(item)}）</li>)}</ul></div>}
    {!!removed.length && <div><h4>移除</h4><ul>{removed.map(item => <li key={item.id}>{item.name}</li>)}</ul></div>}
    {!!renamed.length && <div><h4>改名</h4><ul>{renamed.map(item => <li key={item.id}>{currentNames.get(item.id)} → {item.name}</li>)}</ul></div>}
    {!!changed.length && <div><h4>调整</h4><ul>{changed.map(item => <li key={item.id}>{item.name}（{capabilityRowSummary(item)}）</li>)}</ul></div>}
    {!added.length && !removed.length && !renamed.length && !changed.length && <p className="muted">未检测到能力差异。</p>}
    <div className="actions">
      <Button disabled={!state.rights?.confirm || !!state.pending || state.busy} busy={state.busy} onClick={() => void controller?.finish(true)}>确认写入</Button>
      <Button variant="secondary" disabled={!!state.pending || state.busy} onClick={() => void controller?.finish(false)}>拒绝</Button>
    </div>
  </div>;
}

/* ---------------------------------- step 5 · 完成 ---------------------------------- */

export function CompleteStep({ ctx }: { ctx: WizardContext }) {
  const { interview, draft, definition, readOnly, readiness, readinessError, refreshReadiness, goStep } = ctx;
  const conversation = interview.conversation;
  const [generated, setFrozen] = useState<import('../data/business-modeling-contract').BusinessVersion>();
  const frozen = generated ?? (ctx.frozenVersion?.revision === draft.revision ? ctx.frozenVersion : undefined);
  const [freezeError, setFreezeError] = useState('');
  const [freezing, setFreezing] = useState(false);
  const groups = completionGroups(readiness);
  const blocker = pendingBlockerText(groups);
  const testReady = readiness?.test_ready === true;
  const handleGoTo = (key: string) => {
    goStep(completionTarget(key));
    if (/^field\/.+\/egress$/.test(key) && typeof document !== 'undefined') {
      setTimeout(() => document.getElementById(EGRESS_SECTION_ID)?.scrollIntoView?.({ behavior: 'smooth', block: 'start' }), 60);
    }
  };

  const freeze = async () => {
    if (!conversation || readOnly || freezing || !testReady) return;
    setFreezing(true); setFreezeError('');
    try {
      const [freshConversation, freshDraft] = await Promise.all([interview.analyst.get(conversation.id), platform.get('businesses', draft.id)]);
      if (freshDraft.revision !== draft.revision) interview.setDraft(freshDraft);
      const version = await interview.analyst.freeze(freshConversation, freshDraft.revision);
      setFrozen(version);
    } catch (reason) {
      if (reason instanceof HttpResponseError && reason.status === 409) {
        try { interview.setDraft(await platform.get('businesses', draft.id)); } catch { /* best-effort reload */ }
        setFreezeError('业务内容刚刚有更新，已重新读取最新内容；请核对就绪检查后再次点击“生成测试版本”。');
      } else setFreezeError(errorText(reason));
      refreshReadiness();
    } finally { setFreezing(false); }
  };

  if (frozen) return <Card title="测试版本已生成">
    <div className="stack">
      <Alert tone="blue" title="版本已固定">业务定义已生成不可变测试版本，可用于智能体装配与测试。</Alert>
      <p className="muted">版本 {frozen.id} · 修订 {frozen.revision} · 完整性 {String(frozen.integrity_hash ?? '').slice(0, 16)}…</p>
      <PublishAllCapabilities businessId={draft.id} versionId={frozen.id} />
      <GenerateAgentFromBusiness businessId={draft.id} />
      <div className="actions">
        <Link href={'/businesses/' + draft.id + '/capabilities'}>查看已发布业务能力</Link>
        <Link href={'/testing/businesses/' + draft.id}>业务测试</Link>
        <Link href={'/businesses/' + draft.id}>返回业务详情</Link>
      </div>
    </div>
  </Card>;

  return <div className="stack">
    <Card title="完成检查">
      {readinessError && <Alert tone="red">{readinessError}</Alert>}
      {!readiness && !readinessError && <p className="muted">正在读取就绪状态…</p>}
      {readiness && <>
        <p className={blocker ? 'business-wizard-blocker' : 'muted'}>{blocker || '所有必需检查已通过，可以生成测试版本。'}</p>
        {groups.filter(group => group.facts.length).map(group => <div className="business-wizard-group" key={group.id}>
          <h4>{group.label}{group.pending ? '（' + group.pending + ' 项待处理）' : ''}</h4>
          <ul>{group.facts.map(fact => <li key={fact.key}>
            <span>{completionFactLabel(fact.key, definition, fact.state === 'Confirmed')}</span>
            <Status value={stateLabel(fact.state)} />
            <span className="muted" title={readinessDetail(fact.key, fact.detail).title}>{readinessDetail(fact.key, fact.detail).text}</span>
            {fact.mandatory && pendingBlockerStates.has(fact.state) && <Button variant="secondary" onClick={() => handleGoTo(fact.key)}>前往处理</Button>}
          </li>)}</ul>
        </div>)}
      </>}
    </Card>
    <Card title="生成测试版本">
      <p className="muted">测试版本会固定当前业务定义与依赖，用于后续装配与测试；生产发布仍需单独审批。</p>
      {!readOnly && <Button disabled={!testReady || freezing} busy={freezing} onClick={() => void freeze()}>生成测试版本</Button>}
      {readOnly && <p className="muted">此分析由其他人员创建，仅可查看。</p>}
      {freezeError && <Alert tone="red">{freezeError}</Alert>}
    </Card>
  </div>;
}

const pendingBlockerStates = new Set(['NeedsConfirmation', 'MissingDependency', 'Conflict']);
