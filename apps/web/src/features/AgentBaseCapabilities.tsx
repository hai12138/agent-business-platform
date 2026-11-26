import type { AgentConfiguration, BaseCapability, BaseCapabilityId } from '../data/agent-assembly';
import { baseCapabilityHint, enabledBaseCapabilities, toggleBaseCapability } from '../data/base-capabilities';
import { Checkbox } from '../ui/components';

export function AgentBaseCapabilities({ configuration, catalogue, disabled, onChange }: {
  configuration: AgentConfiguration; catalogue: readonly BaseCapability[]; disabled: boolean; onChange: (next: BaseCapabilityId[]) => void;
}) {
  const enabled = new Set(enabledBaseCapabilities(configuration, catalogue));
  return <ul className="agent-base-capabilities" aria-label="基础能力">{catalogue.map(item => {
    const hint = baseCapabilityHint(item, configuration);
    return <li key={item.id}>
      <Checkbox label={item.name} checked={enabled.has(item.id)} disabled={disabled} onChange={event => onChange(toggleBaseCapability(configuration, catalogue, item.id, event.target.checked))} />
      <small className="muted">{item.description}</small>
      {hint && enabled.has(item.id) && <small className="agent-base-hint">{hint}</small>}
    </li>;
  })}</ul>;
}
