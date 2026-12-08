import { useEffect, useRef, useState, useSyncExternalStore } from 'react';
import { accessToken } from '../data/access';
import { DataError } from '../data/contracts';
import { accountLabels, type AccountLabel } from '../data/account-labels';

type Scope = { key: string; stamp: string; enabled: boolean };
const empty: ReadonlyMap<string, AccountLabel> = new Map();
const authSnapshot = () => accessToken.snapshot() + ':' + accessToken.availabilitySnapshot();

/** Names are transient display observations for already-needed Human IDs only. */
export function useAccountLabels(ids: readonly string[], enabled = true): ReadonlyMap<string, AccountLabel> {
  const pending = useRef<{ stamp: string; controller: AbortController } | undefined>(undefined);
  const subscribe = useRef((notify: () => void) => accessToken.subscribe(() => {
    if (pending.current && pending.current.stamp !== authSnapshot()) pending.current.controller.abort();
    notify();
  })).current;
  const stamp = useSyncExternalStore(subscribe, authSnapshot, authSnapshot);
  const key = JSON.stringify([...new Set(ids)].sort());
  const permitted = enabled && accessToken.isAvailable() && !!accessToken.read() && ids.length > 0;
  const scopeRef = useRef<Scope | undefined>(undefined);
  if (!scopeRef.current || scopeRef.current.key !== key
    || scopeRef.current.stamp !== stamp || scopeRef.current.enabled !== permitted) {
    scopeRef.current = { key, stamp, enabled: permitted };
  }
  const scope = scopeRef.current;
  const [state, setState] = useState<{ scope: Scope; labels: ReadonlyMap<string, AccountLabel> }>();

  useEffect(() => {
    if (!scope.enabled) return;
    let active = true;
    const controller = new AbortController();
    const reading = { stamp: scope.stamp, controller }; pending.current = reading;
    const owns = () => active && !controller.signal.aborted && scopeRef.current === scope
      && authSnapshot() === scope.stamp;
    const current = () => {
      if (!owns()) return false;
      const available = accessToken.checkAvailability();
      return owns() && available && !!accessToken.read();
    };
    const read = async () => {
      const requested = JSON.parse(scope.key) as string[];
      const labels = new Map<string, AccountLabel>();
      try {
        for (let offset = 0; offset < requested.length; offset += 10) {
          if (!current()) return;
          const batch = requested.slice(offset, offset + 10);
          let result: AccountLabel[];
          try {
            result = await accountLabels.read(batch, controller.signal);
          } catch (error) {
            // The server refuses a whole batch when any one person is not readable by the viewer:
            // read that batch's people one by one, keep the readable ones, leave the rest missing.
            if (!(error instanceof DataError && error.code === 'permission') || batch.length < 2 || !current()) throw error;
            result = [];
            for (const one of batch) {
              if (!current()) return;
              try { result.push(...await accountLabels.read([one], controller.signal)); } catch (single) {
                if (!current()) return;
                if (!(single instanceof DataError && single.code === 'permission')) throw single;
              }
            }
          }
          if (!current()) return;
          for (const label of result) labels.set(label.platform_user_id, label);
        }
        if (current()) setState({ scope, labels });
      } catch {
        // A failed batch ends this read; never retry, split denied targets or reuse old names.
      }
    };
    void read();
    return () => {
      active = false; controller.abort();
      if (pending.current === reading) pending.current = undefined;
    };
  }, [scope]);

  return scope.enabled && state?.scope === scope && accessToken.isAvailable() && accessToken.read() ? state.labels : empty;
}
