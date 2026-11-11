import { useEffect, useState } from 'react';
import { accountName } from '../data/account-labels';
import { securityDirectory, type PersonItem } from '../data/security-directory';
import { platform } from '../data/service';
import { Alert, Button, Input } from '../ui/components';
import { useAccountLabels } from '../ui/use-account-labels';

export interface PickerOption { id: string; label: string; detail?: string }

const personOption = (item: PersonItem): PickerOption => ({
  id: item.platform_user_id,
  label: item.name ?? item.username ?? item.platform_user_id.slice(0, 8),
  detail: [item.username, item.organizations.map(org => org.organization_name + '/' + org.unit_name).join('、')].filter(Boolean).join(' · '),
});

let rolesRead: Promise<PickerOption[]> | undefined;
/** Business roles by name; one read per page load is enough for a picker. */
export function readBusinessRoles(): Promise<PickerOption[]> {
  rolesRead ??= platform.http.list('business-roles').then(rows => rows.map(row => ({ id: row.id, label: row.name })));
  rolesRead.catch(() => { rolesRead = undefined; });
  return rolesRead;
}

function useBusinessRoles(): PickerOption[] | undefined {
  const [roles, setRoles] = useState<PickerOption[]>();
  useEffect(() => { let live = true; readBusinessRoles().then(value => { if (live) setRoles(value); }).catch(() => { if (live) setRoles([]); }); return () => { live = false; }; }, []);
  return roles;
}

export const roleNames = (ids: readonly string[], roles: readonly PickerOption[] | undefined) =>
  ids.map(id => roles?.find(role => role.id === id)?.label ?? '角色 ' + id.slice(0, 8));

export function RoleNames({ ids }: { ids: readonly string[] }) {
  const roles = useBusinessRoles();
  return <>{roleNames(ids, roles).join('、') || '无'}</>;
}

function Chosen({ ids, name, detail, disabled, onRemove }: { ids: readonly string[]; name: (id: string) => string; detail: (id: string) => string | undefined; disabled: boolean; onRemove: (id: string) => void }) {
  if (!ids.length) return <p className="muted">尚未选择。</p>;
  return <ul>{ids.map(id => <li key={id}><strong>{name(id)}</strong>{detail(id) && <small className="muted"> · {detail(id)}</small>}{' '}<Button variant="ghost" disabled={disabled} onClick={() => onRemove(id)}>移除</Button></li>)}</ul>;
}

function Results({ options, chosen, disabled, onAdd }: { options: readonly PickerOption[]; chosen: readonly string[]; disabled: boolean; onAdd: (option: PickerOption) => void }) {
  const open = options.filter(option => !chosen.includes(option.id));
  if (!open.length) return <p className="muted">没有可添加的结果。</p>;
  return <ul>{open.map(option => <li key={option.id}>{option.label}{option.detail && <small className="muted"> · {option.detail}</small>}{' '}<Button variant="secondary" disabled={disabled} onClick={() => onAdd(option)}>添加</Button></li>)}</ul>;
}

/** Multi-select of enabled people by name; stored value is still the platform user id. */
export function PeoplePicker({ ids, onChange, disabled = false, label }: { ids: readonly string[]; onChange: (ids: string[]) => void; disabled?: boolean; label: string }) {
  const labels = useAccountLabels(ids.slice(0, 10), ids.length > 0);
  const [known, setKnown] = useState<Record<string, PickerOption>>({});
  const [query, setQuery] = useState(''), [results, setResults] = useState<PickerOption[]>([]), [error, setError] = useState(''), [busy, setBusy] = useState(false);
  const search = async () => {
    setBusy(true); setError('');
    try {
      const page = await securityDirectory.people({ query: query.trim() || undefined, status: 'enabled', limit: 20, offset: 0 });
      const options = page.items.map(personOption);
      setResults(options); setKnown(current => ({ ...current, ...Object.fromEntries(options.map(option => [option.id, option])) }));
    } catch (reason) { setError(reason instanceof Error ? reason.message : '人员读取失败'); }
    finally { setBusy(false); }
  };
  useEffect(() => { void search(); }, []);
  return <div className="stack">
    <Chosen ids={ids} disabled={disabled} name={id => known[id]?.label ?? accountName(id, labels)} detail={id => known[id]?.detail} onRemove={id => onChange(ids.filter(item => item !== id))} />
    <div className="actions"><Input aria-label={label + '搜索'} placeholder="按姓名、账号或组织搜索" value={query} disabled={disabled} onChange={event => setQuery(event.target.value)} /><Button variant="secondary" disabled={disabled || busy} onClick={() => void search()}>搜索</Button></div>
    {error && <Alert tone="red">{error}</Alert>}
    <Results options={results} chosen={ids} disabled={disabled} onAdd={option => { setKnown(current => ({ ...current, [option.id]: option })); onChange([...ids, option.id]); }} />
  </div>;
}

/** Multi-select of existing business roles by name. */
export function RolePicker({ ids, onChange, disabled = false, label }: { ids: readonly string[]; onChange: (ids: string[]) => void; disabled?: boolean; label: string }) {
  const roles = useBusinessRoles();
  const [query, setQuery] = useState('');
  const shown = (roles ?? []).filter(role => role.label.toLowerCase().includes(query.trim().toLowerCase()));
  return <div className="stack">
    <Chosen ids={ids} disabled={disabled} name={id => roleNames([id], roles)[0]} detail={() => undefined} onRemove={id => onChange(ids.filter(item => item !== id))} />
    <Input aria-label={label + '搜索'} placeholder="按角色名称搜索" value={query} disabled={disabled} onChange={event => setQuery(event.target.value)} />
    {roles === undefined ? <p className="muted">读取中…</p> : <Results options={shown} chosen={ids} disabled={disabled} onAdd={option => onChange([...ids, option.id])} />}
  </div>;
}
