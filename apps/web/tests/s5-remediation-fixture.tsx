/** Browser test double only. Never imported by the application or a delivery entry. */
import { createRoot } from 'react-dom/client';
import { ConversationRuntimeClient } from '../src/data/conversation-runtime';
import { DataError } from '../src/data/contracts';
import { RealOrdinaryConversation } from '../src/features/RealOrdinaryConversation';
import '../src/styles.css';
import '../src/ui/foundation.css';
import '../src/ui/motion.css';
import '../src/ui/workspaces.css';
import '../src/ui/responsive.css';

const id = 'a1100000-0000-4000-8000-000000000001';
const other = 'a1100000-0000-4000-8000-000000000002';
const field = 'a1100000-0000-4000-8000-000000000003';
const calls: { path: string; method: string; body?: unknown }[] = [];
let lost = false;
const validation = { minimum: null, maximum: null, min_length: null, max_length: null, choices: [] };
const runtime = new ConversationRuntimeClient({ async request(path, method = 'GET', body) {
  calls.push({ path, method, body });
  const current = path.includes(other) ? other : id;
  if (path.endsWith('/messages')) return { id: current, conversation_id: current, conversation_revision: 2 };
  if (path.endsWith('/interaction')) return { choices: [{ capability: { reference: { publication_id: id } }, projections: [{ deployment: { id }, fields: [
    { id: field, label: '申请说明', section: '申请', field_type: 'text', required: true, readonly: false, validation, value: null },
    { id: other, label: '原始只读事实', section: '申请', field_type: 'boolean', required: true, readonly: true, validation, value: false },
  ] }] }] };
  if (path.endsWith('/action-offers')) {
    if (new URLSearchParams(window.location.search).has('delay')) await new Promise(resolve => setTimeout(resolve, 2000));
    return { id, conversation_id: current, turn_id: current, conversation_revision: 2, integrity_hash: 'ab'.repeat(32), request: body };
  }
  if (path.endsWith('/confirm')) {
    if (!lost && new URLSearchParams(window.location.search).has('lost')) { lost = true; throw new DataError('network', '合成传输：服务端提交后响应丢失'); }
    return { id };
  }
  if (path.endsWith('/receipt')) return { invocation_ref: id, result: { state: 'succeeded' } };
  return { id: current, owner_id: id, agent_id: id, mode: 'runtime', channel: 'web', title: current === id ? '隔离会话 A' : '隔离会话 B', revision: 2 };
} });

declare global { interface Window { s5FixtureCalls: typeof calls } }
window.s5FixtureCalls = calls;
createRoot(document.getElementById('root')!).render(<RealOrdinaryConversation client={runtime} />);
