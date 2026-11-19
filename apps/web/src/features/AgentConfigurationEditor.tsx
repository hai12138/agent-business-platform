import { useEffect, useRef, useState } from 'react';
import { accessToken } from '../data/access';
import { AgentAssemblyClient, decodeAgentConfiguration, type AgentDraft } from '../data/agent-assembly';
import { agentWriteUncertain } from '../data/agent-runtime-test';
import { Alert, Button, Field, Modal, Textarea } from '../ui/components';

/** Agent interaction instruction only; Business content, knowledge, model and channels are edited on the assembly page. */
export function AgentConfigurationEditor({ initial, client, onClose, onSaved }: { initial: AgentDraft; client: AgentAssemblyClient; onClose: () => void; onSaved: (value: AgentDraft) => void }) {
  const [base, setBase] = useState(initial), [latest, setLatest] = useState<AgentDraft>();
  const [instruction, setInstruction] = useState(initial.configuration.instruction);
  const [error, setError] = useState(''), [busy, setBusy] = useState(false), [unknown, setUnknown] = useState(false);
  const active = useRef(true), inFlight = useRef(false), generation = useRef(accessToken.snapshot());
  const current = () => active.current && generation.current === accessToken.snapshot();
  useEffect(() => { active.current = true; return () => { active.current = false; }; }, []);
  async function run(operation: () => Promise<void>) {
    if (inFlight.current || !current()) return;
    inFlight.current = true; setBusy(true); setError('');
    try { await operation(); } catch (reason) { if (current()) setError(reason instanceof Error ? reason.message : '操作未完成'); }
    finally { inFlight.current = false; if (current()) setBusy(false); }
  }
  async function save() {
    const configuration = decodeAgentConfiguration({ ...base.configuration, instruction });
    try { const value = await client.save(base.id, base.revision, configuration); if (current()) onSaved(value); }
    catch (reason) { if (current() && agentWriteUncertain(reason)) setUnknown(true); throw reason; }
  }
  return <Modal open title="编辑交互指令" dismissible={!busy} onClose={onClose} footer={<><Button variant="secondary" disabled={busy} onClick={onClose}>取消</Button><Button busy={busy} disabled={unknown} onClick={() => void run(save)}>保存交互指令</Button></>}>
    <p>智能体草稿修订 {base.revision}。保存会新增草稿修订，已有冻结版本保持原内容。</p>
    <Field label="交互指令" hint="用于引导智能体的表达与交互。"><Textarea value={instruction} maxLength={16000} disabled={busy || unknown} onChange={event => setInstruction(event.target.value)} /></Field>
    {error && <Alert tone="red">{error}；输入已保留。</Alert>}
    {unknown && <Alert tone="amber">保存结果待核查；不能重复提交。读取最新草稿，与本地输入对比后再明确操作。</Alert>}
    <Button variant="secondary" disabled={busy} onClick={() => void run(async () => { const value = await client.get(initial.id); if (current()) setLatest(value); })}>读取最新草稿并保留输入</Button>
    {latest && <Alert tone="amber" title={'修订对比：原 ' + base.revision + ' / 最新 ' + latest.revision}><p>最新交互指令：{latest.configuration.instruction || '无'}</p><p>采用后保留本地交互指令输入，其他字段使用最新草稿，仍需明确保存。</p><Button variant="secondary" onClick={() => { setBase(latest); setLatest(undefined); setUnknown(false); }}>以最新草稿修订重新确认</Button></Alert>}
  </Modal>;
}
