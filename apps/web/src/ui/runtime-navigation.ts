/** Existing formal destinations; channel changes composition, never Runtime scope. */
export function globalWorkHref(mobile = false, parameters: Record<string, string> = {}) {
  const query = new URLSearchParams(mobile ? { ...parameters, channel: 'h5' } : parameters).toString();
  return '/my-work' + (query ? '?' + query : '');
}

export const userInstanceHref = (id: string, mobile = false) =>
  (mobile ? '/h5/instances/' : '/my-work/instances/') + encodeURIComponent(id);
