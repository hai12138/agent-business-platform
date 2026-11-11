import { beforeEach, expect, it, vi } from 'vitest';
import type { ReactElement } from 'react';
import { App } from './App';
import { BusinessTestingDetail } from './features/BusinessTestingDetail';
import { BusinessTestingOverview } from './features/BusinessTestingOverview';
import { RealAgentRuntimeTest } from './features/RealAgentRuntimeTest';
import { RealRuntimeTest } from './features/RealRuntimeTest';
import { platform } from './data/service';

const h = vi.hoisted(() => ({ location: '/testing' }));
vi.mock('./data/oidc', async original => ({ ...await original<typeof import('./data/oidc')>(), realAccessEnabled: true }));
vi.mock('./ui/router', async original => ({ ...await original<typeof import('./ui/router')>(), useLocation: () => h.location }));
vi.mock('./ui/session', () => ({ usePreviewActorId: () => '' }));
vi.mock('./data/runtime-client', async original => ({ ...await original<typeof import('./data/runtime-client')>(), realRuntimeEnabled: () => true }));

function content(location: string) {
  h.location = location;
  const entry = App().props.children as ReactElement;
  const routes = (entry.type as () => ReactElement)();
  const shell = (routes.props as { children: ReactElement }).children;
  return shell;
}
const inner = (location: string) => content(location);

beforeEach(() => { vi.restoreAllMocks(); });

it('shows the business test overview in api mode and keeps the old page in mock mode', () => {
  vi.spyOn(platform, 'modeFor').mockReturnValue('api');
  expect(inner('/testing').type).toBe(BusinessTestingOverview);
  vi.spyOn(platform, 'modeFor').mockImplementation(name => (name === 'businesses' ? 'mock' : 'api'));
  expect(inner('/testing').type).toBe(RealRuntimeTest);
  vi.spyOn(platform, 'modeFor').mockReturnValue('mock');
  expect(inner('/testing').type).not.toBe(BusinessTestingOverview);
});

it('routes /testing/businesses/:id to the business test page and keeps the workflow playground reachable', () => {
  vi.spyOn(platform, 'modeFor').mockReturnValue('api');
  const detail = inner('/testing/businesses/biz-1');
  expect(detail.type).toBe(BusinessTestingDetail);
  expect((detail.props as { businessId: string }).businessId).toBe('biz-1');
  expect(inner('/testing/workflows').type).toBe(RealRuntimeTest);
});

it('keeps the ?agent=&revision= deep link on the agent runtime test', () => {
  vi.spyOn(platform, 'modeFor').mockReturnValue('api');
  const page = inner('/testing?agent=agent-1&revision=3');
  expect(page.type).toBe(RealAgentRuntimeTest);
  expect((page.props as { agentId: string }).agentId).toBe('agent-1');
});
