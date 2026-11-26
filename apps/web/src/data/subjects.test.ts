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

describe('decodeBlueprint keeps a subject-only capability requirement as the server sent it', () => {
  it('does not add an empty any_of_roles', async () => {
    const { decodeBlueprint } = await import('./business-api');
    const wire = {
      schema_version: '4', metadata: { name: 'Subjects', purpose: 'Subject-only requirement' },
      workflow: null, fields: [], ui_fields: [], rules: [], statuses: [], transitions: [], requirements: [], bindings: [],
      configuration: { plugins: [], triggers: [], sla: [], notifications: [], metrics: [], views: [] }, permission_policies: [],
      runtime_definition: { human_tasks: [], status_mappings: [] },
      capabilities: [{
        id: 'b4100000-0000-4000-8000-000000000005', version: '1', name: 'Read', kind: 'Query', input_fields: [], output_fields: [],
        semantics: 'Read', side_effects: 'None', intent: 'sync', capability_requirement_ids: [],
        authorization_requirement: { resource_type: 'business_capability', action: 'query', any_of_subjects: [{ kind: 'person', user_ids: ['76092d7b-e1b7-4aef-9ae1-adc0e24f6fff'] }], scope: 'self_owned', resource_ids: [] },
      }],
    };
    const decoded = decodeBlueprint(wire);
    expect(decoded.capabilities[0]).toEqual(wire.capabilities[0]);
    expect(Object.hasOwn((decoded.capabilities[0] as { authorization_requirement: object }).authorization_requirement, 'any_of_roles')).toBe(false);
  });
});
