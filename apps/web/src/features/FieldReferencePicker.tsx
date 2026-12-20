import { useEffect, useState } from 'react';
import { DataSpaceClient, type DataTable } from '../data/data-spaces';
import { Field, Select } from '../ui/components';

/** The structured validation text with `reference` set or removed (other constraints kept). */
export function withReference(validation: string, reference: { table_id: string; field: string } | null): string {
  let value: Record<string, unknown> = {};
  try { const parsed: unknown = validation.trim() ? JSON.parse(validation) : {}; if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) value = parsed as Record<string, unknown>; } catch { value = {}; }
  const next: Record<string, unknown> = { ...value };
  delete next.reference;
  if (reference) next.reference = reference;
  return Object.keys(next).length ? JSON.stringify(next) : '';
}

export function referenceOf(validation: string): { table_id: string; field: string } | null {
  try { const parsed = JSON.parse(validation) as { reference?: { table_id?: unknown; field?: unknown } }; const r = parsed?.reference; return r && typeof r.table_id === 'string' && typeof r.field === 'string' ? { table_id: r.table_id, field: r.field } : null; } catch { return null; }
}

/** 业务字段 → 引用资料库字段: the value must be one of the table's active records. */
export function FieldReferencePicker({ validation, disabled, onChange }: { validation: string; disabled?: boolean; onChange(next: string): void }) {
  const [tables, setTables] = useState<(DataTable & { spaceName: string })[]>([]);
  useEffect(() => {
    let live = true;
    const client = new DataSpaceClient();
    client.spaces().then(list => Promise.all(list.map(space => client.space(space.id)))).then(details => {
      if (live) setTables(details.flatMap(space => space.tables.filter(table => !table.linked).map(table => ({ ...table, spaceName: space.name }))));
    }).catch(() => undefined);
    return () => { live = false; };
  }, []);
  const current = referenceOf(validation);
  const table = tables.find(row => row.id === current?.table_id);
  return <Field label="引用资料库字段" hint="填写时从该数据表的有效记录中选择，提交时校验取值存在；智能体可先查询资料库再填写">
    <div className="actions">
      <Select aria-label="引用的数据表" disabled={disabled} value={current?.table_id ?? ''} onChange={event => {
        const next = tables.find(row => row.id === event.target.value);
        const first = next?.fields.find(f => f.active);
        onChange(withReference(validation, next && first ? { table_id: next.id, field: first.key } : null));
      }}>
        <option value="">不引用</option>
        {tables.map(row => <option key={row.id} value={row.id}>{row.spaceName} / {row.name}</option>)}
      </Select>
      {table && <Select aria-label="引用的字段" disabled={disabled} value={current?.field ?? ''} onChange={event => onChange(withReference(validation, { table_id: table.id, field: event.target.value }))}>
        {table.fields.filter(f => f.active).map(f => <option key={f.key} value={f.key}>{f.label}</option>)}
      </Select>}
    </div>
  </Field>;
}
