/** One delayed second run after a change: a newer change replaces the waiting one. */
export function createFollowUp(run: () => void, delay: number) {
  let timer: ReturnType<typeof setTimeout> | undefined;
  const cancel = () => { if (timer !== undefined) clearTimeout(timer); timer = undefined; };
  return { schedule: () => { cancel(); timer = setTimeout(() => { timer = undefined; run(); }, delay); }, cancel };
}
