import { describe, expect, it } from 'vitest';
import { matchRoute } from './router';
describe('route resolution', () => {
  it('separates list, create, detail and nested routes', () => { expect(matchRoute('/businesses/:id/designer', '/businesses/b1/designer?view=data')).toEqual({ id: 'b1' }); expect(matchRoute('/businesses', '/businesses/new')).toBeNull(); expect(matchRoute('/agents/:id', '/agents')).toBeNull(); });
  it('rejects malformed encoded ids', () => { expect(matchRoute('/agents/:id', '/agents/%ZZ')).toBeNull(); });
});
