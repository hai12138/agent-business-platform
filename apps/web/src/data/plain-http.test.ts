import { afterEach, describe, expect, it, vi } from 'vitest';
import { plainHttpInstallation, secretEntryAllowed } from './model-governance';
import { sameOriginHttp } from './oidc';

const page = (protocol: string, secure: boolean, transport?: 'http', origin = 'http://192.168.1.5:8080') => {
  vi.stubGlobal('window', { location: { protocol, origin }, isSecureContext: secure, __ABP_CONFIG__: transport ? { transport } : {} });
};
afterEach(() => { vi.unstubAllGlobals(); });

describe('plain HTTP installation', () => {
  it('allows secret entry over http only when config.js says transport http', () => {
    page('http:', false, 'http');
    expect(plainHttpInstallation()).toBe(true);
    expect(secretEntryAllowed()).toBe(true);
    page('http:', false);
    expect(plainHttpInstallation()).toBe(false);
    expect(secretEntryAllowed()).toBe(false);
  });

  it('keeps the HTTPS rules: a secure https page is allowed, an insecure https page is not', () => {
    page('https:', true, undefined, 'https://ai.example.com');
    expect(secretEntryAllowed()).toBe(true);
    expect(plainHttpInstallation()).toBe(false);
    page('https:', false, undefined, 'https://ai.example.com');
    expect(secretEntryAllowed()).toBe(false);
  });

  it('accepts a login address over http only for the page\'s own origin in http mode', () => {
    const own = new URL('http://192.168.1.5:8080/auth/realms/abp');
    const other = new URL('http://10.0.0.9:8080/auth/realms/abp');
    expect(sameOriginHttp({ allowSameOriginHttp: true }, own, 'http://192.168.1.5:8080')).toBe(true);
    expect(sameOriginHttp({ allowSameOriginHttp: true }, other, 'http://192.168.1.5:8080')).toBe(false);
    expect(sameOriginHttp({ allowSameOriginHttp: false }, own, 'http://192.168.1.5:8080')).toBe(false);
    expect(sameOriginHttp({ allowSameOriginHttp: true }, new URL('https://192.168.1.5:8080/x'), 'http://192.168.1.5:8080')).toBe(false);
  });
});
