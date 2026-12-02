import { formatDateTime } from '../ui/datetime';
import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { createSiteAccount, deleteSiteAccount, listSiteAccounts, siteAccountErrors, updateSiteAccount, type SiteAccount } from '../data/site-accounts';
import { HttpResponseError } from '../data/contracts';
import { Alert, Button, Card, Empty, Field, Input, PageHeader, Skeleton, Table } from '../ui/components';

const messageOf = (reason: unknown) => {
  const code = reason instanceof HttpResponseError ? reason.code : undefined;
  return (code && siteAccountErrors[code]) || (reason instanceof Error ? reason.message : '操作失败');
};

interface Draft { label: string; site: string; username: string; password: string }
const empty: Draft = { label: '', site: '', username: '', password: '' };

/** The user's own site accounts: names and sites are listed; username and password are write-only. */
export function SiteAccountsPage() {
  const [accounts, setAccounts] = useState<SiteAccount[]>();
  const [error, setError] = useState('');
  const [editing, setEditing] = useState<SiteAccount | 'new'>();
  const [draft, setDraft] = useState<Draft>(empty);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const reload = useCallback(() => { listSiteAccounts().then(setAccounts, reason => setError(messageOf(reason))); }, []);
  useEffect(reload, [reload]);
  const open = (target: SiteAccount | 'new') => { setEditing(target); setError(''); setNotice(''); setDraft(target === 'new' ? empty : { ...empty, label: target.label, site: target.site }); };
  async function save(event: FormEvent) {
    event.preventDefault();
    if (!editing || busy) return;
    setBusy(true); setError('');
    try {
      if (editing === 'new') await createSiteAccount(draft);
      else await updateSiteAccount(editing.id, draft);
      setNotice('已保存'); setEditing(undefined); setDraft(empty); reload();
    } catch (reason) { setError(messageOf(reason)); } finally { setBusy(false); }
  }
  async function remove(account: SiteAccount) {
    if (!window.confirm('删除站点账号「' + account.label + '」？账号和密码将一并清除。')) return;
    try { await deleteSiteAccount(account.id); setNotice('已删除'); reload(); } catch (reason) { setError(messageOf(reason)); }
  }
  const editingExisting = editing && editing !== 'new';
  return <div>
    <PageHeader title="站点账号" description="保存你自己的网站账号，供智能体在浏览器中为你登录；账号和密码加密保存，只供你本人的对话使用，不会发给模型，也不会再显示。" actions={<Button onClick={() => open('new')}>添加站点账号</Button>} />
    {error && <Alert tone="red">{error}</Alert>}
    {notice && <Alert tone="green">{notice}</Alert>}
    {editing && <Card title={editingExisting ? '修改站点账号' : '添加站点账号'}>
      <form onSubmit={event => void save(event)}>
        <Field label="名称" required><Input aria-label="名称" value={draft.label} maxLength={80} onChange={event => setDraft({ ...draft, label: event.target.value })} /></Field>
        <Field label="站点" required hint="填写域名，其子域也可使用，例如 example.com"><Input aria-label="站点" value={draft.site} onChange={event => setDraft({ ...draft, site: event.target.value })} /></Field>
        <Field label="账号" required={!editingExisting} hint={editingExisting ? '已保存；留空表示不修改' : undefined}><Input aria-label="账号" autoComplete="off" value={draft.username} placeholder={editingExisting ? '已保存' : ''} onChange={event => setDraft({ ...draft, username: event.target.value })} /></Field>
        <Field label="密码" required={!editingExisting} hint={editingExisting ? '已保存；留空表示不修改，保存后不会再显示' : '保存后不会再显示'}><Input aria-label="密码" type="password" autoComplete="new-password" value={draft.password} placeholder={editingExisting ? '已保存' : ''} onChange={event => setDraft({ ...draft, password: event.target.value })} /></Field>
        <Button type="submit" busy={busy}>保存</Button> <Button variant="secondary" type="button" onClick={() => { setEditing(undefined); setDraft(empty); }}>取消</Button>
      </form>
    </Card>}
    {!accounts && !error ? <Skeleton /> : accounts && (accounts.length === 0 ? <Empty title="还没有站点账号" /> : <Table rows={accounts} rowKey={row => row.id} columns={[
      { key: 'label', title: '名称', render: row => row.label },
      { key: 'site', title: '站点', render: row => row.site },
      { key: 'credentials', title: '账号与密码', render: () => '已保存' },
      { key: 'updated', title: '更新时间', render: row => formatDateTime(row.updatedAt) },
      { key: 'actions', title: '操作', render: row => <span><Button variant="secondary" onClick={() => open(row)}>修改</Button> <Button variant="secondary" onClick={() => void remove(row)}>删除</Button></span> },
    ]} />)}
  </div>;
}
