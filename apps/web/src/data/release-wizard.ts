import type { Candidate, Channel, ChannelConfig, ChannelKind, Deployment, TestVersion } from './release-center';

export type WizardKind = Extract<ChannelKind, 'web' | 'h5' | 'wechat'>;
const ALL_KINDS: readonly WizardKind[] = ['web', 'h5', 'wechat'];
export const kindText: Record<WizardKind, string> = { web: '网页端', h5: '移动网页端', wechat: '微信' };
/** The channels the configuration's entry policy declares (web and H5 when it does not say). */
export const wizardKinds = (test?: TestVersion): readonly WizardKind[] => {
  const declared = (test?.configuration.policy as { channels?: readonly string[] } | undefined)?.channels;
  const kinds = ALL_KINDS.filter(kind => declared?.includes(kind));
  return declared ? kinds : ['web', 'h5'];
};
export type StepState = 'done' | 'next' | 'waiting' | 'unavailable';
export interface WizardStep { id: string; label: string; state: StepState; detail: string }

export type WizardAction =
  | { kind: 'capture'; fields: { configuration_id: string; expected_configuration_revision: number; expected_availability_revision: number; environment: 'TEST' } }
  | { kind: 'preflight'; candidateId: string }
  | { kind: 'promote'; candidateId: string }
  | { kind: 'channel_create'; channel: WizardKind; config: ChannelConfig }
  | { kind: 'channel_update'; channel: WizardKind; channelId: string; revision: number; config: ChannelConfig; enabled: boolean }
  | { kind: 'channel_verify'; channel: WizardKind; channelId: string; revision: number }
  | { kind: 'channel_bind'; channel: WizardKind; channelId: string; revision: number; deployment: Deployment };

export interface WizardInput {
  agentId: string; agentName: string; test?: TestVersion; candidates: readonly Candidate[]; deployments: readonly Deployment[]; channels: readonly Channel[];
  preflightId?: string;
}
export interface WizardState { candidate?: Candidate; deployment?: Deployment; channels: Partial<Record<WizardKind, Channel>>; audience: string[]; steps: WizardStep[]; next: WizardAction | null; published: boolean; kinds: readonly WizardKind[] }

const newest = <T,>(rows: readonly T[], at: (row: T) => string) => [...rows].sort((a, b) => at(b).localeCompare(at(a)))[0];
export const channelName = (agentName: string, kind: WizardKind) => agentName + ' ' + kindText[kind];
export const sameSet = (a: readonly string[], b: readonly string[]) => a.length === b.length && a.every(item => b.includes(item));
export const channelVerified = (channel: Channel) => channel.verified_configuration_hash !== null && channel.verification_checks.length > 0 && channel.verification_checks.every(check => check.passed);

/** Derives every step from backend records, so a reloaded wizard resumes where the records stop. */
export function deriveWizard(input: WizardInput): WizardState {
  const test = input.test;
  const current = (candidate: Candidate) => !!test && candidate.source.configuration.id === test.configuration.id && candidate.source.configuration.revision === test.configuration.revision
    && candidate.source.availability?.revision === test.availability?.revision;
  const candidate = newest(input.candidates.filter(item => item.source.version.agent_id === input.agentId && current(item)), item => item.captured_at);
  const live = input.deployments.filter(item => item.agent_id === input.agentId && item.environment === 'TEST' && item.state !== 'disabled');
  // steps 1-3 concern this configuration's candidate only; an older version's deployment never counts
  const deployment = newest(candidate ? live.filter(item => item.candidate_id === candidate.id) : [], item => item.created_at);
  const kinds = wizardKinds(test);
  const audience = [...(candidate?.source.configuration.policy.test_audience_user_ids ?? test?.configuration.policy.test_audience_user_ids ?? [])];
  const channels: Partial<Record<WizardKind, Channel>> = {};
  for (const kind of kinds) channels[kind] = newest(input.channels.filter(item => item.agent_id === input.agentId && item.environment === 'TEST' && item.configuration.settings.kind === kind), item => item.changed_at);
  const steps: WizardStep[] = [];
  let next: WizardAction | null = null;
  const offer = (action: WizardAction) => { if (!next) next = action; };

  const captured = !!candidate;
  steps.push({ id: 'candidate', label: '① 准备候选', state: captured ? 'done' : test?.state === 'enabled' ? 'next' : 'unavailable', detail: captured ? '已为当前测试配置准备候选' : test?.state === 'enabled' ? '用当前已启用的测试环境准备发布候选' : '测试环境尚未启用，请先完成发布前检查' });
  if (!captured && test?.state === 'enabled' && test.availability) offer({ kind: 'capture', fields: { configuration_id: test.configuration.id, expected_configuration_revision: test.configuration.revision, expected_availability_revision: test.availability.revision, environment: 'TEST' } });

  const published = !!deployment;
  steps.push({ id: 'preflight', label: '② 发布预检', state: published ? 'done' : input.preflightId ? 'done' : candidate ? 'next' : 'waiting', detail: published ? '预检已通过并已发布' : input.preflightId ? '预检已完成，可以发布' : '逐项检查版本内容、测试启用、能力执行证据与自动测试通过率' });
  if (!published && candidate && !input.preflightId) offer({ kind: 'preflight', candidateId: candidate.id });
  steps.push({ id: 'promote', label: '③ 发布', state: published ? 'done' : candidate && input.preflightId ? 'next' : 'waiting', detail: published ? '已发布到测试环境（' + (deployment.state === 'active' ? '运行中' : '已暂停') + '）' : '发布后得到测试环境部署' });
  if (!published && candidate && input.preflightId) offer({ kind: 'promote', candidateId: candidate.id });

  for (const kind of kinds) {
    const channel = channels[kind];
    const wanted = channelName(input.agentName, kind);
    let state: StepState = 'waiting', detail = '发布后创建';
    if (published && deployment) {
      if (!channel) { state = 'next'; detail = '创建' + kindText[kind] + '渠道，可访问人员与测试入口一致'; offer({ kind: 'channel_create', channel: kind, config: { name: wanted, settings: { kind }, audience_user_ids: [], callback_url: null } }); }
      else if (!channelVerified(channel)) { state = 'next'; detail = '校验渠道配置'; offer({ kind: 'channel_verify', channel: kind, channelId: channel.id, revision: channel.revision }); }
      else if (channel.deployment_id !== deployment.id) { state = 'next'; detail = '绑定到当前部署'; offer({ kind: 'channel_bind', channel: kind, channelId: channel.id, revision: channel.revision, deployment }); }
      else if (!channel.enabled) { state = 'next'; detail = '启用渠道入口'; offer({ kind: 'channel_update', channel: kind, channelId: channel.id, revision: channel.revision, config: channel.configuration, enabled: true }); }
      else { state = 'done'; detail = '渠道已校验、已绑定并已启用'; }
    }
    steps.push({ id: 'channel_' + kind, label: '④ ' + kindText[kind] + '渠道', state, detail });
  }
  const complete = published && kinds.every(kind => channels[kind]?.enabled && channels[kind]?.deployment_id === deployment?.id && !!channels[kind] && channelVerified(channels[kind]!));
  steps.push({ id: 'address', label: '⑤ 访问地址', state: complete ? 'done' : 'waiting', detail: complete ? '可以使用下面的专属地址访问' : '完成渠道后生成' });
  steps.push({ id: 'prod', label: '⑥ 晋升到正式环境', state: 'unavailable', detail: '暂不可用，后续步骤开放' });
  return { candidate, deployment, channels, audience, steps, next, published, kinds };
}

export const actionOperation = (action: WizardAction) => action.kind;
export const actionLabel = (action: WizardAction) => ({ capture: '准备发布候选', preflight: '运行发布预检', promote: '发布到测试环境', channel_create: '创建渠道', channel_update: '更新渠道', channel_verify: '校验渠道', channel_bind: '绑定渠道' })[action.kind];
