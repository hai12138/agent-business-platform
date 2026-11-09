import { useEffect, useState, useSyncExternalStore } from 'react';
import { access, accessToken } from './access';

const authStamp = () => accessToken.snapshot() + ':' + accessToken.availabilitySnapshot();

/** Current verified Human subject for read-only display gating; the server stays authoritative. */
export function useCurrentSubjectId(enabled = true): string | undefined {
  const stamp = useSyncExternalStore(accessToken.subscribe, authStamp, authStamp);
  const [state, setState] = useState<{ stamp: string; id?: string }>();
  useEffect(() => {
    if (!enabled || !accessToken.isAvailable() || !accessToken.read()) {
      setState({ stamp });
      return;
    }
    let active = true;
    void access.session()
      .then(session => { if (active) setState({ stamp, id: session.subject_type === 'human' ? session.subject_id : undefined }); })
      .catch(() => { if (active) setState({ stamp }); });
    return () => { active = false; };
  }, [enabled, stamp]);
  return state?.stamp === stamp ? state.id : undefined;
}
