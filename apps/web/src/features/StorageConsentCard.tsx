import { useCallback, useState } from 'react';
import { consentText, loadConsent, personName, saveConsent } from '../data/dataset-sync';
import { useAccountLabels } from '../ui/use-account-labels';
import { formatDateTime } from '../ui/datetime';
import { Alert, Button, Card, Modal, Radio, Textarea } from '../ui/components';
import { useRuntimeRead } from './RuntimeInteraction';

/** 落库许可 of one data source: set by tenant members who may update the data source. */
export function StorageConsentCard({ sourceId, onChanged }: { sourceId: string; onChanged?: () => void }) {
  const read = useCallback(() => loadConsent(sourceId), [sourceId]);
  const state = useRuntimeRead(read);
  const [open, setOpen] = useState(false);
  const [allowed, setAllowed] = useState(true);
  const [note, setNote] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const consent = state.data;
  const setter = consent?.set_by ?? undefined;
  const labels = useAccountLabels(setter ? [setter] : [], !!setter);
  const submit = async () => {
    setBusy(true); setError('');
    try { await saveConsent(sourceId, allowed, note.trim()); setOpen(false); state.reload(); onChanged?.(); } catch (failure) { setError(failure instanceof Error ? failure.message : '保存失败'); } finally { setBusy(false); }
  };
  return <Card title="落库许可" actions={<Button variant="secondary" onClick={() => { setAllowed(consent?.allowed ?? true); setNote(consent?.note ?? ''); setOpen(true); }}>设置落库许可</Button>}>
    {state.error ? <Alert tone="red">{state.error}</Alert> : <p>{consentText(consent)}{consent?.set_at ? ' · ' + formatDateTime(consent.set_at) + ' · 设置人 ' + personName(consent.set_by, labels) : ''}{consent?.note ? ' · ' + consent.note : ''}</p>}
    <p className="muted">允许落库后，该数据源下的同步型数据集才能把数据保存到分析库；撤销会暂停全部同步，已落库数据按保留规则清理。</p>
    <Modal open={open} title="设置落库许可" onClose={() => setOpen(false)} footer={<><Button variant="secondary" onClick={() => setOpen(false)}>取消</Button><Button busy={busy} onClick={() => void submit()}>保存</Button></>}>
      {error && <Alert tone="red">{error}</Alert>}
      <Radio name="consent" label="允许落库" checked={allowed} onChange={() => setAllowed(true)} />
      <Radio name="consent" label="不允许（撤销并暂停该数据源的全部同步）" checked={!allowed} onChange={() => setAllowed(false)} />
      <Textarea value={note} maxLength={500} placeholder="说明（可选）" onChange={event => setNote(event.target.value)} />
    </Modal>
  </Card>;
}
