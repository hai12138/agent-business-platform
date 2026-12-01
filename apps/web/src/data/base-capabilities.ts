import type { AgentConfiguration, BaseCapability, BaseCapabilityId } from './agent-assembly';

/** A legacy draft (no list) shows every catalogue entry as enabled; a list shows exactly its members. */
export function enabledBaseCapabilities(configuration: AgentConfiguration, catalogue: readonly BaseCapability[]): BaseCapabilityId[] {
  return configuration.base_capabilities ?? catalogue.map(item => item.id);
}

/** Toggling writes an explicit list in catalogue order. */
export function toggleBaseCapability(configuration: AgentConfiguration, catalogue: readonly BaseCapability[], id: BaseCapabilityId, enabled: boolean): BaseCapabilityId[] {
  const current = new Set(enabledBaseCapabilities(configuration, catalogue));
  if (enabled) current.add(id); else current.delete(id);
  return catalogue.map(item => item.id).filter(item => current.has(item));
}

export function baseCapabilityHint(item: BaseCapability, configuration: AgentConfiguration): string | undefined {
  if (item.requires === 'knowledge' && configuration.extra_knowledge.length === 0) return '需先选择知识库才会生效';
  return item.requires === 'business' ? '需先装配至少一个业务能力才会生效' : undefined;
}
