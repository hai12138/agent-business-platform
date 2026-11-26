import { useEffect, useState } from 'react';
import { loadDirectoryData } from '../data/organization-directory';
import { organizationTreeRows, type DirectoryData } from '../data/organization-tree';
import { pickerRows, toggleSelection } from '../data/org-picker';
import { subjectLabels, subjectsOf, type SubjectForm, type SubjectModel } from '../data/subjects';
import { Alert, Checkbox } from '../ui/components';
import { OrgTree, type OrgTreeRowView } from './OrgTree';

const flip = (set: ReadonlySet<string>, key: string) => { const next = new Set(set); if (next.has(key)) next.delete(key); else next.add(key); return next; };

/** Person, department (with descendants) and unit-leader subjects; the leader options need an instance. */
export function SubjectPicker({ form, onChange, disabled, allowLeader = true }: { form: SubjectForm; onChange: (next: SubjectForm, subjects: SubjectModel[]) => void; disabled?: boolean; allowLeader?: boolean }) {
  const [directory, setDirectory] = useState<DirectoryData>(), [error, setError] = useState('');
  const [collapsedPeople, setCollapsedPeople] = useState<ReadonlySet<string>>(new Set()), [collapsedUnits, setCollapsedUnits] = useState<ReadonlySet<string>>(new Set());
  useEffect(() => { let live = true; loadDirectoryData().then(value => { if (live) setDirectory(value); }).catch(reason => { if (live) setError(reason instanceof Error ? reason.message : '读取组织失败'); }); return () => { live = false; }; }, []);
  const set = (next: SubjectForm) => onChange(next, subjectsOf(next));
  const selected = new Set(form.persons);
  const personRows: OrgTreeRowView[] = (directory ? pickerRows(directory, '', collapsedPeople, selected) : []).map(row => ({
    key: row.key, kind: row.kind, label: row.label, code: row.kind === 'person' ? undefined : row.code, subtitle: row.kind === 'person' ? row.subtitle : undefined, depth: row.depth,
    hasChildren: row.hasChildren, expanded: row.expanded, muted: row.disabledPerson, tag: row.disabledPerson ? '已停用' : undefined, count: row.kind === 'person' ? undefined : row.count,
    check: { state: row.check, disabled: disabled || !row.selectable, label: row.label, onChange: next => set({ ...form, persons: [...toggleSelection(selected, row.personIds, next)] }) },
  }));
  const unitRows: OrgTreeRowView[] = (directory ? organizationTreeRows(directory, '', collapsedUnits) : []).map(node => ({
    key: node.key, kind: node.kind, label: node.name, code: node.code, depth: node.depth, hasChildren: node.hasChildren, expanded: node.expanded, count: node.memberCount,
    check: node.kind === 'unit' ? { state: form.units.includes(node.id) ? 'checked' as const : 'unchecked' as const, disabled: disabled || node.status !== 'enabled', label: node.name,
      onChange: next => set({ ...form, units: next ? [...form.units, node.id] : form.units.filter(id => id !== node.id) }) } : undefined,
  }));
  return <div className="stack subject-picker">
    {error && <Alert tone="red">{error}</Alert>}
    <strong>{subjectLabels.person}</strong>
    <OrgTree label="选择人员" rows={personRows} onToggle={key => setCollapsedPeople(flip(collapsedPeople, key))} />
    <strong>{subjectLabels.org_unit}</strong>
    {form.units.length > 0 && <Checkbox label="含下级部门" checked={form.descendants} disabled={disabled} onChange={event => set({ ...form, descendants: event.target.checked })} />}
    <OrgTree label="选择部门" rows={unitRows} onToggle={key => setCollapsedUnits(flip(collapsedUnits, key))} />
    {allowLeader && <><Checkbox label={subjectLabels.applicant} checked={form.applicantLeader} disabled={disabled} onChange={event => set({ ...form, applicantLeader: event.target.checked })} />
      <Checkbox label={subjectLabels.previous} checked={form.previousLeader} disabled={disabled} onChange={event => set({ ...form, previousLeader: event.target.checked })} /></>}
  </div>;
}
