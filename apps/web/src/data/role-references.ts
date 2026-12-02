import type { MemoryAccessToken } from './access';
import { realBlueprint } from './business-api';
import type { BusinessBlueprint, BusinessVersion } from './business-modeling-contract';
import { DataError, type RecordModel } from './contracts';

export interface RoleReference { businessId: string; name: string; revision: number; versionId: string | null; uses: string[] }
export interface RoleReferenceResult { rows: RoleReference[]; unreadable: number; businesses: number }
interface Catalog { list(): Promise<RecordModel[]>; versions(id: string): Promise<BusinessVersion[]> }

/** Only typed role references count; prose and unrelated resource IDs never imply a dependency. */
export function roleUses(blueprint: BusinessBlueprint, roleId: string): string[] {
  const uses = new Set<string>();
  const nodeName = (id: string) => blueprint.workflow?.nodes.find(node => node.id === id)?.name ?? id;
  for (const requirement of blueprint.requirements.filter(item => item.kind === 'business_role')) {
    if (blueprint.bindings.some(binding => binding.requirement_id === requirement.id && binding.reference.resource_id === roleId)) {
      uses.add(requirement.source_node_id ? nodeName(requirement.source_node_id) + ' · 办理角色' : '业务角色绑定');
    }
  }
  for (const task of blueprint.runtime_definition?.human_tasks ?? []) {
    if (task.assignment.scope?.role_ids?.includes(roleId)) uses.add(nodeName(task.node_id) + ' · 候选角色');
    for (const action of task.actions) if (action.target_scope?.role_ids?.includes(roleId)) uses.add(nodeName(task.node_id) + ' · 操作接收角色');
  }
  for (const capability of blueprint.capabilities) {
    if (capability.authorization_requirement?.any_of_roles?.some(role => role.resource_id === roleId)) uses.add(capability.name + ' · 能力角色');
  }
  return [...uses];
}

export async function readRoleReferences(roleId: string, catalog: Catalog, token: MemoryAccessToken, signal?: AbortSignal): Promise<RoleReferenceResult> {
  const generation = token.sessionSnapshot();
  const current = () => { if (signal?.aborted || generation !== token.sessionSnapshot() || !token.read()) throw new DataError('permission', '读取已取消或会话已变化'); };
  current();const businesses = await catalog.list();current();
  const result: RoleReferenceResult = { rows: [], unreadable: 0, businesses: businesses.length };
  for (const business of businesses) {
    current();
    const uses = roleUses(realBlueprint(business), roleId);
    if (uses.length) result.rows.push({ businessId: business.id, name: business.name, revision: business.revision, versionId: null, uses });
    try {
      const versions = await catalog.versions(business.id);current();
      for (const version of versions) {
        const uses = roleUses(version.blueprint, roleId);
        if (uses.length) result.rows.push({ businessId: business.id, name: version.blueprint.metadata.name, revision: version.revision, versionId: version.id, uses });
      }
    } catch { current();result.unreadable++; }
  }
  current();return result;
}
