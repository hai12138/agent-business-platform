import { useSyncExternalStore, type AnchorHTMLAttributes } from 'react';

export function navigate(path: string, replace = false) {
  const target = new URL(path, window.location.origin);
  if (target.origin !== window.location.origin) throw new Error('External navigation is not supported');
  const samePage = target.pathname === window.location.pathname;
  window.history[replace ? 'replaceState' : 'pushState']({}, '', target.pathname + target.search + target.hash);
  window.dispatchEvent(new PopStateEvent('popstate'));
  if (!samePage) window.scrollTo({ top: 0 });
}
function subscribe(callback: () => void) { window.addEventListener('popstate', callback); return () => window.removeEventListener('popstate', callback); }
export function useLocation() { return useSyncExternalStore(subscribe, () => window.location.pathname + window.location.search, () => '/dashboard'); }
export function Link({ href = '/', onClick, ...props }: AnchorHTMLAttributes<HTMLAnchorElement>) { return <a {...props} href={href} onClick={event => { onClick?.(event); if (!event.defaultPrevented && !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey && event.button === 0 && !props.target) { event.preventDefault(); navigate(href); } }} />; }
export function matchRoute(pattern: string, path: string): Record<string, string> | null {
  const expected = pattern.split('/').filter(Boolean); const actual = path.split('?')[0].split('/').filter(Boolean);
  if (expected.length !== actual.length) return null;
  const params: Record<string, string> = {};
  for (let index = 0; index < expected.length; index++) { if (expected[index].startsWith(':')) { try { params[expected[index].slice(1)] = decodeURIComponent(actual[index]); } catch { return null; } } else if (expected[index] !== actual[index]) return null; }
  return params;
}
