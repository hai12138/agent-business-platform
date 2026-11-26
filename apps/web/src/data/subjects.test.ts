import { describe, expect, it } from 'vitest';
import { emptySubjectForm, formOfSubjects, subjectsOf } from './subjects';
import { changedRuntimeRoles, runtimeRoleScopes } from './runtime-role-authoring';
import { decodePolicyDefinition } from './business-policy-contract';

describe('subjects', () => {
  it('round-trips person, department and leader subjects', () => {
    const form = { ...emptySubjectForm(), persons: ['p1'], units: ['u1'], descendants: false, applicantLeader: true };
    const subjects = subjectsOf(form);
    expect(subjects).toEqual([
      { kind: 'person', user_ids: ['p1'] },
      { kind: 'org_unit', unit_ids: ['u1'], include_descendants: false },
      { kind: 'unit_leader', of: 'applicant', levels: 0 },
    ]);
    expect(formOfSubjects(subjects)).toEqual({ ...form, previousLeader: false });
    expect(subjectsOf(emptySubjectForm())).toEqual([]);
  });
  it('accepts a policy definition made of subjects only', () => {
    const subject = { kind: 'person', user_ids: ['76092d7b-e1b7-4aef-9ae1-adc0e24f6fff'] };
    const value = decodePolicyDefinition({ name: '按人员', resource_type: 'business_capability', action: 'query', scope: 'self_owned', resource_ids: [], any_of_subjects: [subject] });
    expect(value.any_of_roles).toEqual([]);
    expect(value.any_of_subjects).toEqual([subject]);
    expect(() => decodePolicyDefinition({ name: 'x', resource_type: 'business_capability', action: 'query', scope: 'self_owned', resource_ids: [] })).toThrow();
  });
  it('exports the scope helpers used by the node editor', () => {
    expect(typeof runtimeRoleScopes).toBe('function');
    expect(typeof changedRuntimeRoles).toBe('function');
  });
});
