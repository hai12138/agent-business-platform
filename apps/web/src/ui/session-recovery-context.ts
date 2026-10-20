import { createContext,type ReactNode } from 'react';

/** Live predicate also protects callbacks captured before the notice renders. */
export interface SessionRecovery {notice:ReactNode;blocked:()=>boolean}
export const SessionRecoveryContext=createContext<SessionRecovery>({notice:null,blocked:()=>false});
