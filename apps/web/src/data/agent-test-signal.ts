type Listener = () => void;

const listeners = new Map<string, Set<Listener>>();

/** A change signal per agent version: the panels of the test page tell each other that state the others read was written. */
export const agentTestSignal = {
  subscribe(versionId: string, listener: Listener): () => void {
    const set = listeners.get(versionId) ?? new Set<Listener>();
    set.add(listener);
    listeners.set(versionId, set);
    return () => {
      const current = listeners.get(versionId);
      if (!current) return;
      current.delete(listener);
      if (!current.size) listeners.delete(versionId);
    };
  },
  notify(versionId: string): void {
    for (const listener of [...(listeners.get(versionId) ?? [])]) {
      try { listener(); } catch { /* One failing listener does not stop the others. */ }
    }
  },
};
