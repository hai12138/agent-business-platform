// CSS owns timing. Hidden documents must not wait for suspended animation promises.
export function afterExit(element: HTMLElement, complete: () => void): () => void {
  let cancelled = false, finished = false;
  const document = element.ownerDocument;
  element.dataset.motion = 'exit';
  const finish = () => {
    if (cancelled || finished) return;
    finished = true;
    document.removeEventListener('visibilitychange', visibility);
    if (element.isConnected) complete();
  };
  const visibility = () => { if (document.visibilityState === 'hidden') finish(); };
  const animations = element.getAnimations();
  if (document.visibilityState === 'hidden' || animations.length === 0) finish();
  else {
    document.addEventListener('visibilitychange', visibility);
    void Promise.all(animations.map(animation => animation.finished.catch(() => undefined))).then(finish);
  }
  return () => {
    cancelled = true;
    document.removeEventListener('visibilitychange', visibility);
    delete element.dataset.motion;
  };
}
