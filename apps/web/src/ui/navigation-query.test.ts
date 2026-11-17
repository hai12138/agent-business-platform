import { describe, expect, it } from 'vitest';
import { navigation, navigationArea, resourceNavigationActive } from './navigation';

describe('area and sidebar matching ignores query strings and hashes', () => {
  const cases: [string, string][] = [
    ['/releases', '/releases?configuration=abc'],
    ['/releases', '/releases/versions?deployment=d1'],
    ['/releases', '/runtime?instance=i1'],
    ['/testing', '/testing?agent=a&version=v&claim=c'],
    ['/settings/models', '/settings/models?model=m1'],
    ['/settings/models', '/settings/models?view=gateway#top'],
    ['/businesses', '/businesses?business=b1'],
    ['/agents', '/agents?agent=a1'],
    ['/resources/knowledge', '/resources/knowledge?id=k1'],
    ['/security/users', '/security/users?user=u1'],
  ];
  it.each(cases)('keeps the %s area for %s', (areaPath, location) => {
    expect(navigationArea(location)?.path).toBe(navigationArea(areaPath)?.path);
    expect(navigationArea(location)).toBeDefined();
  });
  it('selects the same area tab for every query on a release route', () => {
    expect(resourceNavigationActive('/releases', '/releases?configuration=abc')).toBe(true);
    expect(resourceNavigationActive('/releases/versions', '/releases/versions?deployment=d')).toBe(true);
    expect(resourceNavigationActive('/runtime', '/runtime?instance=i')).toBe(true);
  });
  it('still maps no area for an unknown first segment and distinguishes the REST data-source tab', () => {
    expect(navigationArea('/nowhere?x=1')).toBeUndefined();
    expect(navigationArea('/dashboard?x=1')?.path).toBe('/dashboard');
    expect(resourceNavigationActive('/resources/data-sources?type=rest', '/resources/data-sources?type=rest')).toBe(true);
    expect(resourceNavigationActive('/resources/data-sources', '/resources/data-sources?type=rest')).toBe(false);
    expect(navigation.length).toBeGreaterThan(5);
  });
});
