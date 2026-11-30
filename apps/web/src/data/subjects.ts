export type SubjectModel =
  | { kind: 'person'; user_ids: string[] }
  | { kind: 'org_unit'; unit_ids: string[]; include_descendants: boolean }
  | { kind: 'unit_leader'; of: 'applicant' | 'previous_handler'; levels: number };

export interface SubjectForm { persons: string[]; units: string[]; descendants: boolean; applicantLeader: boolean; previousLeader: boolean }

export const emptySubjectForm = (): SubjectForm => ({ persons: [], units: [], descendants: true, applicantLeader: false, previousLeader: false });

/** The closed subject list a form stands for; empty selections add nothing. */
export function subjectsOf(form: SubjectForm): SubjectModel[] {
  return [
    ...(form.persons.length ? [{ kind: 'person' as const, user_ids: [...form.persons] }] : []),
    ...(form.units.length ? [{ kind: 'org_unit' as const, unit_ids: [...form.units], include_descendants: form.descendants }] : []),
    ...(form.applicantLeader ? [{ kind: 'unit_leader' as const, of: 'applicant' as const, levels: 0 }] : []),
    ...(form.previousLeader ? [{ kind: 'unit_leader' as const, of: 'previous_handler' as const, levels: 0 }] : []),
  ];
}

export function formOfSubjects(subjects: readonly SubjectModel[] | undefined): SubjectForm {
  const list = subjects ?? [];
  const person = list.find(item => item.kind === 'person');
  const unit = list.find(item => item.kind === 'org_unit');
  const leaders = list.filter((item): item is Extract<SubjectModel, { kind: 'unit_leader' }> => item.kind === 'unit_leader');
  return {
    persons: person?.kind === 'person' ? [...person.user_ids] : [],
    units: unit?.kind === 'org_unit' ? [...unit.unit_ids] : [],
    descendants: unit?.kind === 'org_unit' ? unit.include_descendants : true,
    applicantLeader: leaders.some(item => item.of === 'applicant'),
    previousLeader: leaders.some(item => item.of === 'previous_handler'),
  };
}

export const subjectLabels = { person: '指定人员', org_unit: '指定部门', applicant: '发起人所在部门负责人', previous: '上一节点处理人所在部门负责人' } as const;

/** Short count-only description for read-only reviews; names come from the directory where available. */
export function describeSubjects(subjects: readonly SubjectModel[] | undefined): string {
  return (subjects ?? []).map(item => item.kind === 'person' ? '指定人员 ' + item.user_ids.length + ' 人'
    : item.kind === 'org_unit' ? '指定部门 ' + item.unit_ids.length + ' 个' + (item.include_descendants ? '（含下级）' : '')
    : (item.of === 'applicant' ? subjectLabels.applicant : subjectLabels.previous)).join(' · ') || '—';
}
