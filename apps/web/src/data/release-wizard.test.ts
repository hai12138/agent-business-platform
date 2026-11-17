import { describe, expect, it } from 'vitest';
import type { Candidate, Channel, Deployment, TestVersion } from './release-center';
import { channelName, deriveWizard, type WizardInput } from './release-wizard';

const AGENT = 'agent-1', CFG = 'cfg-1', U1 = 'user-1', U2 = 'user-2';
const test = { state: 'enabled', configuration: { id: CFG, revision: 2, policy: { test_audience_user_ids: [U1, U2] } }, availability: { revision: 3, enabled: true }, version: { agent_id: AGENT } } as unknown as TestVersion;
const candidate = { id: 'cand-1', captured_at: '2026-11-17T01:00:00Z', source: { version: { agent_id: AGENT }, configuration: { id: CFG, revision: 2, policy: { test_audience_user_ids: [U1, U2] } }, availability: { revision: 3, enabled: true } } } as unknown as Candidate;
const deployment = (state: 'active' | 'paused' | 'disabled' = 'active') => ({ id: 'dep-1', candidate_id: 'cand-1', agent_id: AGENT, environment: 'TEST', state, revision: 1, created_at: '2026-11-17T02:00:00Z' }) as unknown as Deployment;
const channel = (kind: 'web' | 'h5', over: Partial<Channel> = {}) => ({ id: 'ch-' + kind, agent_id: AGENT, environment: 'TEST', revision: 1, configuration: { name: 'x', settings: { kind }, audience_user_ids: [U1, U2], callback_url: null }, enabled: false, deployment_id: null, verification_checks: [], verified_configuration_hash: null, changed_at: '2026-11-17T03:00:00Z', ...over }) as unknown as Channel;
const done = (kind: 'web' | 'h5') => channel(kind, { enabled: true, deployment_id: 'dep-1', verified_configuration_hash: 'h', verification_checks: [{ code: 'channel_adapter', passed: true, source_id: null, source_hash: null }] });
const base: WizardInput = { agentId: AGENT, agentName: '测试业务', test, candidates: [], deployments: [], channels: [] };
const states = (input: WizardInput) => deriveWizard(input).steps.map(step => step.state);

describe('release wizard steps from backend records', () => {
  it('waits for an enabled test environment before preparing a candidate', () => {
    const blocked = deriveWizard({ ...base, test: { ...test, state: 'disabled' } as TestVersion });
    expect(blocked.steps[0].state).toBe('unavailable');
    expect(blocked.next).toBeNull();
    const ready = deriveWizard(base);
    expect(ready.steps[0].state).toBe('next');
    expect(ready.next).toEqual({ kind: 'capture', fields: { configuration_id: CFG, expected_configuration_revision: 2, expected_availability_revision: 3, environment: 'TEST' } });
  });
  it('moves candidate, preflight and promote in order', () => {
    expect(deriveWizard({ ...base, candidates: [candidate] }).next).toEqual({ kind: 'preflight', candidateId: 'cand-1' });
    const preflighted = deriveWizard({ ...base, candidates: [candidate], preflightId: 'pf-1' });
    expect(preflighted.next).toEqual({ kind: 'promote', candidateId: 'cand-1' });
    expect(preflighted.steps.slice(0, 3).map(step => step.state)).toEqual(['done', 'done', 'next']);
  });
  it('ignores a candidate captured for another configuration revision', () => {
    const stale = { ...candidate, source: { ...candidate.source, configuration: { ...candidate.source.configuration, revision: 1 } } } as Candidate;
    expect(deriveWizard({ ...base, candidates: [stale] }).next?.kind).toBe('capture');
  });
  it('creates both channels with the default name and the test audience once published', () => {
    const state = deriveWizard({ ...base, candidates: [candidate], deployments: [deployment()] });
    expect(state.published).toBe(true);
    expect(state.next).toEqual({ kind: 'channel_create', channel: 'web', config: { name: channelName('测试业务', 'web'), settings: { kind: 'web' }, audience_user_ids: [U1, U2], callback_url: null } });
    expect(channelName('测试业务', 'h5')).toBe('测试业务 H5');
    expect(states({ ...base, candidates: [candidate], deployments: [deployment()] })).toEqual(['done', 'done', 'done', 'next', 'next', 'waiting', 'unavailable']);
  });
  it('verifies, binds and enables an existing channel, then resumes the other one', () => {
    const at = (web: Channel, h5?: Channel) => deriveWizard({ ...base, candidates: [candidate], deployments: [deployment()], channels: h5 ? [web, h5] : [web] }).next;
    expect(at(channel('web'))?.kind).toBe('channel_verify');
    const verified = channel('web', { verified_configuration_hash: 'h', verification_checks: [{ code: 'channel_adapter', passed: true, source_id: null, source_hash: null }] });
    expect(at(verified)?.kind).toBe('channel_bind');
    expect(at({ ...verified, deployment_id: 'dep-1' } as Channel)).toMatchObject({ kind: 'channel_update', enabled: true });
    expect(at(done('web'))).toMatchObject({ kind: 'channel_create', channel: 'h5' });
  });
  it('updates an existing channel whose audience differs and which is bound elsewhere', () => {
    const stale = channel('web', { deployment_id: 'old-dep', configuration: { name: 'x', settings: { kind: 'web' }, audience_user_ids: [U1], callback_url: null } });
    expect(deriveWizard({ ...base, candidates: [candidate], deployments: [deployment()], channels: [stale] }).next).toMatchObject({ kind: 'channel_update', channelId: 'ch-web', enabled: false, config: { audience_user_ids: [U1, U2] } });
  });
  it('finishes with the address step and keeps the production step unavailable; reloading gives the same state', () => {
    const input = { ...base, candidates: [candidate], deployments: [deployment()], channels: [done('web'), done('h5')] };
    const state = deriveWizard(input);
    expect(state.next).toBeNull();
    expect(state.steps.map(step => step.state)).toEqual(['done', 'done', 'done', 'done', 'done', 'done', 'unavailable']);
    expect(deriveWizard(JSON.parse(JSON.stringify(input)))).toEqual(state);
  });
  it('treats a paused deployment as published and a disabled one as not', () => {
    expect(deriveWizard({ ...base, candidates: [candidate], deployments: [deployment('paused')] }).published).toBe(true);
    expect(deriveWizard({ ...base, candidates: [candidate], deployments: [deployment('disabled')] }).published).toBe(false);
  });
});
