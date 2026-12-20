import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  DataSpaceClient, IMPORT_MAX_BYTES, accessLabels, displayValue, fieldBodyLabel, fieldTypes, fileBase64, viaLabels,
  type DataRow, type DataTable, type FieldDraft, type FieldType, type HistoryEntry, type ImportResult, type LinkWrite, type TableField,
} from '../data/data-spaces';
import { kindLabels, listDatasets, type DatasetRecord } from '../data/datasets';
import { formatDateTime } from '../ui/datetime';
import { Alert, Badge, Button, Card, Checkbox, Empty, Field, Input, Modal, PageHeader, Select, Skeleton, Table, Tabs, Textarea } from '../ui/components';
import { Link, navigate } from '../ui/router';
import { useRuntimeRead } from './RuntimeInteraction';

const client = new DataSpaceClient();
const message = (error: unknown) => (error instanceof Error ? error.message : '操作失败');
const PAGE = 20;

export { accessLabels };

/** 资源中心 → 资料库: data spaces that agents assemble; their tables hold platform-kept records. */
export function DataSpaceList() {
  const read = useCallback(() => client.spaces(), []);
  const state = useRuntimeRead(read);
  const [creating, setCreating] = useState(false);
  const rows = state.data ?? [];
  return <div className="stack">
    <PageHeader title="资料库" description="按业务需要建立数据表并维护记录；装配到智能体后，可以在对话中查询、新增和修改（修改需本人确认）。" actions={<Button onClick={() => setCreating(true)}>新建资料库</Button>} />
    {state.error && <Alert tone="red">{state.error}</Alert>}
    {state.loading && !state.data ? <Skeleton /> : <Card>
      {rows.length ? <Table caption="资料库" rows={rows} rowKey={row => row.id} columns={[
        { key: 'name', title: '名称', render: row => <Link href={'/resources/data-spaces/' + row.id}>{row.name}</Link> },
        { key: 'description', title: '说明', render: row => row.description || '—' },
        { key: 'tables', title: '数据表', render: row => row.tableCount },
        { key: 'updated', title: '更新时间', render: row => formatDateTime(row.updatedAt) },
      ]} /> : <Empty title="还没有资料库" description="新建一个资料库，再在里面建数据表或从 Excel/CSV 导入。" action={<Button onClick={() => setCreating(true)}>新建资料库</Button>} />}
    </Card>}
    <SpaceDialog open={creating} onClose={() => setCreating(false)} onSaved={space => navigate('/resources/data-spaces/' + space.id)} />
  </div>;
}

function SpaceDialog({ open, onClose, onSaved, initial }: { open: boolean; onClose(): void; onSaved(space: { id: string }): void; initial?: { id: string; name: string; description: string } }) {
  const [name, setName] = useState(initial?.name ?? ''), [description, setDescription] = useState(initial?.description ?? '');
  const [busy, setBusy] = useState(false), [error, setError] = useState('');
  useEffect(() => { if (open) { setName(initial?.name ?? ''); setDescription(initial?.description ?? ''); setError(''); } }, [open, initial]);
  const save = async () => {
    if (!name.trim() || busy) return;
    setBusy(true); setError('');
    try { onSaved(initial ? await client.updateSpace(initial.id, name.trim(), description) : await client.createSpace(name.trim(), description)); onClose(); }
    catch (reason) { setError(message(reason)); } finally { setBusy(false); }
  };
  return <Modal open={open} title={initial ? '编辑资料库' : '新建资料库'} onClose={onClose} footer={<><Button variant="secondary" onClick={onClose}>取消</Button><Button busy={busy} disabled={!name.trim()} onClick={() => void save()}>保存</Button></>}>
    <Field label="名称" required><Input value={name} maxLength={80} onChange={event => setName(event.target.value)} placeholder="例如：采购资料" /></Field>
    <Field label="说明"><Textarea value={description} maxLength={2000} onChange={event => setDescription(event.target.value)} /></Field>
    {error && <Alert tone="red">{error}</Alert>}
  </Modal>;
}

export function DataSpaceDetail({ id }: { id: string }) {
  const read = useCallback(() => client.space(id), [id]);
  const state = useRuntimeRead(read);
  const [dialog, setDialog] = useState<'' | 'table' | 'import' | 'edit' | 'link'>('');
  const [error, setError] = useState('');
  const space = state.data;
  const archive = async () => {
    if (!space || !window.confirm('归档后资料库及其中的数据表不再出现在列表和智能体中，已有数据保留。确定归档？')) return;
    try { await client.archiveSpace(space.id); navigate('/resources/data-spaces'); } catch (reason) { setError(message(reason)); }
  };
  if (!space) return state.error ? <Alert tone="red">{state.error}</Alert> : <Skeleton />;
  return <div className="stack">
    <PageHeader title={space.name} description={space.description || '资料库'} actions={<>
      <Button onClick={() => setDialog('table')}>新建数据表</Button>
      <Button variant="secondary" onClick={() => setDialog('import')}>从文件导入建表</Button>
      <Button variant="secondary" onClick={() => setDialog('link')}>关联数据集</Button>
      <Button variant="secondary" onClick={() => setDialog('edit')}>编辑</Button>
      <Button variant="ghost" onClick={() => void archive()}>归档</Button>
    </>} />
    <p><Link href="/resources/data-spaces">返回资料库列表</Link></p>
    {error && <Alert tone="red">{error}</Alert>}
    <Card title="数据表">
      {space.tables.length ? <Table caption="数据表" rows={space.tables} rowKey={row => row.id} columns={[
        { key: 'name', title: '名称', render: row => <Link href={'/resources/data-tables/' + row.id}>{row.name}</Link> },
        { key: 'fields', title: '字段', render: row => row.fields.filter(f => f.active).map(f => f.label).join('、') },
        { key: 'identity', title: '唯一标识', render: row => row.identity.join('、') || '—' },
        { key: 'rows', title: '记录数', render: row => row.rowCount ?? '—' },
        { key: 'via', title: '创建方式', render: row => <Badge tone={row.createdVia === 'conversation' ? 'green' : 'blue'}>{viaLabels[row.createdVia] ?? row.createdVia}</Badge> },
        { key: 'updated', title: '更新时间', render: row => formatDateTime(row.updatedAt) },
      ]} /> : <Empty title="还没有数据表" description="新建数据表，或从 Excel/CSV 文件导入；装配了“可建表”权限的智能体也可以在对话中提出建表。" />}
    </Card>
    <TableDialog open={dialog === 'table'} spaceId={space.id} onClose={() => setDialog('')} onSaved={table => navigate('/resources/data-tables/' + table.id)} />
    <ImportDialog open={dialog === 'import'} spaceId={space.id} onClose={() => setDialog('')} onDone={result => { if (result.table) navigate('/resources/data-tables/' + result.table.id); }} />
    <SpaceDialog open={dialog === 'edit'} initial={space} onClose={() => setDialog('')} onSaved={() => state.reload()} />
    <LinkDialog open={dialog === 'link'} spaceId={space.id} onClose={() => setDialog('')} onSaved={table => navigate('/resources/data-tables/' + table.id)} />
  </div>;
}

const emptyField = (): FieldDraft => ({ label: '', type: 'text', enumValues: [], required: false, description: '', active: true });
const draftOf = (field: TableField): FieldDraft => ({ key: field.key, label: field.label, type: field.type, enumValues: field.enumValues, required: field.required, description: field.description, active: field.active });

/** Fields editor: existing fields keep their key and type; new fields may be added; nothing is removed. */
export function FieldsEditor({ fields, identity, onChange, onIdentity }: { fields: FieldDraft[]; identity: string[]; onChange(fields: FieldDraft[]): void; onIdentity(identity: string[]): void }) {
  const set = (index: number, patch: Partial<FieldDraft>) => onChange(fields.map((f, i) => (i === index ? { ...f, ...patch } : f)));
  return <div className="stack">
    <Table caption="字段" rows={fields.map((f, index) => ({ f, index }))} rowKey={row => String(row.index)} columns={[
      { key: 'label', title: '字段名', render: ({ f, index }) => <Input aria-label={'字段名 ' + (index + 1)} value={f.label} maxLength={40} onChange={event => set(index, { label: event.target.value })} /> },
      { key: 'type', title: '类型', render: ({ f, index }) => <Select aria-label={'类型 ' + (index + 1)} value={f.type} disabled={!!f.key} onChange={event => set(index, { type: event.target.value as FieldType })}>{fieldTypes.map(t => <option key={t.value} value={t.value}>{t.label}</option>)}</Select> },
      { key: 'enum', title: '可选值（逗号分隔）', render: ({ f, index }) => f.type === 'enum' ? <Input aria-label={'可选值 ' + (index + 1)} value={f.enumValues.join('，')} onChange={event => set(index, { enumValues: event.target.value.split(/[,，、]/).map(v => v.trim()).filter(Boolean) })} /> : '—' },
      { key: 'required', title: '必填', render: ({ f, index }) => <Checkbox label="必填" checked={f.required} onChange={event => set(index, { required: event.target.checked })} /> },
      { key: 'identity', title: '唯一标识', render: ({ f }) => <Checkbox label="唯一" disabled={!f.label.trim() || !f.active} checked={identity.includes(f.label)} onChange={event => onIdentity(event.target.checked ? [...identity, f.label].slice(0, 3) : identity.filter(x => x !== f.label))} /> },
      { key: 'active', title: '状态', render: ({ f, index }) => f.key ? <Checkbox label="启用" checked={f.active} onChange={event => set(index, { active: event.target.checked })} /> : <Button variant="ghost" onClick={() => onChange(fields.filter((_, i) => i !== index))}>移除</Button> },
    ]} />
    <p><Button variant="secondary" onClick={() => onChange([...fields, emptyField()])}>增加字段</Button></p>
    <p className="muted">字段只能增加、改名或停用，不能删除或改类型；“唯一标识”用于查重和在对话中定位要修改的记录（最多 3 个字段）。</p>
  </div>;
}

function TableDialog({ open, spaceId, onClose, onSaved }: { open: boolean; spaceId: string; onClose(): void; onSaved(table: DataTable): void }) {
  const [name, setName] = useState(''), [description, setDescription] = useState('');
  const [fields, setFields] = useState<FieldDraft[]>([emptyField()]), [identity, setIdentity] = useState<string[]>([]);
  const [busy, setBusy] = useState(false), [error, setError] = useState('');
  useEffect(() => { if (open) { setName(''); setDescription(''); setFields([emptyField()]); setIdentity([]); setError(''); } }, [open]);
  const valid = name.trim() && fields.length && fields.every(f => f.label.trim() && (f.type !== 'enum' || f.enumValues.length));
  const save = async () => {
    if (!valid || busy) return; setBusy(true); setError('');
    try { onSaved(await client.createTable(spaceId, name.trim(), description, fields, identity.filter(x => fields.some(f => f.label === x)))); onClose(); }
    catch (reason) { setError(message(reason)); } finally { setBusy(false); }
  };
  return <Modal open={open} width={960} title="新建数据表" onClose={onClose} footer={<><Button variant="secondary" onClick={onClose}>取消</Button><Button busy={busy} disabled={!valid} onClick={() => void save()}>保存</Button></>}>
    <Field label="表名" required><Input value={name} maxLength={80} onChange={event => setName(event.target.value)} placeholder="例如：供应目录" /></Field>
    <Field label="用途说明" hint="智能体会参考说明判断何时使用这张表"><Textarea value={description} maxLength={2000} onChange={event => setDescription(event.target.value)} /></Field>
    <FieldsEditor fields={fields} identity={identity} onChange={setFields} onIdentity={setIdentity} />
    {error && <Alert tone="red">{error}</Alert>}
  </Modal>;
}

function ImportDialog({ open, spaceId, tableId, onClose, onDone }: { open: boolean; spaceId?: string; tableId?: string; onClose(): void; onDone(result: ImportResult): void }) {
  const [file, setFile] = useState<File>(), [name, setName] = useState(''), [mode, setMode] = useState<'append' | 'upsert'>('append');
  const [busy, setBusy] = useState(false), [error, setError] = useState(''), [result, setResult] = useState<ImportResult>();
  useEffect(() => { if (open) { setFile(undefined); setName(''); setError(''); setResult(undefined); } }, [open]);
  const run = async () => {
    if (!file || busy) return;
    if (file.size > IMPORT_MAX_BYTES) { setError('文件超过 700 KB，请拆分后导入'); return; }
    setBusy(true); setError('');
    try {
      const content = await fileBase64(file);
      const done = tableId ? await client.importRows(tableId, file.name, content, mode) : await client.createTableFromFile(spaceId ?? '', file.name, content, name.trim() || undefined);
      setResult(done); onDone(done);
    } catch (reason) { setError(message(reason)); } finally { setBusy(false); }
  };
  return <Modal open={open} title={tableId ? '导入记录' : '从文件导入建表'} onClose={onClose} footer={<><Button variant="secondary" onClick={onClose}>{result ? '关闭' : '取消'}</Button>{!result && <Button busy={busy} disabled={!file} onClick={() => void run()}>导入</Button>}</>}>
    <Field label="文件" hint="支持 .xlsx 与 .csv，第一行为列名（xlsx 读取第一个有数据的工作表），不超过 700 KB、10000 行"><input type="file" accept=".xlsx,.csv" onChange={event => setFile(event.target.files?.[0])} /></Field>
    {!tableId && <Field label="表名" hint="默认用文件名；字段类型按内容自动判断，导入后可以修改"><Input value={name} maxLength={80} onChange={event => setName(event.target.value)} /></Field>}
    {tableId && <Field label="方式"><Select value={mode} onChange={event => setMode(event.target.value as 'append' | 'upsert')}><option value="append">全部新增</option><option value="upsert">按唯一标识更新已有记录，其余新增</option></Select></Field>}
    {result && <Alert tone={result.failed ? 'amber' : 'green'} title={`新增 ${result.inserted} 条，更新 ${result.updated} 条，失败 ${result.failed} 条`}>
      {!!result.ignoredColumns.length && <p>未匹配的列已忽略：{result.ignoredColumns.join('、')}</p>}
      {result.failures.slice(0, 10).map(f => <p key={f.row}>第 {f.row} 行：{f.reason}</p>)}
    </Alert>}
    {error && <Alert tone="red">{error}</Alert>}
  </Modal>;
}

export function DataTableDetail({ id }: { id: string }) {
  const read = useCallback(() => client.table(id), [id]);
  const state = useRuntimeRead(read);
  const [tab, setTab] = useState('rows');
  const table = state.data;
  if (!table) return state.error ? <Alert tone="red">{state.error}</Alert> : <Skeleton />;
  return <div className="stack">
    <PageHeader title={table.name} description={table.description || '数据表'} />
    <p><Link href={'/resources/data-spaces/' + table.spaceId}>返回资料库</Link> · 修订 {table.revision} · 创建方式：{viaLabels[table.createdVia] ?? table.createdVia}{table.linked ? ' · 关联外部数据源' : ''}</p>
    <Tabs tabs={[{ id: 'rows', label: '记录' }, { id: 'fields', label: '字段' }, { id: 'history', label: '变更历史' }, { id: 'link', label: '对接数据源' }]} value={tab} onChange={setTab} />
    {tab === 'rows' && <RowsPanel table={table} />}
    {tab === 'fields' && <FieldsPanel table={table} onSaved={() => state.reload()} />}
    {tab === 'history' && <HistoryPanel table={table} />}
    {tab === 'link' && <LinkPanel table={table} onSaved={() => state.reload()} />}
  </div>;
}

function RowsPanel({ table }: { table: DataTable }) {
  const fields = useMemo(() => table.fields.filter(f => f.active), [table]);
  const [search, setSearch] = useState(''), [applied, setApplied] = useState(''), [inactive, setInactive] = useState(false), [page, setPage] = useState(0);
  const [data, setData] = useState<{ total: number; rows: DataRow[] }>(), [error, setError] = useState('');
  const [editing, setEditing] = useState<DataRow | 'new'>(), [importing, setImporting] = useState(false);
  const generation = useRef(0);
  const load = useCallback(() => {
    const mine = ++generation.current;
    client.rows(table.id, { search: applied || undefined, include_inactive: inactive, limit: PAGE, offset: page * PAGE })
      .then(next => { if (mine === generation.current) { setData(next); setError(''); } }, reason => { if (mine === generation.current) setError(message(reason)); });
  }, [table.id, applied, inactive, page]);
  useEffect(load, [load]);
  const toggle = async (row: DataRow) => {
    try { await client.updateRow(table.id, row.id, row.version, undefined, row.state === 'active' ? 'inactive' : 'active'); load(); } catch (reason) { setError(message(reason)); }
  };
  const pages = Math.max(1, Math.ceil((data?.total ?? 0) / PAGE));
  return <Card actions={!table.linked && <><Button onClick={() => setEditing('new')}>新增记录</Button><Button variant="secondary" onClick={() => setImporting(true)}>导入</Button></>}>
    <div className="filter-bar">
      <Input aria-label="查找" placeholder="在全部字段中查找" value={search} onChange={event => setSearch(event.target.value)} onKeyDown={event => { if (event.key === 'Enter') { setPage(0); setApplied(search.trim()); } }} />
      <Button variant="secondary" onClick={() => { setPage(0); setApplied(search.trim()); }}>查找</Button>
      <Checkbox label="显示已停用" checked={inactive} onChange={event => { setPage(0); setInactive(event.target.checked); }} />
    </div>
    {table.linked && <Alert>这张表关联外部数据源，记录在数据源中维护；可在对话中按配置写入。</Alert>}
    {error && <Alert tone="red">{error}</Alert>}
    {!data ? <Skeleton /> : <>
      <Table caption="记录" rows={data.rows} rowKey={row => row.id} columns={[
        ...fields.map(f => ({ key: f.key, title: f.label, render: (row: DataRow) => displayValue(row.values[f.key]) })),
        { key: '_state', title: '状态', render: (row: DataRow) => <Badge tone={row.state === 'active' ? 'green' : 'muted'}>{row.state === 'active' ? '有效' : '已停用'}</Badge> },
        ...(table.linked ? [] : [{ key: '_ops', title: '操作', render: (row: DataRow) => <><Button variant="ghost" disabled={row.state !== 'active'} onClick={() => setEditing(row)}>编辑</Button><Button variant="ghost" onClick={() => void toggle(row)}>{row.state === 'active' ? '停用' : '恢复'}</Button></> }]),
      ]} />
      <nav className="pagination" aria-label="分页"><span className="muted">共 {data.total} 条</span><Button variant="secondary" disabled={page <= 0} onClick={() => setPage(p => p - 1)}>上一页</Button><span>{page + 1} / {pages}</span><Button variant="secondary" disabled={page + 1 >= pages} onClick={() => setPage(p => p + 1)}>下一页</Button></nav>
    </>}
    <RowDialog table={table} row={editing} onClose={() => setEditing(undefined)} onSaved={load} />
    <ImportDialog open={importing} tableId={table.id} onClose={() => setImporting(false)} onDone={load} />
  </Card>;
}

function RowDialog({ table, row, onClose, onSaved }: { table: DataTable; row?: DataRow | 'new'; onClose(): void; onSaved(): void }) {
  const fields = useMemo(() => table.fields.filter(f => f.active), [table]);
  const [values, setValues] = useState<Record<string, string>>({}), [busy, setBusy] = useState(false), [error, setError] = useState('');
  useEffect(() => {
    setError('');
    setValues(row && row !== 'new' ? Object.fromEntries(fields.map(f => [f.key, inputValue(f, row.values[f.key])])) : {});
  }, [row, fields]);
  const save = async () => {
    if (busy || !row) return; setBusy(true); setError('');
    const body = Object.fromEntries(fields.map(f => [f.key, values[f.key] === undefined || values[f.key] === '' ? null : values[f.key]]));
    try { if (row === 'new') await client.addRow(table.id, body); else await client.updateRow(table.id, row.id, row.version, body); onSaved(); onClose(); }
    catch (reason) { setError(message(reason)); } finally { setBusy(false); }
  };
  return <Modal open={!!row} title={row === 'new' ? '新增记录' : '编辑记录'} onClose={onClose} footer={<><Button variant="secondary" onClick={onClose}>取消</Button><Button busy={busy} onClick={() => void save()}>保存</Button></>}>
    {fields.map(f => <Field key={f.key} label={f.label} required={f.required} hint={f.description || fieldBodyLabel(f.type)}>
      {f.type === 'enum' ? <Select value={values[f.key] ?? ''} onChange={event => setValues(v => ({ ...v, [f.key]: event.target.value }))}><option value="">（空）</option>{f.enumValues.map(v => <option key={v} value={v}>{v}</option>)}</Select>
        : f.type === 'boolean' ? <Select value={values[f.key] ?? ''} onChange={event => setValues(v => ({ ...v, [f.key]: event.target.value }))}><option value="">（空）</option><option value="是">是</option><option value="否">否</option></Select>
        : <Input type={f.type === 'date' ? 'date' : f.type === 'datetime' ? 'datetime-local' : 'text'} inputMode={f.type === 'integer' || f.type === 'decimal' ? 'decimal' : undefined} value={values[f.key] ?? ''} onChange={event => setValues(v => ({ ...v, [f.key]: event.target.value }))} />}
    </Field>)}
    {error && <Alert tone="red">{error}</Alert>}
  </Modal>;
}

function inputValue(field: TableField, value: unknown): string {
  if (value === null || value === undefined) return '';
  if (field.type === 'boolean') return value ? '是' : '否';
  if (field.type === 'datetime') return String(value).replace(' ', 'T');
  return String(value);
}

function FieldsPanel({ table, onSaved }: { table: DataTable; onSaved(): void }) {
  const [name, setName] = useState(table.name), [description, setDescription] = useState(table.description);
  const [fields, setFields] = useState<FieldDraft[]>(table.fields.map(draftOf)), [identity, setIdentity] = useState(table.identity);
  const [busy, setBusy] = useState(false), [error, setError] = useState(''), [notice, setNotice] = useState('');
  const save = async () => {
    if (busy) return; setBusy(true); setError(''); setNotice('');
    try { await client.updateTable(table.id, table.revision, name.trim(), description, fields, identity); setNotice('已保存'); onSaved(); }
    catch (reason) { setError(message(reason)); } finally { setBusy(false); }
  };
  const archive = async () => {
    if (!window.confirm('归档后这张表不再出现在资料库和智能体中，已有数据保留。确定归档？')) return;
    try { await client.archiveTable(table.id); navigate('/resources/data-spaces/' + table.spaceId); } catch (reason) { setError(message(reason)); }
  };
  return <Card actions={<><Button busy={busy} onClick={() => void save()}>保存字段</Button><Button variant="ghost" onClick={() => void archive()}>归档数据表</Button></>}>
    <Field label="表名" required><Input value={name} maxLength={80} onChange={event => setName(event.target.value)} /></Field>
    <Field label="用途说明"><Textarea value={description} maxLength={2000} onChange={event => setDescription(event.target.value)} /></Field>
    <FieldsEditor fields={fields} identity={identity} onChange={setFields} onIdentity={setIdentity} />
    {notice && <Alert tone="green">{notice}</Alert>}{error && <Alert tone="red">{error}</Alert>}
    {!!table.revisions.length && <p className="muted">字段修订：{table.revisions.map(r => `修订 ${r.revision}（${viaLabels[r.via] ?? r.via}，${formatDateTime(r.changedAt)}）`).join('；')}</p>}
  </Card>;
}

function HistoryPanel({ table }: { table: DataTable }) {
  const [rows, setRows] = useState<HistoryEntry[]>(), [error, setError] = useState('');
  useEffect(() => { client.history(table.id).then(setRows, reason => setError(message(reason))); }, [table.id]);
  const fields = table.fields.filter(f => f.active);
  if (error) return <Alert tone="red">{error}</Alert>;
  if (!rows) return <Skeleton />;
  return <Card title="最近 50 次变更">
    <Table caption="变更历史" rows={rows} rowKey={row => row.rowId + ':' + row.version} columns={[
      { key: 'at', title: '时间', render: row => formatDateTime(row.changedAt) },
      { key: 'via', title: '来源', render: row => viaLabels[row.via] ?? row.via },
      { key: 'version', title: '版本', render: row => row.version },
      { key: 'state', title: '状态', render: row => (row.state === 'active' ? '有效' : '已停用') },
      { key: 'values', title: '内容', render: row => fields.map(f => f.label + '：' + displayValue(row.values[f.key])).join('；') },
    ]} />
  </Card>;
}

function WriteEditor({ kind, value, onChange }: { kind: string; value: LinkWrite; onChange(next: LinkWrite): void }) {
  const rest = kind === 'rest_endpoint';
  const set = (action: 'create' | 'update', patch: Partial<{ method: string; path: string }>) => {
    const current = value[action] ?? { method: action === 'create' ? 'POST' : 'PATCH', path: '' };
    const next = { ...current, ...patch };
    onChange({ ...value, [action]: next.path ? next : undefined });
  };
  return <div className="stack">
    <Checkbox label="允许智能体在对话中写回数据源（用户确认后执行）" checked={value.enabled} onChange={event => onChange({ ...value, enabled: event.target.checked })} />
    {value.enabled && (rest ? <>
      <p className="muted">请求体为字段的 JSON（字段名用数据集的源字段名）；路径中的 {'{主键字段名}'} 会替换为记录的主键值。</p>
      {(['create', 'update'] as const).map(action => <div key={action} className="actions">
        <strong>{action === 'create' ? '新增接口' : '修改接口'}</strong>
        <Select aria-label={action + ' 方式'} value={value[action]?.method ?? (action === 'create' ? 'POST' : 'PATCH')} onChange={event => set(action, { method: event.target.value })}>
          {(action === 'create' ? ['POST', 'PUT'] : ['PATCH', 'PUT', 'POST']).map(m => <option key={m} value={m}>{m}</option>)}
        </Select>
        <Input aria-label={action + ' 路径'} placeholder={action === 'create' ? '/v1/suppliers' : '/v1/suppliers/{id}'} value={value[action]?.path ?? ''} onChange={event => set(action, { path: event.target.value.trim() })} />
      </div>)}
    </> : <p className="muted">新增写入一行；修改按主键更新，必须恰好影响一行，否则回滚。不支持在对话中停用外部记录。写入使用数据源的凭据，请确认该账号有写权限。</p>)}
  </div>;
}

function LinkDialog({ open, spaceId, onClose, onSaved }: { open: boolean; spaceId: string; onClose(): void; onSaved(table: DataTable): void }) {
  const [datasets, setDatasets] = useState<DatasetRecord[]>(), [datasetId, setDatasetId] = useState(''), [name, setName] = useState('');
  const [write, setWrite] = useState<LinkWrite>({ enabled: false }), [busy, setBusy] = useState(false), [error, setError] = useState('');
  useEffect(() => {
    if (!open) return;
    setDatasetId(''); setName(''); setWrite({ enabled: false }); setError('');
    listDatasets().then(setDatasets, reason => setError(message(reason)));
  }, [open]);
  const chosen = datasets?.find(d => d.id === datasetId);
  const save = async () => {
    if (!datasetId || busy) return; setBusy(true); setError('');
    try { onSaved(await client.linkTable(spaceId, datasetId, name.trim() || undefined, write.enabled ? write : null)); onClose(); }
    catch (reason) { setError(message(reason)); } finally { setBusy(false); }
  };
  return <Modal open={open} title="关联数据集" onClose={onClose} footer={<><Button variant="secondary" onClick={onClose}>取消</Button><Button busy={busy} disabled={!datasetId} onClick={() => void save()}>保存</Button></>}>
    <p className="muted">把已同步（落库）的数据集作为数据表：查询读取同步后的数据，字段来自数据集（敏感与受限字段不关联）。</p>
    <Field label="数据集" required><Select value={datasetId} onChange={event => setDatasetId(event.target.value)}><option value="">请选择</option>{(datasets ?? []).map(d => <option key={d.id} value={d.id}>{d.name}（{kindLabels[d.kind] ?? d.kind}）</option>)}</Select></Field>
    <Field label="表名" hint="默认用数据集名称"><Input value={name} maxLength={80} onChange={event => setName(event.target.value)} /></Field>
    {chosen && <WriteEditor kind={chosen.kind} value={write} onChange={setWrite} />}
    {error && <Alert tone="red">{error}</Alert>}
  </Modal>;
}

function LinkPanel({ table, onSaved }: { table: DataTable; onSaved(): void }) {
  const link = table.link as { kind?: string; dataset_id?: string; write?: LinkWrite | null } | null;
  const [write, setWrite] = useState<LinkWrite>(link?.write ?? { enabled: false }), [busy, setBusy] = useState(false), [error, setError] = useState(''), [notice, setNotice] = useState('');
  if (!link) return <Card title="对接数据源"><p className="muted">这张表的数据保存在平台中。要对接数据库或 API，请在资料库中“关联数据集”新建一张关联表。</p></Card>;
  const save = async () => {
    if (busy) return; setBusy(true); setError(''); setNotice('');
    try { await client.setLinkWrite(table.id, write.enabled ? write : null); setNotice('已保存'); onSaved(); } catch (reason) { setError(message(reason)); } finally { setBusy(false); }
  };
  return <Card title="对接数据源" actions={<Button busy={busy} onClick={() => void save()}>保存</Button>}>
    <p>关联数据集：<Link href={'/data-qa/datasets/' + link.dataset_id}>查看数据集</Link>（{kindLabels[link.kind as keyof typeof kindLabels] ?? link.kind}）。查询读取同步后的数据，写入成功后会自动排队同步一次。</p>
    <WriteEditor kind={link.kind ?? ''} value={write} onChange={setWrite} />
    {notice && <Alert tone="green">{notice}</Alert>}{error && <Alert tone="red">{error}</Alert>}
  </Card>;
}
