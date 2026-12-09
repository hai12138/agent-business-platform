import { describe, expect, it } from 'vitest';
import { runtimeConfig } from './oidc';

describe('runtime OIDC config', () => {
  it('prefers window.__ABP_CONFIG__ and falls back to the build-time values', () => {
    const env = { VITE_OIDC_ISSUER: 'https://build/issuer', VITE_OIDC_CLIENT_ID: 'build-client' };
    expect(runtimeConfig({ issuer: 'https://run/issuer', clientId: 'run-client' }, env)).toEqual({ issuer: 'https://run/issuer', clientId: 'run-client' });
    expect(runtimeConfig(undefined, env)).toEqual({ issuer: 'https://build/issuer', clientId: 'build-client' });
    expect(runtimeConfig({ issuer: '' }, env)).toEqual({ issuer: 'https://build/issuer', clientId: 'build-client' });
  });
});
