import { describe, expect, it } from 'vitest';
import { modelEndpointAllowed } from './model-address';

describe('model endpoint policy (mirror of the server)', () => {
  it('cloud: https only', () => {
    expect(modelEndpointAllowed('https:', 'api.example.com', 'cloud')).toBe(true);
    expect(modelEndpointAllowed('http:', 'api.example.com', 'cloud')).toBe(false);
  });
  it.each(['127.0.0.1', 'localhost', '[::1]', '10.1.2.3', '172.16.0.9', '172.31.255.1', '192.168.1.5', '100.64.0.1', '100.127.255.254', '[fd00::1]', 'model.corp.local'])(
    'local accepts http and https to %s', host => {
      expect(modelEndpointAllowed('http:', host, 'local')).toBe(true);
      expect(modelEndpointAllowed('https:', host, 'local')).toBe(true);
    });
  it.each(['169.254.169.254', '0.0.0.0', '224.0.0.1', '240.0.0.1', '[fe80::1]', '[ff02::1]', '[::]', '8.8.8.8', '172.32.0.1', '100.128.0.1', '11.0.0.1'])(
    'local refuses numeric host %s', host => {
      expect(modelEndpointAllowed('http:', host, 'local')).toBe(false);
    });
  it('refuses other schemes', () => {
    expect(modelEndpointAllowed('ftp:', '10.0.0.1', 'local')).toBe(false);
  });
});
