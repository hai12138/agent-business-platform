import { expect, it } from 'vitest';
import { isProductRoute } from './product-routes';
import { agentWorkHref, globalWorkHref, userInstanceHref } from './runtime-navigation';

it('keeps H5 work, filters and instance navigation on existing formal routes', () => {
  for (const mobile of [false, true]) {
    for (const href of [globalWorkHref(mobile), globalWorkHref(mobile, { view: 'tasks', query: 'a&b' }), userInstanceHref('shared-instance', mobile)]) {
      const url = new URL(href, 'https://example.test');
      expect(isProductRoute(url.pathname)).toBe(true);
    }
    const filtered = new URL(globalWorkHref(mobile, { view: 'tasks', query: 'a&b' }), 'https://example.test');
    expect(filtered.searchParams.get('view')).toBe('tasks');
    expect(filtered.searchParams.get('query')).toBe('a&b');
    expect(filtered.searchParams.get('channel')).toBe(mobile ? 'h5' : null);
  }
});

it('keeps exact Agent configuration and H5 context without caller Business scope',()=>{
 for(const mobile of [false,true]){
  const url=new URL(agentWorkHref('agent-id',mobile,'configuration-id'),'https://example.test');
  expect(isProductRoute(url.pathname)).toBe(true);
  expect(url.searchParams.get('configuration_id')).toBe('configuration-id');
  expect(url.searchParams.get('channel')).toBe(mobile?'h5':null);
  expect(url.searchParams.has('business_id')).toBe(false);
 }
});
