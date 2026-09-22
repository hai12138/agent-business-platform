import { useSyncExternalStore } from 'react';
import { previewSession } from '../data/session';
export function usePreviewActorId(){return useSyncExternalStore(previewSession.subscribe,previewSession.actorId,previewSession.actorId);}
