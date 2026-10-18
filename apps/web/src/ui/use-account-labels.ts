import { useEffect, useRef, useState, useSyncExternalStore } from 'react';
import { accessToken } from '../data/access';
import { accountLabels, type AccountLabel } from '../data/account-labels';

type Scope = { key: string; generation: number; enabled: boolean };
const empty: ReadonlyMap<string, AccountLabel> = new Map();

/** Names are transient display observations for already-needed Human IDs only. */
export function useAccountLabels(ids: readonly string[], enabled = true): ReadonlyMap<string, AccountLabel> {
  const generation = useSyncExternalStore(accessToken.subscribe, accessToken.snapshot, accessToken.snapshot);
  const key = JSON.stringify([...new Set(ids)].sort());
  const permitted = enabled && !!accessToken.read() && ids.length > 0;
  const scopeRef = useRef<Scope | undefined>(undefined);
  if (!scopeRef.current || scopeRef.current.key !== key
    || scopeRef.current.generation !== generation || scopeRef.current.enabled !== permitted) {
    scopeRef.current = { key, generation, enabled: permitted };
  }
  const scope = scopeRef.current;
  const [state, setState] = useState<{ scope: Scope; labels: ReadonlyMap<string, AccountLabel> }>();

  useEffect(() => {
    if (!scope.enabled) return;
    let active = true;
    const controller = new AbortController();
    const current = () => active && scopeRef.current === scope
      && accessToken.snapshot() === scope.generation && !!accessToken.read();
    const read = async () => {
      const requested = JSON.parse(scope.key) as string[];
      const labels = new Map<string, AccountLabel>();
      try {
        for (let offset = 0; offset < requested.length; offset += 10) {
          if (!current()) return;
          const result = await accountLabels.read(requested.slice(offset, offset + 10), controller.signal);
          if (!current()) return;
          for (const label of result) labels.set(label.platform_user_id, label);
        }
        if (current()) setState({ scope, labels });
      } catch {
        // A failed batch ends this read; never retry, split denied targets or reuse old names.
      }
    };
    void read();
    return () => { active = false; controller.abort(); };
  }, [scope]);

  return scope.enabled && state?.scope === scope && accessToken.read() ? state.labels : empty;
}
