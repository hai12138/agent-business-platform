import { afterEach, describe, expect, it, vi } from 'vitest';
import { matchRoute, navigate } from './router';
describe('route resolution', () => {
  it('separates list, create, detail and nested routes', () => { expect(matchRoute('/businesses/:id/designer', '/businesses/b1/designer?view=data')).toEqual({ id: 'b1' }); expect(matchRoute('/businesses', '/businesses/new')).toBeNull(); expect(matchRoute('/agents/:id', '/agents')).toBeNull(); });
  it('rejects malformed encoded ids', () => { expect(matchRoute('/agents/:id', '/agents/%ZZ')).toBeNull(); });
});

describe('navigation scroll', () => {
  afterEach(() => vi.unstubAllGlobals());
  function stubWindow(location: string) {
    const url = new URL(location, 'https://app.test');
    const scrollTo = vi.fn();
    const state = { pathname: url.pathname, origin: url.origin };
    vi.stubGlobal('PopStateEvent', class { constructor(readonly type: string) {} });
    vi.stubGlobal('window', {
      location: state,
      history: { pushState: (_s: unknown, _t: string, next: string) => { state.pathname = next.split('?')[0]; }, replaceState: vi.fn() },
      dispatchEvent: vi.fn(),
      scrollTo,
    });
    return scrollTo;
  }
  it('keeps the scroll position when only the query of the same page changes', () => {
    for (const next of ['/settings/models?model=a', '/resources/requirements?business=b', '/testing?agent=c&version=d']) {
      const scrollTo = stubWindow(next.split('?')[0]);
      navigate(next);
      expect(scrollTo).not.toHaveBeenCalled();
    }
  });
  it('scrolls to the top when the page itself changes', () => {
    const scrollTo = stubWindow('/settings/models?model=a');
    navigate('/settings/model-policy');
    expect(scrollTo).toHaveBeenCalledWith({ top: 0 });
  });
});
