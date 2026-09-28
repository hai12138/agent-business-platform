import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { expect, it } from 'vitest';
import { receiptLabel, RealOrdinaryConversation, RealOrdinaryPortal } from './RealOrdinaryConversation';

it('labels a pending receipt as unfinished', () => {
  expect(receiptLabel({ invocationId: 'a1100000-0000-4000-8000-000000000001', state: 'pending' })).toContain('尚未成功');
  expect(receiptLabel({ invocationId: 'a1100000-0000-4000-8000-000000000001', state: 'succeeded' })).toBe('当前回执已成功');
});

it('keeps ordinary portal and conversation free of a candidate entry and a success claim', () => {
  const portal = renderToStaticMarkup(createElement(RealOrdinaryPortal));
  const conversation = renderToStaticMarkup(createElement(RealOrdinaryConversation));
  expect(portal).toContain('候选 TEST 会话不会出现');
  expect(portal).not.toContain('agent-test');
  expect(conversation).toContain('待处理回执不是办理成功');
  expect(conversation).not.toContain('当前回执已成功');
  expect(conversation).toContain('请从 Portal 进入');
});
