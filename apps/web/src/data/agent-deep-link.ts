import { HttpResponseError } from './contracts';

export type DeepLinkChannel = 'web' | 'h5';

/** Dedicated agent addresses are built from the page origin so they follow the host the user opened. */
export function agentAddress(origin: string, agentId: string, channel: DeepLinkChannel): string {
  return origin.replace(/\/+$/, '') + (channel === 'h5' ? '/h5' : '/portal') + '?agent=' + encodeURIComponent(agentId);
}
export const ADDRESS_NOTE = '局域网内其他设备访问时，请把 localhost 换成本机地址，并确保证书受信任';

/** The user's newest runtime conversation with this agent on this channel; the directory lists oldest first. */
export function reusableConversation<T extends { id: string; agentId: string; channel: DeepLinkChannel }>(rows: readonly T[], agentId: string, channel: DeepLinkChannel): T | undefined {
  return [...rows].reverse().find(row => row.agentId === agentId && row.channel === channel);
}

export const NOT_PUBLISHED_TEXT = '该智能体尚未发布到此渠道';
export const NOT_IN_AUDIENCE_TEXT = '你不在该渠道的可访问人员中';

/** Entries are already limited to the published channel and audience; a missing entry cannot say which. */
export const missingEntryText = () => NOT_PUBLISHED_TEXT + '，或' + NOT_IN_AUDIENCE_TEXT.replace('你', '你') + '。';

export function openDenialText(error: unknown): string | undefined {
  if (error instanceof HttpResponseError) {
    if (error.status === 403) return NOT_IN_AUDIENCE_TEXT + '。';
    if (error.status === 404 || error.status === 409) return NOT_PUBLISHED_TEXT + '。';
  }
  return undefined;
}
