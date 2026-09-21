// CSS owns timing. JS only keeps dismissible surfaces mounted until their exit finishes.
export function afterExit(element: HTMLElement, complete: () => void): () => void {
  let cancelled = false;
  element.dataset.motion = 'exit';
  const animations = element.getAnimations();
  const finish = () => { if (!cancelled && element.isConnected) complete(); };
  if (animations.length === 0) finish();
  else void Promise.all(animations.map(animation => animation.finished.catch(() => undefined))).then(finish);
  return () => { cancelled = true; delete element.dataset.motion; };
}
