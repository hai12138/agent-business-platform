export interface SidebarState { conversations: boolean; todos: boolean }
const DEFAULT: SidebarState = { conversations: true, todos: true };
export const sidebarKey = (agentId: string, channel: string) => 'abp.published.sidebar.v1:' + agentId + ':' + channel;

/** Only two booleans are stored; anything else in the entry is ignored. */
export function readSidebarState(storage: Pick<Storage, 'getItem'>, key: string): SidebarState {
  try {
    const row = JSON.parse(storage.getItem(key) ?? 'null') as Record<string, unknown> | null;
    return { conversations: row?.conversations !== false, todos: row?.todos !== false };
  } catch { return DEFAULT; }
}
export function writeSidebarState(storage: Pick<Storage, 'setItem'>, key: string, state: SidebarState): void {
  try { storage.setItem(key, JSON.stringify({ conversations: state.conversations, todos: state.todos })); } catch { /* storage unavailable: the state is per page then */ }
}
