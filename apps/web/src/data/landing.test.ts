import { describe, expect, it, vi } from 'vitest';
import { DASHBOARD_READ, NO_RETURN_TO, landingFor } from './landing';

describe('default landing after login', () => {
  it('goes to the dashboard when the dashboard read is allowed', async () => {
    const decide = vi.fn().mockResolvedValue({ decision: 'allow' });
    expect(await landingFor(NO_RETURN_TO, decide)).toBe('/dashboard');
    expect(decide).toHaveBeenCalledWith(DASHBOARD_READ);
  });
  it('goes to the portal when it is denied', async () => {
    expect(await landingFor(NO_RETURN_TO, vi.fn().mockResolvedValue({ decision: 'deny' }))).toBe('/portal');
  });
  it('keeps the dashboard when the decision cannot be read', async () => {
    expect(await landingFor(NO_RETURN_TO, vi.fn().mockRejectedValue(new Error('x')))).toBe('/dashboard');
  });
  it('never decides when an explicit return address exists', async () => {
    const decide = vi.fn();
    expect(await landingFor('/releases?configuration=1', decide)).toBe('/releases?configuration=1');
    expect(decide).not.toHaveBeenCalled();
  });
});
