import { createContext,type ReactNode } from 'react';

/** Shared notice for the page and native dialogs; no credential or draft is stored here. */
export const SessionRecoveryContext=createContext<ReactNode>(null);
