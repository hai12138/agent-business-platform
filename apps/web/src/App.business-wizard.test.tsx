import { beforeEach, expect, it, vi } from 'vitest';
import type { ReactElement } from 'react';
import { App } from './App';
import { BusinessWizard } from './features/BusinessWizard';
import { BusinessInterview } from './features/BusinessWorkspace';
import { platform } from './data/service';

vi.mock('./data/oidc', async original => ({ ...await original<typeof import('./data/oidc')>(), realAccessEnabled: true }));
vi.mock('./ui/router', async original => ({ ...await original<typeof import('./ui/router')>(), useLocation: () => '/businesses/new' }));
vi.mock('./ui/session', () => ({ usePreviewActorId: () => '' }));
vi.mock('./data/runtime-client', async original => ({ ...await original<typeof import('./data/runtime-client')>(), realRuntimeEnabled: () => true }));

function content() {
  const entry = App().props.children as ReactElement;
  const routes = (entry.type as () => ReactElement)();
  return (routes.props as { children: ReactElement }).children;
}

beforeEach(() => { vi.restoreAllMocks(); });

it('dispatches /businesses/new to the construction wizard in api mode and keeps the interview in mock mode', () => {
  vi.spyOn(platform, 'modeFor').mockReturnValue('api');
  expect(content().type).toBe(BusinessWizard);
  vi.spyOn(platform, 'modeFor').mockReturnValue('mock');
  expect(content().type).toBe(BusinessInterview);
});
