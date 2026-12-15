import { useCallback, useEffect, useRef, useState } from 'react';
import { KnowledgeSetupClient, waitForRestart, type KnowledgeSetupState } from '../data/knowledge-setup';
import { ModelCredentialsClient, type CredentialTarget } from '../data/model-credentials';
import { readModelQualification } from '../data/model-execution';
import type { ModelConfiguration, MetadataRecord } from '../data/model-governance';
import { platform } from '../data/service';
import { Alert, Button, Card, Modal } from '../ui/components';

const setupClient = new KnowledgeSetupClient({ request: (path, method, body) => platform.http.request(path, method, body) });
const credentials = new ModelCredentialsClient(platform.http);
const healthy = async () => (await fetch((import.meta.env.VITE_API_BASE_URL ?? '/api') + '/health', { cache: 'no-store' })).ok;

/** What the card shows: nothing, the enabled line, or the button (Embedding model with a stored key, engine ready). */
export function setupCardView(state: KnowledgeSetupState | undefined, selected: { configuration: { type: string }; disabled: boolean } | undefined, hasKey: boolean): 'none' | 'enabled' | 'button' {
  if (!state || state.state === 'unavailable') return 'none';
  if (state.state === 'enabled') return 'enabled';
  return selected && selected.configuration.type === 'Embedding' && !selected.disabled && hasKey ? 'button' : 'none';
}

/** Why an Embedding model cannot be enabled yet: the knowledge base needs its declared vector size. */
export function setupDimensionsNotice(configuration: { embedding_dimensions?: number | null }, measured?: number): string | null {
  if ((configuration.embedding_dimensions ?? null) !== null) return null;
  return '这个模型没有设置“文本向量声明维度”，暂时不能用于知识库。请在模型配置里填写后保存'
    + (measured !== undefined ? `（测试连接检测到向量维度 ${measured}，编辑页里点“填入”即可）。` : '（先测试连接，平台会检测并提示向量维度）。');
}

/** Visible only on a container installation once the knowledge engine is prepared. */
export function KnowledgeSetupCard({ selected, client = setupClient, checkHealth = healthy, waitOptions }: {
  selected?: MetadataRecord<ModelConfiguration>;
  client?: KnowledgeSetupClient;
  checkHealth?: () => Promise<boolean>;
  waitOptions?: { sleep?: (ms: number) => Promise<void>; now?: () => number; timeoutMs?: number };
}) {
  const [state, setState] = useState<KnowledgeSetupState>();
  const [hasKey, setHasKey] = useState(false);
  const [measured, setMeasured] = useState<number>();
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [phase, setPhase] = useState<'idle' | 'restarting' | 'timeout'>('idle');
  const alive = useRef(true);
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);
  const load = useCallback(() => { client.state().then(value => { if (alive.current) setState(value); }, () => { if (alive.current) setState({ state: 'unavailable', model: null }); }); }, [client]);
  useEffect(load, [load]);
  const target = selected && selected.configuration.type === 'Embedding' && !selected.disabled ? selected : undefined;
  useEffect(() => {
    setHasKey(false);
    if (!target || state?.state !== 'ready') return;
    let live = true;
    credentials.state(target as unknown as CredentialTarget).then(value => { if (live) setHasKey(value.status === 'available'); }, () => undefined);
    return () => { live = false; };
  }, [target?.id, target?.revision, state?.state]);

  const missingDimensions = !!target && (target.configuration.embedding_dimensions ?? null) === null;
  useEffect(() => {
    setMeasured(undefined);
    if (!target || !missingDimensions || state?.state !== 'ready') return;
    let live = true;
    platform.http.request('/model-registry/' + target.id + '/connection-tests/qualification').then(value => {
      const test = readModelQualification(value, target).test;
      if (live && test?.status === 'passed') setMeasured(test.measured_dimensions);
    }, () => undefined);
    return () => { live = false; };
  }, [target?.id, target?.revision, missingDimensions, state?.state]);

  async function confirm() {
    if (!target) return;
    setBusy(true); setError('');
    try {
      await client.enable(target.id);
      setConfirming(false); setPhase('restarting');
      const done = await waitForRestart(client, { health: checkHealth, ...waitOptions });
      if (!alive.current) return;
      if (done) { setState(done); setPhase('idle'); } else setPhase('timeout');
    } catch (reason) { if (alive.current) setError(reason instanceof Error ? reason.message : '启用没有完成'); }
    finally { if (alive.current) setBusy(false); }
  }

  if (phase !== 'idle') return <div className="knowledge-restarting" role="status"><h2>平台重启中…</h2>{phase === 'timeout' ? <Alert tone="amber">等待超过 3 分钟仍未恢复，请联系部署人员检查（abp status / abp logs platform）。</Alert> : <p>知识库配置已保存，平台正在重启，约 1 分钟，恢复后自动刷新。</p>}</div>;
  const view = setupCardView(state, target, hasKey);
  if (view === 'none' || !target && view === 'button') return null;
  if (view === 'enabled') return <Alert tone="green">知识库向量模型：{state?.model?.name ?? ''}（已启用）</Alert>;
  if (!target) return null;
  return <Card title="知识库向量模型" description="知识库用这个模型把文档转成向量，用于检索。">
    {missingDimensions && target && <Alert tone="amber">{setupDimensionsNotice(target.configuration, measured)}</Alert>}
    <Button disabled={missingDimensions} onClick={() => { setError(''); setConfirming(true); }}>设为知识库向量模型</Button>
    <Modal open={confirming} title="设为知识库向量模型" dismissible={!busy} onClose={() => setConfirming(false)} footer={<><Button variant="secondary" disabled={busy} onClick={() => setConfirming(false)}>取消</Button><Button busy={busy} onClick={() => void confirm()}>确认启用</Button></>}>
      <div className="stack">
        <p>将“{target.configuration.name}”设为知识库向量模型：</p>
        <ul>
          <li>知识库文档的内容会发送到该模型的地址（{target.configuration.endpoint}）。</li>
          <li>平台会重启，约 1 分钟，期间不能使用。</li>
          <li>启用后不能在页面上更换。</li>
        </ul>
        {error && <Alert tone="red">{error}</Alert>}
      </div>
    </Modal>
  </Card>;
}
