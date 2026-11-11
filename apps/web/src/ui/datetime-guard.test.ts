import { describe, expect, it } from 'vitest';

const sources = import.meta.glob(['../features/*.tsx', '../features/*.ts', '../data/*.ts', '../ui/*.tsx'], { query: '?raw', import: 'default', eager: true }) as Record<string, string>;

/** Date/time display must go through ui/datetime; these are the only non-display uses. */
const ALLOWED_TO_ISO = [
  'ModelApprovalCard', 'RealOperations', 'CalendarWorkspace', 'ManualModelProbe', 'ModelFormConnection',
  'TriggerBindingEditor', 'RuntimeCallback', 'ModelProbeReadiness',
];

const productSources = Object.entries(sources).filter(([name]) => !/\.test\.|\/mock|-mock|fixtures/.test(name) && !name.endsWith('datetime.ts'));

describe('date display guard', () => {
  it('scans the product sources', () => {
    expect(productSources.length).toBeGreaterThan(100);
    expect(productSources.some(([name]) => name.endsWith('RoutingEvaluationPanel.tsx'))).toBe(true);
  });

  it('does not format dates with the browser locale or zone', () => {
    const offenders = productSources.flatMap(([name, text]) => [...text.matchAll(/new Date\([^)]*\)\.(toLocale(?:Date|Time)?String|toString)\(/g)].map(match => name + ': ' + match[0]));
    expect(offenders).toEqual([]);
  });

  it('only uses Intl.DateTimeFormat with an explicit time zone', () => {
    const offenders = productSources.flatMap(([name, text]) => [...text.matchAll(/Intl\.DateTimeFormat\([^)]*\)/g)].filter(match => !/timeZone/.test(match[0])).map(match => name + ': ' + match[0]));
    expect(offenders).toEqual([]);
  });

  it('does not render toISOString output in features outside the allowlist', () => {
    const offenders = productSources
      .filter(([name]) => name.startsWith('../features/') && !ALLOWED_TO_ISO.some(allowed => name.includes(allowed)))
      .flatMap(([name, text]) => [...text.matchAll(/\.toISOString\(\)/g)].map(() => name));
    expect(offenders).toEqual([]);
  });
});
