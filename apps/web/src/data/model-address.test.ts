import { describe, expect, it } from 'vitest';
import { guessedLocation, modelEndpointAllowed, modelEndpointShapeAllowed, plaintextRisk, publicLiteralAllowed } from './model-address';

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


describe('page-side address shape (the server decides public or private by resolving)', () => {
  it('accepts https for any host and http for a name or a private literal only', () => {
    expect(modelEndpointShapeAllowed('https:', 'code-cave.nat100.top')).toBe(true);
    expect(modelEndpointShapeAllowed('https:', '203.0.113.5')).toBe(true);
    expect(modelEndpointShapeAllowed('http:', 'host.docker.internal')).toBe(true);
    expect(modelEndpointShapeAllowed('http:', '192.168.1.20')).toBe(true);
    expect(modelEndpointShapeAllowed('http:', '8.8.8.8')).toBe(false);
    expect(modelEndpointShapeAllowed('http:', '127.1')).toBe(false);
    expect(modelEndpointShapeAllowed('https:', '127.1')).toBe(false);
    expect(modelEndpointShapeAllowed('ftp:', 'example.com')).toBe(false);
  });
  it('records a draft location from the address form: http and private literals are local, a public literal is cloud, a name keeps the prior value', () => {
    expect(guessedLocation('http://host.docker.internal:11434/v1', 'cloud')).toBe('local');
    expect(guessedLocation('https://192.168.1.20/v1', 'cloud')).toBe('local');
    expect(guessedLocation('https://203.0.113.5/v1', 'local')).toBe('cloud');
    expect(guessedLocation('https://code-cave.nat100.top/v1', 'cloud')).toBe('cloud');
    expect(guessedLocation('https://code-cave.nat100.top/v1', 'local')).toBe('local');
    expect(guessedLocation('not a url', 'local')).toBe('local');
  });
});
describe('plain http risk (CR-MODEL-PUBLIC-HTTP-20261216)', () => {
  it('classifies the address as typed', () => {
    expect(plaintextRisk('http://203.0.114.98:20090/v1')).toBe('public');
    expect(plaintextRisk('http://models.example.test/v1')).toBe('name');
    for (const endpoint of ['http://192.168.1.20/v1', 'http://127.0.0.1/v1', 'http://169.254.169.254/v1', 'https://203.0.114.98/v1']) expect(plaintextRisk(endpoint)).toBeNull();
  });
  it('a public literal is canonical and globally routable', () => {
    expect(publicLiteralAllowed('203.0.114.98')).toBe(true);
    for (const host of ['10.0.0.1', '100.64.0.1', '172.16.0.1', '192.168.0.1', '169.254.169.254', '0.0.0.0', '224.0.0.1', '203.0.113.5', '198.18.0.1', '127.1', '1.2.3.04']) expect(publicLiteralAllowed(host)).toBe(false);
    expect(modelEndpointShapeAllowed('http:', '203.0.114.98')).toBe(false);
    expect(modelEndpointShapeAllowed('http:', '203.0.114.98', true)).toBe(true);
    expect(modelEndpointShapeAllowed('http:', '169.254.169.254', true)).toBe(false);
  });
});
