import { expect, it, vi } from 'vitest';
import { MemoryAccessToken } from './access';
import type { BusinessBlueprint, BusinessVersion } from './business-modeling-contract';
import type { RecordModel } from './contracts';
import { readRoleReferences, roleUses } from './role-references';

function blueprint(): Extract<BusinessBlueprint, {schema_version:'4'}> {
  return { schema_version: '4', metadata: { name: 'Repair', purpose: 'role' }, requirements: [{ id: 'need', kind: 'business_role', source_node_id: 'task', description: '', mandatory: true, confirmed: true, origin: 'business_interview' }], bindings: [{ requirement_id: 'need', reference: { resource_id: 'role', version: '1' }, confirmed_at: '', confirmed_by: '' }], fields: [], ui_fields: [], workflow: null, rules: [], statuses: [], transitions: [], permission_policies: [], capabilities: [], configuration: { plugins: [], triggers: [], sla: [], notifications: [], metrics: [], views: [] }, runtime_definition: { human_tasks: [{ node_id: 'task', assignment: { mode: 'pool', user_ids: [], scope: { role_ids: ['role'], organization_unit_ids: [] } }, actions: [{ action: 'transfer', actor: 'assignee', outcome: null, target_node_id: null, confirmation: true, target_scope: { role_ids: ['role'], organization_unit_ids: [] } }], forbid_self_approval: false, editable_field_ids: [] }], status_mappings: [] } };
}
function record(id: string): RecordModel { return { id, module: 'businesses', name: 'Repair', source: 'api', status: 'draft', revision: 2, description: '', updatedAt: '', fields: { s2_blueprint: JSON.stringify(blueprint()) }, links: [] }; }
it('finds binding, candidate and target roles but never free-text or unrelated resource IDs', () => {
  const b = blueprint();expect(roleUses(b, 'role')).toEqual(['task · 办理角色', 'task · 候选角色', 'task · 操作接收角色']);
  b.requirements[0].kind = 'knowledge_asset';b.runtime_definition.human_tasks = [];
  expect(roleUses(b, 'role')).toEqual([]);
});
it('separates current and frozen references and reports unreadable versions without claiming no impact', async () => {
  const token = new MemoryAccessToken();token.accept('synthetic', 60);
  const version = { id: 'frozen', business_id: 'one', revision: 1, blueprint: blueprint() } as BusinessVersion;
  const catalog = { list: vi.fn().mockResolvedValue([record('one'), record('two')]), versions: vi.fn().mockResolvedValueOnce([version]).mockRejectedValueOnce(new Error('403')) };
  const result = await readRoleReferences('role', catalog, token);
  expect(result).toMatchObject({ unreadable: 1, businesses: 2 });
  expect(result.rows.map(row => [row.businessId, row.versionId, row.revision])).toEqual([['one', null, 2], ['one', 'frozen', 1], ['two', null, 2]]);
});
it('discards references when the actor changes and does not continue reading the next business', async () => {
  const token = new MemoryAccessToken();token.accept('synthetic', 60);
  const catalog = { list: vi.fn().mockResolvedValue([record('one'), record('two')]), versions: vi.fn().mockImplementation(async () => { token.clear();token.accept('new-actor', 60);return []; }) };
  await expect(readRoleReferences('role', catalog, token)).rejects.toMatchObject({ code: 'permission' });
  expect(catalog.versions).toHaveBeenCalledTimes(1);
});
it('stops abandoned version scans when the selected role changes', async () => {
  const token = new MemoryAccessToken();token.accept('synthetic', 60);const controller = new AbortController();
  const catalog = { list: vi.fn().mockResolvedValue([record('one'), record('two')]), versions: vi.fn().mockImplementation(async () => { controller.abort();return []; }) };
  await expect(readRoleReferences('role', catalog, token, controller.signal)).rejects.toMatchObject({ code: 'permission' });
  expect(catalog.versions).toHaveBeenCalledTimes(1);
});
