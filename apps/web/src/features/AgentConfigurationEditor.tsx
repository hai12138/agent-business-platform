import { displayAgentChannel } from './agent-display';
import { useEffect, useRef, useState } from 'react';
import { accessToken } from '../data/access';
import { AgentAssemblyClient, decodeAgentConfiguration, type AgentDraft } from '../data/agent-assembly';
import { agentWriteUncertain } from '../data/agent-runtime-test';
import { Alert, Button, Checkbox, Field, Input, Modal, Textarea } from '../ui/components';

/** Agent-owned fields only; selected Business content is never editable here. */
export function AgentConfigurationEditor({ initial, client, onClose, onSaved }: { initial: AgentDraft; client: AgentAssemblyClient; onClose: () => void; onSaved: (value: AgentDraft) => void }) {
  const [base, setBase] = useState(initial), [latest, setLatest] = useState<AgentDraft>();
  const [instruction, setInstruction] = useState(initial.configuration.instruction);
  const [modelId, setModelId] = useState(initial.configuration.model_policy?.resource_id ?? ''), [modelVersion, setModelVersion] = useState(initial.configuration.model_policy?.version ?? '');
  const [knowledge, setKnowledge] = useState(initial.configuration.extra_knowledge.map(item => ({ ...item })));
  const [channels, setChannels] = useState(initial.configuration.channel_intent);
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
    const configuration = decodeAgentConfiguration({ ...base.configuration, instruction,
      model_policy: modelId || modelVersion ? { resource_id: modelId.trim(), version: modelVersion.trim() } : null,
      extra_knowledge: knowledge.map(item => ({ resource_id: item.resource_id.trim(), version: item.version.trim() })), channel_intent: channels });
    try { const value = await client.save(base.id, base.revision, configuration); if (current()) onSaved(value); }
    catch (reason) { if (current() && agentWriteUncertain(reason)) setUnknown(true); throw reason; }
  }
  return <Modal open title="交互与固定引用" dismissible={!busy} onClose={onClose} footer={<><Button variant="secondary" disabled={busy} onClick={onClose}>取消</Button><Button busy={busy} disabled={unknown} onClick={() => void run(save)}>保存交互与引用</Button></>}>
    <p>智能体草稿修订 {base.revision}。保存会新增草稿修订，已有冻结版本保持原内容。</p>
    <Field label="交互指令" hint="只描述交互方式；不能替代业务规则、权限或人员确认。"><Textarea value={instruction} maxLength={16000} disabled={busy || unknown} onChange={event => setInstruction(event.target.value)} /></Field>
    <div className="grid-2"><Field label="模型策略 ID"><Input value={modelId} disabled={busy || unknown} onChange={event => setModelId(event.target.value)} /></Field><Field label="模型策略版本"><Input value={modelVersion} maxLength={200} disabled={busy || unknown} onChange={event => setModelVersion(event.target.value)} /></Field></div>
    <p className="muted">仅绑定已知的精确策略引用，不能使用动态版本或通配引用 latest/current/*。保存策略草稿或绑定引用不代表已接通模型，测试环境仍需服务端独立解析。</p>
    <h3 className="spaced">补充知识精确引用</h3>
    {knowledge.map((item, index) => <div className="stack spaced" key={index}><Field label={'知识资源 ID ' + (index + 1)}><Input value={item.resource_id} disabled={busy || unknown} onChange={event => setKnowledge(previous => previous.map((row, i) => i === index ? { ...row, resource_id: event.target.value } : row))} /></Field><Field label={'知识版本 ' + (index + 1)}><Input value={item.version} maxLength={200} disabled={busy || unknown} onChange={event => setKnowledge(previous => previous.map((row, i) => i === index ? { ...row, version: event.target.value } : row))} /></Field><Button variant="secondary" disabled={busy || unknown} onClick={() => setKnowledge(previous => previous.filter((_, i) => i !== index))}>移除补充引用 {index + 1}</Button></div>)}
    <Button variant="secondary" disabled={busy || unknown || knowledge.length >= 100} onClick={() => setKnowledge(previous => [...previous, { resource_id: '', version: '' }])}>添加补充知识引用</Button>
    <Alert tone="amber">业务必需知识不能在此移除或覆盖。当前智能体测试环境尚不能解析补充知识；保留任何补充知识引用会阻塞测试环境与启用，引用保存不证明知识已发布、可访问或可检索。</Alert>
    <h3 className="spaced">冻结版本渠道意图</h3>{(['web', 'h5'] as const).map(channel => <Checkbox key={channel} label={'渠道意图 ' + displayAgentChannel(channel)} checked={channels.includes(channel)} disabled={busy || unknown} onChange={event => setChannels(previous => event.target.checked ? [...previous, channel] : previous.filter(item => item !== channel))} />)}
    {error && <Alert tone="red">{error}；输入已保留。</Alert>}
    {unknown && <Alert tone="amber">保存结果待核查；不能重复提交。读取最新草稿，与本地输入对比后再明确操作。</Alert>}
    <Button variant="secondary" disabled={busy} onClick={() => void run(async () => { const value = await client.get(initial.id); if (current()) setLatest(value); })}>读取最新草稿并保留输入</Button>
    {latest && <Alert tone="amber" title={'修订对比：原 ' + base.revision + ' / 最新 ' + latest.revision}><p>最新交互指令：{latest.configuration.instruction || '无'}</p><p>最新模型引用：{latest.configuration.model_policy ? latest.configuration.model_policy.resource_id + ' / ' + latest.configuration.model_policy.version : '无'}</p><p>最新知识引用：{latest.configuration.extra_knowledge.map(item => item.resource_id + ' / ' + item.version).join('、') || '无'}；渠道：{latest.configuration.channel_intent.map(displayAgentChannel).join(' / ')}</p><p>采用后保留本地交互与引用输入，其他字段使用最新草稿，仍需明确保存。</p><Button variant="secondary" onClick={() => { setBase(latest); setLatest(undefined); setUnknown(false); }}>以最新草稿修订重新确认</Button></Alert>}
  </Modal>;
}
