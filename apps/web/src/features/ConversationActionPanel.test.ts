import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { expect, it } from 'vitest';
import type { OrdinaryInteraction, PreparedActionOffer } from '../data/conversation-runtime';
import { ConversationActionPanel } from './ConversationActionPanel';

const id = 'a1100000-0000-4000-8000-000000000001';
const view: OrdinaryInteraction = { kind: 'start', publicationId: id, deploymentId: id, fields: [{
  id, label: '申请说明', field_type: 'text', section: '申请', required: true, readonly: false,
  validation: { minimum: null, maximum: null, min_length: null, max_length: null, choices: [] }, value: null,
}] };
const offer: PreparedActionOffer = { id, conversationId: id, turnId: id, integrityHash: 'ab'.repeat(32), conversationRevision: 2, request: {
  publication_id: id, target: { kind: 'start', deployment_id: id }, fields: { [id]: '准备的A' }, expected_conversation_revision: 2, idempotency_key: 'offer-A',
} };
const noop = () => undefined;

it('renders the prepared server A snapshot readonly rather than the changed B editor', () => {
  const html = renderToStaticMarkup(createElement(ConversationActionPanel, { view, values: { [id]: '改变的B' }, comment: '', target: '', offer, busy: false, confirmationStarted: false, onChange: noop, onComment: noop, onTarget: noop, onPrepare: noop, onEdit: noop }));
  expect(html).toContain('准备的A');
  expect(html).not.toContain('改变的B');
  expect(html).toContain('readOnly');
  expect(html).toContain('修改申请信息');
});
