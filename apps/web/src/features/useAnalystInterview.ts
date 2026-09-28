import { useEffect, useRef, useState } from 'react';
import type { AnalystConversation, AnalystMessage, AnalystProposal, AnalystResource, AnalystTurn } from '../data/analyst-contract';
import { analystDraftDefinition, createAnalystWorkspace } from '../data/analyst-workspace';
import type { BusinessReadiness } from '../data/business-workspace';
import type { RecordModel } from '../data/contracts';
import { platform } from '../data/service';
import { navigate, useLocation } from '../ui/router';

const analyst = createAnalystWorkspace(platform);
const failure = (reason: unknown) => reason instanceof Error ? reason.message : '分析请求失败，输入已保留';

/** HTTP only accepts Human input; delivery is independently owned by the selected repository. */
export function useAnalystInterview() {
  const location = useLocation();
  const identifier = new URL(location, window.location.origin).searchParams.get('analyst');
  const [conversation, setConversation] = useState<AnalystConversation>();
  const [draft, setDraft] = useState<RecordModel>();
  const [messages, setMessages] = useState<AnalystMessage[]>([]);
  const [turn, setTurn] = useState<AnalystTurn>();
  const [proposal, setProposal] = useState<AnalystProposal>();
  const [roles, setRoles] = useState<AnalystResource[]>([]);
  const [readiness, setReadiness] = useState<BusinessReadiness>();
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(!!identifier);
  const startKey = useRef(crypto.randomUUID());
  const pendingInput = useRef<{ intent: string; key: string } | undefined>(undefined);
  const confirmation = useRef<{ intent: string; key: string } | undefined>(undefined);

  useEffect(() => {
    let active = true;
    if (identifier && conversation?.id !== identifier) {
      void (async () => {
        try {
          const retained = await analyst.get(identifier);
          const [business, history] = await Promise.all([
            platform.get('businesses', retained.business_id), analyst.messages(retained),
          ]);
          const input = history.slice().reverse().find(message => message.role === 'user');
          const last = input ? await analyst.turn(retained, input.turn_id) : undefined;
          if (active) {
            setConversation(retained); setDraft(business); setMessages(history); setTurn(last);
            setError('');
          }
        } catch (reason) { if (active) setError(failure(reason)); }
        finally { if (active) setLoading(false); }
      })();
    }
    return () => { active = false; };
  }, [identifier, conversation?.id]);

  useEffect(() => {
    if (!conversation || !turn || !['accepted', 'generating'].includes(turn.status)) return;
    let active = true;
    let timer: ReturnType<typeof setTimeout>;
    const refresh = async () => {
      try {
        const current = await analyst.turn(conversation, turn.id);
        const history = await analyst.messages(conversation);
        if (!active) return;
        setTurn(current); setMessages(history);
        if (current.status === 'accepted' || current.status === 'generating') timer = setTimeout(() => { void refresh(); }, 750);
      } catch (reason) { if (active) setError(failure(reason)); }
    };
    timer = setTimeout(() => { void refresh(); }, 250);
    return () => { active = false; clearTimeout(timer); };
  }, [conversation, turn?.id, turn?.status]);

  useEffect(() => {
    let active = true;
    if (conversation && turn?.proposal_id) {
      void analyst.proposal(conversation, turn).then(value => {
        if (active) setProposal(value);
      }).catch(reason => { if (active) setError(failure(reason)); });
    }
    return () => { active = false; };
  }, [conversation, turn?.id, turn?.proposal_id]);

  useEffect(() => {
    let active = true;
    if (conversation && draft) {
      setReadiness(undefined);
      void Promise.all([analyst.readiness(conversation), analyst.resources(conversation, 'business_role')]).then(([current, resources]) => {
        if (!active) return;
        const labels: Record<string, string> = { NeedsConfirmation: 'Needs Confirmation', MissingDependency: 'Missing Dependency', NotApplicable: 'Not Applicable' };
        const facts = current.facts.map(fact => ({ label: fact.key, state: labels[fact.state] ?? fact.state, detail: fact.detail }));
        setReadiness({ facts, confirmed: facts.filter(fact => ['Confirmed', 'Ready', 'Not Applicable'].includes(fact.state)).length, total: facts.length, design: current.design_ready, test: current.test_ready, production: current.production_ready });
        setRoles(resources.candidates);
      }).catch(reason => { if (active) setError(failure(reason)); });
    }
    return () => { active = false; };
  }, [conversation, draft?.revision]);

  async function send(name: string, text: string) {
    if (busy || !text.trim()) return false;
    setBusy(true); setError('');
    try {
      const retained = conversation ?? await analyst.start({ name, goal: text, channel: 'web', idempotency_key: startKey.current });
      const business = draft ?? await platform.get('businesses', retained.business_id);
      setConversation(retained); setDraft(business);
      if (!conversation) navigate('/businesses/new?analyst=' + encodeURIComponent(retained.id), true);
      const intent = JSON.stringify([retained.id, retained.revision, business.revision, text]);
      if (pendingInput.current?.intent !== intent) pendingInput.current = { intent, key: crypto.randomUUID() };
      const accepted = await analyst.send(retained, business.revision, text, pendingInput.current.key);
      setTurn(accepted); setProposal(undefined); setMessages(await analyst.messages(retained));
      pendingInput.current = undefined;
      return true;
    } catch (reason) { setError(failure(reason)); return false; }
    finally { setBusy(false); }
  }

  async function decide(accept: boolean) {
    if (busy || !conversation || !turn || !proposal || !draft) return false;
    setBusy(true); setError('');
    try {
      if (accept) {
        const intent = JSON.stringify([conversation.id, turn.id, proposal.id, draft.revision]);
        if (confirmation.current?.intent !== intent) confirmation.current = { intent, key: crypto.randomUUID() };
        await analyst.confirm(conversation, turn, proposal, draft.revision, confirmation.current.key);
        setDraft(await platform.get('businesses', conversation.business_id));
        setProposal(await analyst.proposal(conversation, turn));
        confirmation.current = undefined;
      } else {
        setProposal(await analyst.reject(conversation, turn, proposal, draft.revision));
      }
      return true;
    } catch (reason) { setError(failure(reason)); return false; }
    finally { setBusy(false); }
  }

  async function bindRole(nodeId: string, resourceId: string) {
    if (busy || !conversation || !draft) return false;
    setBusy(true); setError('');
    try {
      const need = analystDraftDefinition(draft).requirements.find(item => item.source_node_id === nodeId && item.kind === 'business_role');
      const resource = roles.find(item => item.id === resourceId);
      if (!need || !resource) throw new Error('请重新读取当前节点的资源需求和角色候选');
      await analyst.bind(conversation, draft.revision, need.id, resource);
      setDraft(await platform.get('businesses', conversation.business_id));
      return true;
    } catch (reason) { setError(failure(reason)); return false; }
    finally { setBusy(false); }
  }

  return { analyst, conversation, draft, setDraft, messages, turn, proposal, roles, readiness, error, busy, loading, send, decide, bindRole };
}
